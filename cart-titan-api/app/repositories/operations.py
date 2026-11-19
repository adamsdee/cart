from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session
from app.services.fulfillment_attempts import current_rows

from app.models.operations import (
    FulfillmentEvent,
    HandoverRecord,
    OrderOperation,
    OrderOperationLine,
    PrintBatch,
    PrintBatchItem,
    ProviderAssignment,
    ProviderOrderSubmission,
    ProviderStatusUpdate,
    QualityCheck,
)
from app.models.resolutions import PaymentTransactionSnapshot, ResolutionCase, ResolutionEvent, ResolutionExecutionEffect, ResolutionFinancialReceipt


@dataclass(frozen=True)
class OrderOperationContext:
    operation: OrderOperation
    lines: list[OrderOperationLine]
    assignments: list[ProviderAssignment]
    provider_updates: list[ProviderStatusUpdate]
    quality_checks: list[QualityCheck]
    handovers: list[HandoverRecord]
    resolutions: list[ResolutionCase]
    payment_snapshots: list[PaymentTransactionSnapshot]
    provider_order_submissions: list[ProviderOrderSubmission]
    print_batch_ids: list[UUID]
    resolution_effects: list[ResolutionExecutionEffect] = field(default_factory=list)
    financial_receipts: list[ResolutionFinancialReceipt] = field(default_factory=list)


def list_order_operations(db: Session, *, search: str | None = None) -> list[OrderOperation]:
    stmt: Select[tuple[OrderOperation]] = select(OrderOperation).order_by(
        OrderOperation.latest_operational_event_at.desc(),
        OrderOperation.created_at.desc(),
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            OrderOperation.external_order_ref.ilike(pattern)
            | OrderOperation.customer_name_snapshot.ilike(pattern)
            | OrderOperation.route_code.ilike(pattern)
            | OrderOperation.channel_code.ilike(pattern)
        )
    return list(db.scalars(stmt))


def get_order_operation(db: Session, order_operation_id: UUID) -> OrderOperation | None:
    return db.get(OrderOperation, order_operation_id)


def get_order_operation_by_source(db: Session, *, storefront_code: str, external_order_ref: str) -> OrderOperation | None:
    return db.scalar(
        select(OrderOperation).where(
            OrderOperation.storefront_code == storefront_code,
            OrderOperation.external_order_ref == external_order_ref,
        )
    )


def get_order_operation_context(db: Session, order_operation_id: UUID) -> OrderOperationContext | None:
    operation = get_order_operation(db, order_operation_id)
    if operation is None:
        return None

    lines = list(
        db.scalars(
            select(OrderOperationLine)
            .where(OrderOperationLine.order_operation_id == order_operation_id)
            .order_by(OrderOperationLine.created_at.asc())
        )
    )
    assignments = list(
        db.scalars(
            select(ProviderAssignment)
            .where(ProviderAssignment.order_operation_id == order_operation_id)
            .order_by(ProviderAssignment.assigned_at.desc())
        )
    )
    provider_updates = list(
        db.scalars(
            select(ProviderStatusUpdate)
            .where(ProviderStatusUpdate.order_operation_id == order_operation_id)
            .order_by(ProviderStatusUpdate.submitted_at.desc(), ProviderStatusUpdate.ingested_at.desc())
        )
    )
    quality_checks = list(
        db.scalars(
            select(QualityCheck)
            .where(QualityCheck.order_operation_id == order_operation_id)
            .order_by(QualityCheck.checked_at.desc())
        )
    )
    handovers = list(
        db.scalars(
            select(HandoverRecord)
            .where(HandoverRecord.order_operation_id == order_operation_id)
            .order_by(HandoverRecord.handed_over_at.desc())
        )
    )
    resolutions = list(
        db.scalars(
            select(ResolutionCase)
            .where(ResolutionCase.order_operation_id == order_operation_id)
            .order_by(ResolutionCase.created_at.desc())
        )
    )
    payment_snapshots = list(
        db.scalars(
            select(PaymentTransactionSnapshot)
            .where(PaymentTransactionSnapshot.order_operation_id == order_operation_id)
            .order_by(PaymentTransactionSnapshot.created_at.desc())
        )
    )
    provider_order_submissions = list(
        db.scalars(
            select(ProviderOrderSubmission)
            .where(ProviderOrderSubmission.order_operation_id == order_operation_id)
            .order_by(ProviderOrderSubmission.submitted_at.desc())
        )
    )
    print_batch_ids = [
        row[0]
        for row in db.execute(
            select(PrintBatchItem.print_batch_id)
            .where(PrintBatchItem.order_operation_id == order_operation_id)
            .order_by(PrintBatchItem.print_batch_id.asc())
        )
    ]
    return OrderOperationContext(
        operation=operation,
        lines=lines,
        assignments=current_rows(operation, assignments, "assigned_at"),
        provider_updates=current_rows(operation, provider_updates, "submitted_at"),
        quality_checks=current_rows(operation, quality_checks, "checked_at"),
        handovers=current_rows(operation, handovers, "handed_over_at"),
        resolutions=resolutions,
        payment_snapshots=payment_snapshots,
        provider_order_submissions=current_rows(operation, provider_order_submissions, "submitted_at"),
        print_batch_ids=print_batch_ids,
        resolution_effects=list(db.scalars(select(ResolutionExecutionEffect).join(ResolutionCase).where(
            ResolutionCase.order_operation_id == order_operation_id))),
        financial_receipts=list(db.scalars(select(ResolutionFinancialReceipt).join(ResolutionCase).where(
            ResolutionCase.order_operation_id==order_operation_id))),
    )


