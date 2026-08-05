from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryQuoteAudit


def list_quote_audits(
    db: Session,
    *,
    limit: int = 25,
    offset: int = 0,
    mismatch_only: bool = False,
    status_code: str | None = None,
    store_code: str | None = None,
    channel_code: str | None = None,
) -> dict:
    filters = []
    if mismatch_only:
        filters.append(DeliveryQuoteAudit.mismatch_detected.is_(True))
    if status_code:
        filters.append(DeliveryQuoteAudit.normalized_status == status_code)
    if store_code:
        filters.append(DeliveryQuoteAudit.store_code == store_code)
    if channel_code:
        filters.append(DeliveryQuoteAudit.channel_code == channel_code)

    total = db.scalar(select(func.count()).select_from(DeliveryQuoteAudit).where(*filters)) or 0
    summary_rows = db.execute(
        select(DeliveryQuoteAudit.normalized_matched_source, func.count())
        .where(*filters)
        .group_by(DeliveryQuoteAudit.normalized_matched_source)
    ).all()
    summary = {
        "explicit_area": 0,
        "state_fallback": 0,
        "zone_fallback": 0,
        "unavailable": 0,
        "other": 0,
    }
    for matched_source, count in summary_rows:
        if matched_source in summary:
            summary[matched_source] = int(count)
        elif matched_source is None:
            summary["unavailable"] += int(count)
        else:
            summary["other"] += int(count)
    rows = db.scalars(
        select(DeliveryQuoteAudit)
        .where(*filters)
        .order_by(DeliveryQuoteAudit.requested_at.desc(), DeliveryQuoteAudit.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [_serialize_list_item(row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "summary": summary,
    }


def get_quote_audit_detail(db: Session, audit_id: str) -> dict:
    try:
        parsed_id = UUID(str(audit_id))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="quote audit not found") from exc
    row = db.get(DeliveryQuoteAudit, parsed_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="quote audit not found")
    return _serialize_detail(row)


def _serialize_list_item(row: DeliveryQuoteAudit) -> dict:
    return {
        "id": str(row.id),
        "requested_at": row.requested_at.isoformat(),
        "store_code": row.store_code,
        "channel_code": row.channel_code,
        "delivery_area_code": row.delivery_area_code,
        "fulfillment_method_code": row.fulfillment_method_code,
        "service_level_code": row.service_level_code,
        "result_status": row.normalized_status,
        "quoted_amount": _format_decimal(row.normalized_customer_charge_amount),
        "matched_source": row.normalized_matched_source,
        "mismatch_detected": row.mismatch_detected,
        "reason_code": row.normalized_reason_code,
    }


def _serialize_detail(row: DeliveryQuoteAudit) -> dict:
    return {
        "id": str(row.id),
        "requested_at": row.requested_at.isoformat(),
        "store_code": row.store_code,
        "channel_code": row.channel_code,
        "delivery_area_code": row.delivery_area_code,
        "state_code": row.state_code,
        "fulfillment_method_code": row.fulfillment_method_code,
        "service_level_code": row.service_level_code,
        "mismatch_detected": row.mismatch_detected,
        "mismatch_fields": row.mismatch_fields,
        "normalized": {
            "status": row.normalized_status,
            "customer_charge_amount": _format_decimal(row.normalized_customer_charge_amount),
            "matched_source": row.normalized_matched_source,
            "reason_code": row.normalized_reason_code,
        },
        "legacy_shadow": {
            "status": row.legacy_status,
            "customer_charge_amount": _format_decimal(row.legacy_customer_charge_amount),
            "matched_source": row.legacy_matched_source,
            "reason_code": row.legacy_reason_code,
        },
    }


def _format_decimal(value: Decimal | None) -> str | None:
    return f"{value:.2f}" if value is not None else None
