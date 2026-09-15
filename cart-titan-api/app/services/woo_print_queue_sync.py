from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.workflow import TERMINAL_ORDER_STATUSES
from app.models.operations import FulfillmentEvent, OrderOperation
from app.services.source_reconciliation import SourceReconciliationResult, fetch_source_reconciliation_envelope
from app.services.ymir_ingest import ingest_ymir_normalized_order


SAFE_INGEST_SOURCE_STATUSES = frozenset({"cancelled", "failed", "refunded", "pending"})
DIRECT_SOURCE_STATUS_TARGETS = {
    "on-hold": "ready_to_pack",
    "on_hold": "ready_to_pack",
    "lrfp": "ready",
    "srfp": "ready",
    "shipped": "in_progress",
    "pu": "pickup_completed",
}


@dataclass(frozen=True)
class WooPrintQueueSyncRow:
    order_operation_id: str
    external_order_ref: str
    source_ref: str | None
    source_status: str | None
    placed_at: str | None
    previous_status: str
    previous_payment_state: str
    previous_actionable: bool
    next_status: str
    next_payment_state: str
    next_actionable: bool
    target_status: str | None
    action: str
    reason: str


@dataclass(frozen=True)
class WooPrintQueueSyncResult:
    mode: str
    scanned: int
    changed: int
    action_counts: dict[str, int]
    rows: list[WooPrintQueueSyncRow]


SourceFetcher = Callable[[OrderOperation], SourceReconciliationResult]
IngestOrder = Callable[[Session, dict], tuple[UUID, bool]]


def sync_woo_needs_printing_statuses(
    db: Session,
    *,
    apply: bool = False,
    limit: int = 500,
    offset: int = 0,
    placed_from: datetime | None = None,
    placed_to: datetime | None = None,
    source_fetcher: SourceFetcher = fetch_source_reconciliation_envelope,
    ingest_order: IngestOrder = ingest_ymir_normalized_order,
) -> WooPrintQueueSyncResult:
    stmt = (
        select(OrderOperation)
        .where(OrderOperation.storefront_code == "woocommerce")
        .where(OrderOperation.channel_code == "ECOM")
        .where(OrderOperation.current_status == "needs_printing")
    )
    if placed_from is not None:
        stmt = stmt.where(OrderOperation.placed_at >= placed_from)
    if placed_to is not None:
        stmt = stmt.where(OrderOperation.placed_at < placed_to)
    operations = list(
        db.scalars(
            stmt.order_by(OrderOperation.placed_at.desc().nullslast(), OrderOperation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )

    rows: list[WooPrintQueueSyncRow] = []
    action_counts: Counter[str] = Counter()
    changed = 0
    for operation in operations:
        before_status = operation.current_status
        before_payment_state = operation.payment_state
        before_actionable = operation.is_actionable

        source = source_fetcher(operation)
        source_status = _source_status_from_result(source)
        action, reason, target_status = _sync_decision(operation, source, source_status=source_status)

        if source.available and action == "apply_source_ingest" and apply:
            ingest_order(db, source.envelope or {})
            db.flush()
            db.refresh(operation)
            if (
                operation.current_status != before_status
                or operation.payment_state != before_payment_state
                or operation.is_actionable != before_actionable
            ):
                changed += 1
        elif action == "apply_source_ingest":
            action = "would_apply_source_ingest"
        elif action == "mirror_source_status" and target_status and apply:
            if _mirror_operation_status(db, operation, source_status=source_status, target_status=target_status):
                changed += 1
        elif action == "mirror_source_status":
            action = "would_mirror_source_status"

        row = WooPrintQueueSyncRow(
            order_operation_id=str(operation.id),
            external_order_ref=str(operation.external_order_ref),
            source_ref=source.source_ref,
            source_status=source_status,
            placed_at=operation.placed_at.isoformat() if operation.placed_at else None,
            previous_status=before_status,
            previous_payment_state=before_payment_state,
            previous_actionable=before_actionable,
            next_status=operation.current_status,
            next_payment_state=operation.payment_state,
            next_actionable=operation.is_actionable,
            target_status=target_status,
            action=action,
            reason=reason,
        )
        rows.append(row)
        action_counts[action] += 1

    if apply:
        db.commit()
    else:
        db.rollback()

    return WooPrintQueueSyncResult(
        mode="apply" if apply else "dry-run",
        scanned=len(operations),
        changed=changed,
        action_counts=dict(sorted(action_counts.items())),
        rows=rows,
    )


def write_woo_print_queue_sync_csv(result: WooPrintQueueSyncResult, path: str | Path) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(WooPrintQueueSyncRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in result.rows:
            writer.writerow(asdict(row))


def _sync_decision(
    operation: OrderOperation,
    source: SourceReconciliationResult,
    *,
    source_status: str | None,
) -> tuple[str, str, str | None]:
    if not source.available:
        return "skip_source_unavailable", source.reason or source.status, None
    if not source_status:
        return "skip_missing_source_status", "Ymir returned no Woo status for this source order.", None
    if source_status == "processing":
        return "keep_processing_needs_printing", "Woo is still processing, so Cart remains in needs printing.", None
    if source_status in SAFE_INGEST_SOURCE_STATUSES:
        return "apply_source_ingest", f"Woo is {source_status}; applying existing source ingest state rules.", None

    target_status = _target_status_for_source_status(operation, source_status)
    if target_status:
        return (
            "mirror_source_status",
            f"Woo is {source_status}; moving Cart from needs printing to {target_status}.",
            target_status,
        )
    return (
        "manual_review_required",
        f"Woo is {source_status}; no safe automatic Cart queue transition is defined for this status.",
        None,
    )


def _source_status_from_result(source: SourceReconciliationResult) -> str | None:
    if source.source_status:
        return source.source_status.strip().lower()
    payload = (source.envelope or {}).get("payload") if isinstance(source.envelope, dict) else None
    if isinstance(payload, dict):
        raw_status = payload.get("source_order_status") or payload.get("order_status")
        if isinstance(raw_status, str) and raw_status.strip():
            return raw_status.strip().lower()
    return None


def _target_status_for_source_status(operation: OrderOperation, source_status: str) -> str | None:
    if source_status == "completed":
        return "pickup_completed" if _is_pickup_or_locker_operation(operation) else "delivered"
    return DIRECT_SOURCE_STATUS_TARGETS.get(source_status)


def _is_pickup_or_locker_operation(operation: OrderOperation) -> bool:
    haystack = " ".join(
        value.lower()
        for value in (
            operation.service_level_code,
            operation.route_code,
            operation.pickup_location_code,
            operation.pickup_location_label,
        )
        if value
    )
    return bool(operation.pickup_location_code) or "pickup" in haystack or "locker" in haystack


def _mirror_operation_status(
    db: Session,
    operation: OrderOperation,
    *,
    source_status: str | None,
    target_status: str,
) -> bool:
    if operation.current_status == target_status and operation.is_actionable == (target_status not in TERMINAL_ORDER_STATUSES):
        return False

    previous_status = operation.current_status
    operation.current_status = target_status
    operation.is_actionable = target_status not in TERMINAL_ORDER_STATUSES
    operation.latest_operational_event_at = datetime.now(UTC)
    db.add(
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type="woo_print_queue_status_mirrored",
            from_status=previous_status,
            to_status=target_status,
            actor_type="system",
            actor_ref="woo_needs_printing_sync",
            note=f"Woo status {source_status or 'unknown'} was mirrored from Cart needs printing.",
            occurred_at=operation.latest_operational_event_at,
        )
    )
    return True
