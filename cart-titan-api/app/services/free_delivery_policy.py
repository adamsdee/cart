from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import FreeDeliveryPolicy
from app.repositories.settings import create_free_delivery_policy, get_free_delivery_policy, list_free_delivery_policies
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.storefront_scope import STORE_OPTIONS, STORE_VALUES
from app.services.token_auth import AuthContext

CURRENCY_OPTIONS: tuple[dict[str, str], ...] = ({"value": "NGN", "label": "NGN"},)
DEFAULT_FREE_DELIVERY_THRESHOLD_AMOUNT = Decimal("120000.00")
CHANNEL_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "woocommerce", "label": "WooCommerce"},
    {"value": "shopify", "label": "Shopify"},
)


def get_free_delivery_policy_meta() -> dict:
    return {
        "store_options": list(STORE_OPTIONS),
        "channel_options": list(CHANNEL_OPTIONS),
        "currency_options": list(CURRENCY_OPTIONS),
    }


def list_free_delivery_policy_directory(db: Session) -> dict:
    policies = list_free_delivery_policies(db)
    return {
        "items": [_serialize_policy(policy) for policy in policies],
        "total": len(policies),
        "defaults": {
            "is_enabled": False,
            "threshold_amount": f"{DEFAULT_FREE_DELIVERY_THRESHOLD_AMOUNT:.2f}",
            "currency_code": "NGN",
        },
    }


def upsert_free_delivery_policy(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    store_code = _required_slug(payload.get("store_code"), "store_code")
    channel_code = _optional_slug(payload.get("channel_code"))
    if store_code not in STORE_VALUES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="store_code is not a supported storefront")
    if channel_code and channel_code not in {"woocommerce", "shopify"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="channel_code must be woocommerce, shopify, or empty")
    threshold_amount = _required_decimal(payload.get("threshold_amount"), "threshold_amount")
    if threshold_amount <= Decimal("0"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="threshold_amount must be greater than zero")

    policy = get_free_delivery_policy(db, store_code=store_code, channel_code=channel_code)
    if policy is None:
        policy = create_free_delivery_policy(
            db,
            FreeDeliveryPolicy(
                store_code=store_code,
                channel_code=channel_code,
                threshold_amount=threshold_amount,
            ),
        )

    policy.policy_name = _optional_text(payload.get("policy_name")) or "Free delivery threshold"
    policy.is_enabled = _clean_bool(payload.get("is_enabled"), fallback=policy.is_enabled)
    policy.threshold_amount = threshold_amount
    policy.currency_code = _required_choice(payload.get("currency_code", "NGN"), {"NGN"}, "currency_code")
    policy.effective_from = _optional_datetime(payload.get("effective_from"))
    policy.effective_to = _optional_datetime(payload.get("effective_to"))
    if policy.effective_from and policy.effective_to and policy.effective_to < policy.effective_from:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="effective_to must be after effective_from")
    policy.updated_by = auth.email
    policy.notes = _optional_text(payload.get("notes"))

    db.commit()
    db.refresh(policy)
    invalidate_storefront_config_cache(store_code=store_code, channel_code=channel_code)
    return _serialize_policy(policy)


def _serialize_policy(policy: FreeDeliveryPolicy) -> dict:
    return {
        "id": str(policy.id),
        "policy_name": policy.policy_name,
        "store_code": policy.store_code,
        "channel_code": policy.channel_code,
        "is_enabled": policy.is_enabled,
        "threshold_amount": f"{policy.threshold_amount:.2f}",
        "currency_code": policy.currency_code,
        "effective_from": policy.effective_from.isoformat() if policy.effective_from else None,
        "effective_to": policy.effective_to.isoformat() if policy.effective_to else None,
        "updated_by": policy.updated_by,
        "notes": policy.notes,
    }


def _required_slug(value, field_name: str) -> str:
    text = str(value or "").strip().lower()
    if not text:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    return text


def _optional_slug(value) -> str | None:
    text = str(value or "").strip().lower()
    return text or None


def _optional_text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _required_choice(value, allowed_values: set[str], field_name: str) -> str:
    text = str(value or "").strip().upper()
    if text not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return text


def _required_decimal(value, field_name: str) -> Decimal:
    if value in (None, ""):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be a valid amount") from exc


def _optional_datetime(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = f"{text[:-1]}+00:00"
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="effective dates must be ISO timestamps") from exc


def _clean_bool(value, *, fallback: bool) -> bool:
    if value is None:
        return fallback
    if isinstance(value, bool):
        return value
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="is_enabled must be a boolean")
