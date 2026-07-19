from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import DeliveryQuoteAudit
from app.services.delivery_quote_parity import QuoteOutcome, QuoteRequest, resolve_normalized_delivery_quote


@dataclass(frozen=True)
class LegacyShadowOutcome:
    status: str
    customer_charge_amount: Decimal | None
    matched_source: str | None
    reason_code: str | None


def resolve_runtime_quote(db: Session, *, payload: dict) -> dict:
    request = _parse_request(payload)
    normalized = resolve_normalized_delivery_quote(db, request)
    legacy_shadow = _parse_legacy_shadow(payload.get("legacy_shadow"))
    mismatch_fields = _detect_mismatch_fields(normalized, legacy_shadow)
    audit = DeliveryQuoteAudit(
        store_code=request.store_code,
        channel_code=request.channel_code,
        delivery_area_code=request.delivery_area_code,
        state_code=request.state_code,
        fulfillment_method_code=request.fulfillment_method_code,
        service_level_code=request.service_level_code,
        requested_at=request.requested_at,
        normalized_status=normalized.status,
        normalized_customer_charge_amount=normalized.customer_charge_amount,
        normalized_matched_source=normalized.matched_source,
        normalized_reason_code=normalized.reason_code,
        legacy_status=legacy_shadow.status if legacy_shadow else None,
        legacy_customer_charge_amount=legacy_shadow.customer_charge_amount if legacy_shadow else None,
        legacy_matched_source=legacy_shadow.matched_source if legacy_shadow else None,
        legacy_reason_code=legacy_shadow.reason_code if legacy_shadow else None,
        mismatch_detected=bool(mismatch_fields),
        mismatch_fields=mismatch_fields,
    )
    db.add(audit)
    db.commit()
    return {
        "status": normalized.status,
        "customer_charge_amount": _format_decimal(normalized.customer_charge_amount),
        "matched_source": normalized.matched_source,
        "reason_code": normalized.reason_code,
        "mismatch_detected": bool(mismatch_fields),
        "mismatch_fields": mismatch_fields,
        "audit_id": str(audit.id),
    }


def _parse_request(payload: dict) -> QuoteRequest:
    try:
        requested_at = datetime.fromisoformat(str(payload.get("requested_at", "")).strip())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="requested_at must be an ISO datetime") from exc
    store_code = str(payload.get("store_code", "")).strip()
    fulfillment_method_code = str(payload.get("fulfillment_method_code", "")).strip()
    if not store_code or not fulfillment_method_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="store_code and fulfillment_method_code are required",
        )
    return QuoteRequest(
        store_code=store_code,
        delivery_area_code=_optional_text(payload.get("delivery_area_code")),
        state_code=_optional_text(payload.get("state_code")),
        fulfillment_method_code=fulfillment_method_code,
        service_level_code=_optional_text(payload.get("service_level_code")),
        requested_at=requested_at,
        channel_code=_optional_text(payload.get("channel_code")),
    )


def _parse_legacy_shadow(raw_value) -> LegacyShadowOutcome | None:
    if raw_value is None:
        return None
    if not isinstance(raw_value, dict):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="legacy_shadow must be an object")
    return LegacyShadowOutcome(
        status=str(raw_value.get("status", "")).strip(),
        customer_charge_amount=_optional_decimal(raw_value.get("customer_charge_amount")),
        matched_source=_optional_text(raw_value.get("matched_source")),
        reason_code=_optional_text(raw_value.get("reason_code")),
    )


def _detect_mismatch_fields(normalized: QuoteOutcome, legacy_shadow: LegacyShadowOutcome | None) -> list[str]:
    if legacy_shadow is None:
        return []
    mismatches: list[str] = []
    if normalized.status != legacy_shadow.status:
        mismatches.append("status")
    if normalized.customer_charge_amount != legacy_shadow.customer_charge_amount:
        mismatches.append("customer_charge_amount")
    if normalized.matched_source != legacy_shadow.matched_source:
        mismatches.append("matched_source")
    if normalized.reason_code != legacy_shadow.reason_code:
        mismatches.append("reason_code")
    return mismatches


def _optional_text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _optional_decimal(value) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="customer_charge_amount must be a decimal value",
        ) from exc


def _format_decimal(value: Decimal | None) -> str | None:
    return f"{value:.2f}" if value is not None else None
