from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import OrderOperation, OrderOperationLine
from app.schemas.operations import WooCartTitanParityFinding, WooCartTitanParityResponse, WooCartTitanParitySummary


def build_woo_cart_titan_parity_report(
    db: Session,
    *,
    lookback_hours: int,
    limit: int,
    auto_replay_missing: bool,
    auto_replay_status_drift: bool,
) -> WooCartTitanParityResponse:
    source_snapshot = _fetch_ymir_woo_parity_snapshot(lookback_hours=lookback_hours, limit=limit)
    if source_snapshot.get("status") != "available":
        return WooCartTitanParityResponse(
            status="unavailable",
            generated_at=datetime.now(UTC),
            lookback_started_at=None,
            source_system="woocommerce",
            summary=WooCartTitanParitySummary(scanned=0, valid=0, held=0, invalid=0, missing=0, status_drift=0),
            findings=[],
            auto_replay_missing=auto_replay_missing,
            auto_replay_status_drift=auto_replay_status_drift,
            unavailable_reason=str(source_snapshot.get("reason") or "Ymir Woo parity snapshot is unavailable."),
        )

    findings = [
        _classify_source_order(
            db,
            source_item,
            auto_replay_missing=auto_replay_missing,
            auto_replay_status_drift=auto_replay_status_drift,
        )
        for source_item in source_snapshot.get("items", [])
        if isinstance(source_item, dict)
    ]
    summary = WooCartTitanParitySummary(
        scanned=len(findings),
        valid=sum(1 for finding in findings if finding.classification == "valid"),
        held=sum(1 for finding in findings if finding.classification == "held"),
        invalid=sum(1 for finding in findings if finding.classification == "invalid"),
        missing=sum(1 for finding in findings if finding.classification == "missing_in_cart_titan"),
        status_drift=sum(1 for finding in findings if finding.classification == "status_drift"),
    )
    return WooCartTitanParityResponse(
        status="available",
        generated_at=_parse_datetime(source_snapshot.get("generated_at")) or datetime.now(UTC),
        lookback_started_at=_parse_datetime(source_snapshot.get("lookback_started_at")),
        source_system=str(source_snapshot.get("source_system") or "woocommerce"),
        summary=summary,
        findings=findings,
        auto_replay_missing=auto_replay_missing,
        auto_replay_status_drift=auto_replay_status_drift,
    )


