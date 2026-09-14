from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import OrderOperation
from app.services.source_reconciliation import SourceReconciliationResult, fetch_source_reconciliation_envelope
from app.services.ymir_ingest import ingest_ymir_normalized_order


SAFE_INGEST_SOURCE_STATUSES = frozenset({"cancelled", "failed", "refunded", "pending", "on-hold", "on_hold"})


@dataclass(frozen=True)
class WooPrintQueueSyncRow:
    order_operation_id: str
    external_order_ref: str
    source_ref: str | None
    source_status: str | None
    previous_status: str
    previous_payment_state: str
    previous_actionable: bool
    next_status: str
    next_payment_state: str
    next_actionable: bool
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
    source_fetcher: SourceFetcher = fetch_source_reconciliation_envelope,
    ingest_order: IngestOrder = ingest_ymir_normalized_order,
) -> WooPrintQueueSyncResult:
    operations = list(
        db.scalars(
            select(OrderOperation)
            .where(OrderOperation.storefront_code == "woocommerce")
            .where(OrderOperation.channel_code == "ECOM")
            .where(OrderOperation.current_status == "needs_printing")
            .order_by(OrderOperation.placed_at.desc().nullslast(), OrderOperation.created_at.desc())
            .limit(limit)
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
        action, reason = _sync_decision(source, source_status=source_status)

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

        row = WooPrintQueueSyncRow(
            order_operation_id=str(operation.id),
            external_order_ref=str(operation.external_order_ref),
            source_ref=source.source_ref,
            source_status=source_status,
            previous_status=before_status,
            previous_payment_state=before_payment_state,
            previous_actionable=before_actionable,
            next_status=operation.current_status,
            next_payment_state=operation.payment_state,
            next_actionable=operation.is_actionable,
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


def _sync_decision(source: SourceReconciliationResult, *, source_status: str | None) -> tuple[str, str]:
    if not source.available:
        return "skip_source_unavailable", source.reason or source.status
    if not source_status:
        return "skip_missing_source_status", "Ymir returned no Woo status for this source order."
    if source_status == "processing":
        return "keep_processing_needs_printing", "Woo is still processing, so Cart remains in needs printing."
    if source_status in SAFE_INGEST_SOURCE_STATUSES:
        return "apply_source_ingest", f"Woo is {source_status}; applying existing source ingest state rules."
    return (
        "manual_review_required",
        f"Woo is {source_status}; no safe automatic Cart queue transition is defined for this status.",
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
