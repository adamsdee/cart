from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.models.operations import FreeDeliveryPolicy
from app.repositories.settings import create_free_delivery_policy, get_free_delivery_policy_by_id, list_free_delivery_policies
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
        "destination_options": [{"value": "lagos", "label": "Lagos"}, {"value": "outside_lagos", "label": "Outside Lagos"}],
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
            "destination_scope": "lagos",
            "discount_percent": "100.00",
            "subtotal_basis": "after_discounts",
            "end_exclusive": True,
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
    if not threshold_amount.is_finite() or threshold_amount <= Decimal("0") or threshold_amount > Decimal("9999999999.99") or threshold_amount != threshold_amount.quantize(Decimal("0.01")):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="threshold_amount must be greater than zero")

    # Serialize settings writers even when no policy exists yet. No business rows
    # or historical campaigns are locked/rewritten merely to create a new offer.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:scope))"), {"scope": f"delivery_offers:{store_code}"})
    policy = _policy_from_payload_id(db, payload)
    if policy is not None and (policy.store_code != store_code or policy.channel_code != channel_code):
        raise HTTPException(status_code=422, detail="policy id does not match store_code/channel_code")
    scope = str(payload.get("destination_scope", policy.destination_scope if policy else "lagos")).lower()
    if scope not in {"lagos", "outside_lagos"}:
        raise HTTPException(status_code=422, detail="Choose Lagos or Outside Lagos.")
    percent = _required_decimal(payload.get("discount_percent", policy.discount_percent if policy else "100"), "discount_percent")
    if not percent.is_finite() or not Decimal("0") < percent <= Decimal("100") or percent != percent.quantize(Decimal("0.01")):
        raise HTTPException(status_code=422, detail="Delivery discount must be greater than 0 and at most 100, with no more than two decimal places.")
    basis = str(payload.get("subtotal_basis", policy.subtotal_basis if policy else "after_discounts"))
    if basis not in {"legacy_fallback", "after_discounts"} or (policy is None and basis != "after_discounts"):
        raise HTTPException(status_code=422, detail="New campaigns must use goods after product discounts.")
    end_exclusive = _clean_bool(payload.get("end_exclusive"), fallback=policy.end_exclusive if policy else True)
    values = dict(
        store_code=store_code, channel_code=channel_code,
        policy_name=_optional_text(payload.get("policy_name")) or "Delivery offer",
        is_enabled=_clean_bool(payload.get("is_enabled"), fallback=policy.is_enabled if policy else False),
        threshold_amount=threshold_amount, destination_scope=scope, discount_percent=percent,
        subtotal_basis=basis, end_exclusive=end_exclusive,
        currency_code=_required_choice(payload.get("currency_code", "NGN"), {"NGN"}, "currency_code"),
        effective_from=_optional_datetime(payload.get("effective_from")),
        effective_to=_optional_datetime(payload.get("effective_to")),
        updated_by=auth.email, notes=_optional_text(payload.get("notes")),
    )
    candidate = FreeDeliveryPolicy(**values)
    if candidate.effective_from and candidate.effective_to and _aware_datetime(candidate.effective_to) <= _aware_datetime(candidate.effective_from):
        raise HTTPException(status_code=422, detail="The end time must be later than the start time.")
    if candidate.is_enabled:
        for other in list_free_delivery_policies(db):
            if policy is not None and other.id == policy.id:
                continue
            if not other.is_enabled or other.store_code != store_code or other.destination_scope != scope:
                continue
            if other.channel_code is not None and channel_code is not None and other.channel_code != channel_code:
                continue
            if _policy_windows_overlap(candidate, other):
                raise HTTPException(status_code=409, detail=f'An {"outside-Lagos" if scope == "outside_lagos" else "Lagos"} offer overlaps these dates: "{other.policy_name}". Edit that campaign or choose other dates.')
    if policy is None:
        policy = create_free_delivery_policy(db, candidate)
    else:
        for key, value in values.items():
            setattr(policy, key, value)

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
        "destination_scope": policy.destination_scope,
        "discount_percent": f"{policy.discount_percent:.2f}",
        "subtotal_basis": policy.subtotal_basis,
        "end_exclusive": policy.end_exclusive,
        "currency_code": policy.currency_code,
        "effective_from": _aware_datetime(policy.effective_from).isoformat() if policy.effective_from else None,
        "effective_to": _aware_datetime(policy.effective_to).isoformat() if policy.effective_to else None,
        "updated_by": policy.updated_by,
        "notes": policy.notes,
        "lifecycle_status": _policy_lifecycle_status(policy),
    }


def _policy_from_payload_id(db: Session, payload: dict) -> FreeDeliveryPolicy | None:
    raw_policy_id = payload.get("policy_id") or payload.get("id")
    if raw_policy_id in (None, ""):
        return None
    try:
        policy_id = UUID(str(raw_policy_id))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="policy_id must be a valid UUID") from exc
    policy = get_free_delivery_policy_by_id(db, policy_id)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="free delivery policy not found")
    return policy


def _policy_windows_overlap(first: FreeDeliveryPolicy, second: FreeDeliveryPolicy) -> bool:
    for left, right in ((first, second), (second, first)):
        if left.effective_to is not None and right.effective_from is not None:
            end, start = _aware_datetime(left.effective_to), _aware_datetime(right.effective_from)
            if end < start or (end == start and left.end_exclusive):
                return False
    return True


def _policy_lifecycle_status(policy: FreeDeliveryPolicy) -> str:
    now = datetime.now(UTC)
    if policy.is_enabled:
        if policy.effective_from and now < _aware_datetime(policy.effective_from):
            return "scheduled"
        if policy.effective_to and (now >= _aware_datetime(policy.effective_to) if policy.end_exclusive else now > _aware_datetime(policy.effective_to)):
            return "expired"
        return "active"
    if policy.effective_to is not None:
        return "done"
    return "disabled"


def _aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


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
        return _aware_datetime(datetime.fromisoformat(text)).astimezone(UTC)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="effective dates must be ISO timestamps") from exc


def _clean_bool(value, *, fallback: bool) -> bool:
    if value is None:
        return fallback
    if isinstance(value, bool):
        return value
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="is_enabled must be a boolean")