def _fetch_ymir_woo_parity_snapshot(*, lookback_hours: int, limit: int) -> dict[str, Any]:
    settings = get_settings()
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return {"status": "unavailable", "reason": "Ymir bridge is not configured."}

    try:
        response = httpx.get(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/woo-parity-snapshot",
            params={
                "lookback_hours": lookback_hours,
                "limit": limit,
                "statuses": ["processing", "completed", "cancelled", "failed", "refunded"],
            },
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return {"status": "unavailable", "reason": "Ymir Woo parity snapshot is temporarily unavailable."}
    return payload if isinstance(payload, dict) else {"status": "unavailable", "reason": "Invalid Ymir parity response."}


def _classify_source_order(
    db: Session,
    source_item: dict[str, Any],
    *,
    auto_replay_missing: bool,
    auto_replay_status_drift: bool,
) -> WooCartTitanParityFinding:
    external_order_ref = str(source_item.get("external_order_ref") or "").strip()
    source_ref = str(source_item.get("source_ref") or f"woo_order:{external_order_ref}").strip()
    source_status = str(source_item.get("woo_status") or "").strip().lower() or None
    operation = _get_operation_for_woo_order(db, external_order_ref=external_order_ref)
    last_relay_job_state = source_item.get("last_relay_job_state") if isinstance(source_item.get("last_relay_job_state"), dict) else None

    if operation is None:
        replay_result = _replay_woo_order(source_ref, refresh_source=True) if auto_replay_missing else None
        return WooCartTitanParityFinding(
            source_ref=source_ref or None,
            external_order_ref=external_order_ref or None,
            cart_titan_operation_id=None,
            classification="missing_in_cart_titan",
            reason="Paid Woo order has no Cart Titan operation.",
            source_status=source_status,
            current_status=None,
            reconciliation_block_reasons=[],
            last_relay_job_state=last_relay_job_state,
            replay_result=replay_result,
        )

    expected_status = _expected_cart_status_for_source_status(operation, source_status)
    if expected_status is not None and operation.current_status != expected_status:
        replay_result = _replay_woo_order(source_ref, refresh_source=True) if auto_replay_status_drift else None
        return WooCartTitanParityFinding(
            source_ref=source_ref or f"woo_order:{operation.external_order_ref}",
            external_order_ref=operation.external_order_ref,
            cart_titan_operation_id=operation.id,
            classification="status_drift",
            reason=_status_drift_reason(source_status=source_status, current_status=operation.current_status, expected_status=expected_status),
            source_status=source_status,
            expected_status=expected_status,
            current_status=operation.current_status,
            reconciliation_block_reasons=list(operation.reconciliation_block_reasons or []),
            last_relay_job_state=last_relay_job_state,
            replay_result=replay_result,
        )

    if operation.current_status == "needs_reconciliation":
        reasons = [str(reason) for reason in (operation.reconciliation_block_reasons or [])]
        return WooCartTitanParityFinding(
            source_ref=source_ref or f"woo_order:{operation.external_order_ref}",
            external_order_ref=operation.external_order_ref,
            cart_titan_operation_id=operation.id,
            classification="held",
            reason=_held_reason(reasons),
            source_status=source_status,
            current_status=operation.current_status,
            reconciliation_block_reasons=reasons,
            last_relay_job_state=last_relay_job_state,
        )

    invalid_reasons = _operation_invalid_reasons(db, operation)
    if invalid_reasons:
        return WooCartTitanParityFinding(
            source_ref=source_ref or f"woo_order:{operation.external_order_ref}",
            external_order_ref=operation.external_order_ref,
            cart_titan_operation_id=operation.id,
            classification="invalid",
            reason=", ".join(invalid_reasons),
            source_status=source_status,
            current_status=operation.current_status,
            reconciliation_block_reasons=list(operation.reconciliation_block_reasons or []),
            last_relay_job_state=last_relay_job_state,
        )

    return WooCartTitanParityFinding(
        source_ref=source_ref or f"woo_order:{operation.external_order_ref}",
        external_order_ref=operation.external_order_ref,
        cart_titan_operation_id=operation.id,
        classification="valid",
        reason="Paid Woo order has a valid Cart Titan operational snapshot.",
        source_status=source_status,
        current_status=operation.current_status,
        reconciliation_block_reasons=list(operation.reconciliation_block_reasons or []),
        last_relay_job_state=last_relay_job_state,
    )


def _get_operation_for_woo_order(db: Session, *, external_order_ref: str) -> OrderOperation | None:
    if not external_order_ref:
        return None
    return db.scalar(
        select(OrderOperation).where(
            OrderOperation.storefront_code == "woocommerce",
            OrderOperation.external_order_ref == external_order_ref,
        )
    )


def _replay_woo_order(source_ref: str, *, refresh_source: bool) -> dict[str, Any]:
    settings = get_settings()
    if not source_ref:
        return {"status": "skipped", "reason": "source_ref_missing"}
    if not settings.ymir_admin_base_url or not settings.ymir_api_token:
        return {"status": "unavailable", "reason": "Ymir bridge is not configured."}

    try:
        response = httpx.post(
            f"{settings.ymir_admin_base_url.rstrip('/')}/internal/orders/{source_ref}/cart-titan-relay/replay",
            params={"refresh_source": refresh_source},
            headers={"Authorization": f"Bearer {settings.ymir_api_token}"},
            timeout=settings.ymir_request_timeout_seconds,
        )
        payload = response.json() if response.content else {}
        if response.is_error:
            return {
                "status": "failed",
                "status_code": response.status_code,
                "reason": payload.get("detail") if isinstance(payload, dict) else "Ymir replay request failed.",
            }
        return payload if isinstance(payload, dict) else {"status": "queued"}
    except (httpx.HTTPError, ValueError):
        return {"status": "unavailable", "reason": "Ymir replay bridge is temporarily unavailable."}


def _expected_cart_status_for_source_status(operation: OrderOperation, source_status: str | None) -> str | None:
    if source_status in {"cancelled", "failed"}:
        return "cancelled_complete"
    if source_status == "refunded" or operation.refund_source_snapshot:
        return None  # Refund reconciliation must not rewrite physical fulfilment.
    if source_status == "processing" and operation.current_status in TERMINAL_CART_STATUS_FOR_PROCESSING_REPAIR:
        return "needs_printing"
    return None


TERMINAL_CART_STATUS_FOR_PROCESSING_REPAIR = {
    "cancelled_complete",
}


def _status_drift_reason(*, source_status: str | None, current_status: str, expected_status: str) -> str:
    if source_status == "processing":
        return f"Woo order is processing, so Cart Titan should be active in {expected_status} unless operations already advanced it."
    return f"Woo order is {source_status}, so Cart Titan should be {expected_status}."


def _operation_invalid_reasons(db: Session, operation: OrderOperation) -> list[str]:
    lines = list(
        db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == operation.id))
    )
    reasons: list[str] = []
    if not lines:
        reasons.append("missing_line_items")
    if not any(line.quantity_ordered > 0 for line in lines):
        reasons.append("missing_positive_quantity_line_items")

    approved_zero_value_exception = bool(operation.approved_zero_value_exception and operation.order_total_amount <= 0)
    if approved_zero_value_exception:
        return reasons

    if not any(line.line_total_amount > 0 for line in lines):
        reasons.append("missing_positive_line_total")
    if operation.order_total_amount <= 0:
        reasons.append("zero_order_total")
    return reasons


def _held_reason(reasons: list[str]) -> str:
    if not reasons:
        return "Cart Titan operation is visibly held for source reconciliation."
    return "Cart Titan operation is visibly held for source reconciliation: " + ", ".join(reasons)


def _parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None