def list_contexts_for_operations(db: Session, operations: list[OrderOperation]) -> dict[UUID, OrderOperationContext]:
    if not operations:
        return {}
    operation_ids = [operation.id for operation in operations]

    lines_by_id: dict[UUID, list[OrderOperationLine]] = defaultdict(list)
    for row in db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id.in_(operation_ids))):
        lines_by_id[row.order_operation_id].append(row)

    assignments_by_id: dict[UUID, list[ProviderAssignment]] = defaultdict(list)
    for row in db.scalars(
        select(ProviderAssignment)
        .where(ProviderAssignment.order_operation_id.in_(operation_ids))
        .order_by(ProviderAssignment.assigned_at.desc())
    ):
        assignments_by_id[row.order_operation_id].append(row)

    provider_updates_by_id: dict[UUID, list[ProviderStatusUpdate]] = defaultdict(list)
    for row in db.scalars(
        select(ProviderStatusUpdate)
        .where(ProviderStatusUpdate.order_operation_id.in_(operation_ids))
        .order_by(ProviderStatusUpdate.submitted_at.desc(), ProviderStatusUpdate.ingested_at.desc())
    ):
        provider_updates_by_id[row.order_operation_id].append(row)

    quality_checks_by_id: dict[UUID, list[QualityCheck]] = defaultdict(list)
    for row in db.scalars(
        select(QualityCheck)
        .where(QualityCheck.order_operation_id.in_(operation_ids))
        .order_by(QualityCheck.checked_at.desc())
    ):
        quality_checks_by_id[row.order_operation_id].append(row)

    handovers_by_id: dict[UUID, list[HandoverRecord]] = defaultdict(list)
    for row in db.scalars(
        select(HandoverRecord)
        .where(HandoverRecord.order_operation_id.in_(operation_ids))
        .order_by(HandoverRecord.handed_over_at.desc())
    ):
        handovers_by_id[row.order_operation_id].append(row)

    resolutions_by_id: dict[UUID, list[ResolutionCase]] = defaultdict(list)
    for row in db.scalars(
        select(ResolutionCase)
        .where(ResolutionCase.order_operation_id.in_(operation_ids))
        .order_by(ResolutionCase.created_at.desc())
    ):
        resolutions_by_id[row.order_operation_id].append(row)

    payment_by_id: dict[UUID, list[PaymentTransactionSnapshot]] = defaultdict(list)
    for row in db.scalars(
        select(PaymentTransactionSnapshot)
        .where(PaymentTransactionSnapshot.order_operation_id.in_(operation_ids))
        .order_by(PaymentTransactionSnapshot.created_at.desc())
    ):
        payment_by_id[row.order_operation_id].append(row)

    provider_order_submissions_by_id: dict[UUID, list[ProviderOrderSubmission]] = defaultdict(list)
    for row in db.scalars(
        select(ProviderOrderSubmission)
        .where(ProviderOrderSubmission.order_operation_id.in_(operation_ids))
        .order_by(ProviderOrderSubmission.submitted_at.desc())
    ):
        provider_order_submissions_by_id[row.order_operation_id].append(row)

    print_batch_ids_by_id: dict[UUID, list[UUID]] = defaultdict(list)
    for print_batch_id, order_operation_id in db.execute(
        select(PrintBatchItem.print_batch_id, PrintBatchItem.order_operation_id).where(
            PrintBatchItem.order_operation_id.in_(operation_ids)
        )
    ):
        print_batch_ids_by_id[order_operation_id].append(print_batch_id)

    effects_by_id: dict[UUID, list[ResolutionExecutionEffect]] = defaultdict(list)
    for effect, order_id in db.execute(select(ResolutionExecutionEffect, ResolutionCase.order_operation_id)
        .join(ResolutionCase).where(ResolutionCase.order_operation_id.in_(operation_ids))):
        effects_by_id[order_id].append(effect)
    receipts_by_id:dict[UUID,list[ResolutionFinancialReceipt]]=defaultdict(list)
    for receipt,order_id in db.execute(select(ResolutionFinancialReceipt,ResolutionCase.order_operation_id)
        .join(ResolutionCase).where(ResolutionCase.order_operation_id.in_(operation_ids))):
        receipts_by_id[order_id].append(receipt)

    return {
        operation.id: OrderOperationContext(
            operation=operation,
            lines=lines_by_id[operation.id],
            assignments=current_rows(operation, assignments_by_id[operation.id], "assigned_at"),
            provider_updates=current_rows(operation, provider_updates_by_id[operation.id], "submitted_at"),
            quality_checks=current_rows(operation, quality_checks_by_id[operation.id], "checked_at"),
            handovers=current_rows(operation, handovers_by_id[operation.id], "handed_over_at"),
            resolutions=resolutions_by_id[operation.id],
            payment_snapshots=payment_by_id[operation.id],
            provider_order_submissions=current_rows(operation, provider_order_submissions_by_id[operation.id], "submitted_at"),
            print_batch_ids=print_batch_ids_by_id[operation.id],
            resolution_effects=effects_by_id[operation.id],
            financial_receipts=receipts_by_id[operation.id],
        )
        for operation in operations
    }


