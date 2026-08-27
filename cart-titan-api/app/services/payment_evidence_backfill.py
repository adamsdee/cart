from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models.operations import OrderOperation
from app.models.resolutions import PaymentTransactionSnapshot
from app.services.source_reconciliation import fetch_source_reconciliation_envelope
from app.services.ymir_ingest import _update_existing_operation_from_ymir


@dataclass(frozen=True)
class PaymentEvidenceBackfillResult:
    scanned: int
    repaired: int
    no_payment_evidence: int
    not_found: int
    unsupported: int
    invalid_source: int
    unavailable: int
    unavailable_reasons: dict[str, int]
    failed: int
    dry_run: bool


def backfill_payment_evidence_from_ymir(
    db: Session,
    *,
    apply: bool = False,
    limit: int = 200,
    external_order_ref: str | None = None,
) -> PaymentEvidenceBackfillResult:
    operations = _candidate_operations(db, limit=limit, external_order_ref=external_order_ref)
    repaired = 0
    no_payment_evidence = 0
    not_found = 0
    unsupported = 0
    invalid_source = 0
    unavailable = 0
    unavailable_reasons: dict[str, int] = {}
    failed = 0

    for operation in operations:
        before_count = _payment_snapshot_count(db, operation)
        result = fetch_source_reconciliation_envelope(operation)
        if not result.available:
            if result.status == "not_found":
                not_found += 1
            elif result.status == "unsupported":
                unsupported += 1
            elif result.status == "invalid_source":
                invalid_source += 1
            else:
                unavailable += 1
                reason = result.reason or "unknown"
                unavailable_reasons[reason] = unavailable_reasons.get(reason, 0) + 1
            if not apply:
                db.rollback()
            continue

        envelope = dict(result.envelope or {})
        payload = envelope.get("payload") if isinstance(envelope.get("payload"), dict) else {}
        try:
            _update_existing_operation_from_ymir(
                db,
                operation=operation,
                payload=payload,
                envelope=envelope,
                allow_auto_reconcile=False,
                commit=False,
            )
            db.flush()
        except Exception:
            failed += 1
            db.rollback()
            continue

        after_count = _payment_snapshot_count(db, operation)
        if after_count > before_count:
            repaired += 1
        else:
            no_payment_evidence += 1

        if apply:
            db.commit()
        else:
            db.rollback()

    return PaymentEvidenceBackfillResult(
        scanned=len(operations),
        repaired=repaired,
        no_payment_evidence=no_payment_evidence,
        not_found=not_found,
        unsupported=unsupported,
        invalid_source=invalid_source,
        unavailable=unavailable,
        unavailable_reasons=unavailable_reasons,
        failed=failed,
        dry_run=not apply,
    )


def _candidate_operations(
    db: Session,
    *,
    limit: int,
    external_order_ref: str | None,
) -> list[OrderOperation]:
    snapshot_exists = exists().where(PaymentTransactionSnapshot.order_operation_id == OrderOperation.id)
    stmt = (
        select(OrderOperation)
        .where(OrderOperation.storefront_code == "woocommerce")
        .where(OrderOperation.payment_state == "cleared")
        .where(~snapshot_exists)
        .order_by(OrderOperation.placed_at.desc().nullslast(), OrderOperation.created_at.desc())
        .limit(limit)
    )
    if external_order_ref:
        stmt = stmt.where(OrderOperation.external_order_ref == external_order_ref)
    return list(db.scalars(stmt))


def _payment_snapshot_count(db: Session, operation: OrderOperation) -> int:
    return int(
        db.scalar(
            select(func.count(PaymentTransactionSnapshot.id)).where(
                PaymentTransactionSnapshot.order_operation_id == operation.id
            )
        )
        or 0
    )