def list_fulfillment_events(db: Session, order_operation_id: UUID) -> list[FulfillmentEvent]:
    return list(
        db.scalars(
            select(FulfillmentEvent)
            .where(FulfillmentEvent.order_operation_id == order_operation_id)
            .order_by(FulfillmentEvent.occurred_at.desc())
        )
    )


def get_fulfillment_event(db: Session, fulfillment_event_id: UUID) -> FulfillmentEvent | None:
    return db.get(FulfillmentEvent, fulfillment_event_id)


def list_resolution_events(db: Session, order_operation_id: UUID) -> list[ResolutionEvent]:
    return list(
        db.scalars(
            select(ResolutionEvent)
            .join(ResolutionCase, ResolutionCase.id == ResolutionEvent.resolution_case_id)
            .where(ResolutionCase.order_operation_id == order_operation_id)
            .order_by(ResolutionEvent.created_at.desc())
        )
    )


def get_resolution_case(db: Session, resolution_case_id: UUID) -> ResolutionCase | None:
    return db.get(ResolutionCase, resolution_case_id)


def create_print_batch(db: Session, batch: PrintBatch, order_operation_ids: list[UUID]) -> PrintBatch:
    db.add(batch)
    db.flush()
    for order_operation_id in order_operation_ids:
        db.add(PrintBatchItem(print_batch_id=batch.id, order_operation_id=order_operation_id))
    db.flush()
    return batch


def create_quality_check(db: Session, row: QualityCheck) -> QualityCheck:
    db.add(row)
    db.flush()
    return row


def create_provider_assignment(db: Session, row: ProviderAssignment) -> ProviderAssignment:
    db.add(row)
    db.flush()
    return row


def create_provider_status_update(db: Session, row: ProviderStatusUpdate) -> ProviderStatusUpdate:
    db.add(row)
    db.flush()
    return row


def create_handover_record(db: Session, row: HandoverRecord) -> HandoverRecord:
    db.add(row)
    db.flush()
    return row


def create_fulfillment_event(db: Session, row: FulfillmentEvent) -> FulfillmentEvent:
    db.add(row)
    db.flush()
    return row


def create_resolution_case(db: Session, row: ResolutionCase) -> ResolutionCase:
    db.add(row)
    db.flush()
    return row


def create_resolution_event(db: Session, row: ResolutionEvent) -> ResolutionEvent:
    db.add(row)
    db.flush()
    return row


def create_resolution_execution_effect(db: Session, row: ResolutionExecutionEffect) -> ResolutionExecutionEffect:
    db.add(row)
    db.flush()
    return row


def create_payment_snapshot(db: Session, row: PaymentTransactionSnapshot) -> PaymentTransactionSnapshot:
    db.add(row)
    db.flush()
    return row
