from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.domain.workflow import DELIVERY_ATTENTION_STATUSES, DELIVERY_QUEUE_BUCKETS, ORDER_QUEUE_BUCKETS, TERMINAL_ORDER_STATUSES
from app.models.operations import (
    FulfillmentEvent,
    FulfillmentRoute,
    HandoverRecord,
    OrderOperation,
    PrintBatch,
    Provider,
    ProviderAssignment,
    ProviderStatusUpdate,
    QualityCheck,
)
from app.models.resolutions import ResolutionCase, ResolutionEvent
from app.models.resolutions import PaymentTransactionSnapshot, ResolutionExecutionEffect
from app.repositories.providers import list_providers
from app.repositories.operations import (
    OrderOperationContext,
    create_fulfillment_event,
    create_handover_record,
    create_print_batch,
    create_provider_assignment,
    create_provider_status_update,
    create_quality_check,
    create_payment_snapshot,
    create_resolution_case,
    create_resolution_event,
    create_resolution_execution_effect,
    get_resolution_case,
    get_order_operation,
    get_order_operation_context,
    list_contexts_for_operations,
    list_fulfillment_events,
    list_order_operations,
    list_resolution_events,
)
from app.schemas.operations import (
    AssignmentResponse,
    DeliveryAssignmentOptionResponse,
    DeliveryAssignmentOptionsResponse,
    OrderDetailResponse,
    OrderLineResponse,
    OrderQueueItem,
    PaymentSnapshotResponse,
    QueueBucketSummary,
    ResolutionCaseResponse,
    TimelineEntry,
)
from app.services.token_auth import AuthContext
from app.services.provider_directory import provider_supports_assignment


QUEUE_LABELS = {
    "finance_all": "All Finance Records",
    "payment_mismatch": "Payment Mismatch",
    "missing_reference": "Missing Reference",
    "pending_settlement": "Pending Settlement",
    "settlement_exception": "Settlement Exception",
    "refund_ready": "Refund Ready",
    "needs_printing": "Needs Printing",
    "ready_to_pack": "Ready to Pack",
    "picked": "Picked",
    "ready": "Ready",
    "needs_resolution": "Needs Resolution",
    "closed": "Closed",
    "finance_review": "Finance Review",
    "in_progress": "In Progress",
    "needs_attention": "Needs Attention",
    "completed": "Completed",
}

FINANCE_QUEUE_BUCKETS = [
    "finance_all",
    "finance_review",
    "payment_mismatch",
    "missing_reference",
    "pending_settlement",
    "settlement_exception",
    "refund_ready",
]


@dataclass(frozen=True)
class ClassifiedOperation:
    bucket: str
    blocked_reason: str | None


def list_orders_queue(
    db: Session,
    *,
    auth: AuthContext,
    bucket: str,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[QueueBucketSummary], list[OrderQueueItem], int]:
    if bucket in FINANCE_QUEUE_BUCKETS:
        return list_finance_orders_queue(db, auth=auth, bucket=bucket, search=search, limit=limit, offset=offset)
    if bucket not in ORDER_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown queue bucket")
    operations = list_order_operations(db, search=search)
    contexts = list_contexts_for_operations(db, operations)

    visible_buckets = _visible_order_buckets(auth)
    counts = {key: 0 for key in visible_buckets}
    items: list[OrderQueueItem] = []
    total = 0
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_order_bucket(context)
        if classified.bucket in counts:
            counts[classified.bucket] += 1
        if classified.bucket != bucket:
            continue
        if bucket not in visible_buckets:
            continue
        total += 1
        if total <= offset or len(items) >= limit:
            continue
        items.append(_build_queue_item(context, classified))

    summaries = [
        QueueBucketSummary(key=key, label=QUEUE_LABELS[key], count=counts.get(key, 0), is_visible=True)
        for key in visible_buckets
    ]
    return summaries, items, total


def list_finance_orders_queue(
    db: Session,
    *,
    auth: AuthContext,
    bucket: str,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[QueueBucketSummary], list[OrderQueueItem], int]:
    if bucket not in FINANCE_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown queue bucket")
    if not _can_view_finance_lane(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    operations = list_order_operations(db, search=search)
    contexts = list_contexts_for_operations(db, operations)

    counts = {"finance_all": 0, "finance_review": 0}
    for key in FINANCE_QUEUE_BUCKETS[2:]:
        counts[key] = 0
    items: list[OrderQueueItem] = []
    total = 0
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_order_bucket(context)
        counts["finance_all"] += 1
        if classified.bucket == "finance_review":
            counts["finance_review"] += 1
        for finance_bucket in FINANCE_QUEUE_BUCKETS[2:]:
            if _matches_finance_bucket(context, classified, finance_bucket):
                counts[finance_bucket] += 1
        if not _include_in_finance_bucket(context, classified, bucket):
            continue
        total += 1
        if total <= offset or len(items) >= limit:
            continue
        items.append(_build_queue_item(context, classified))

    summaries = [
        QueueBucketSummary(key=key, label=QUEUE_LABELS[key], count=counts[key], is_visible=True)
        for key in FINANCE_QUEUE_BUCKETS
    ]
    return summaries, items, total


def list_deliveries_queue(
    db: Session,
    *,
    bucket: str,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[QueueBucketSummary], list[OrderQueueItem], int]:
    if bucket not in DELIVERY_QUEUE_BUCKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown delivery bucket")
    operations = list_order_operations(db, search=search)
    contexts = list_contexts_for_operations(db, operations)
    counts = {key: 0 for key in DELIVERY_QUEUE_BUCKETS}
    items: list[OrderQueueItem] = []
    total = 0
    for operation in operations:
        context = contexts[operation.id]
        classified = classify_delivery_bucket(context)
        if classified is None:
            continue
        counts[classified.bucket] += 1
        if classified.bucket == bucket:
            total += 1
            if total <= offset or len(items) >= limit:
                continue
            items.append(_build_queue_item(context, classified))
    summaries = [
        QueueBucketSummary(key=key, label=QUEUE_LABELS[key], count=counts[key], is_visible=True)
        for key in DELIVERY_QUEUE_BUCKETS
    ]
    return summaries, items, total


def get_order_detail(db: Session, order_operation_id: UUID) -> OrderDetailResponse:
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    operation = context.operation
    return OrderDetailResponse(
        id=operation.id,
        external_order_ref=operation.external_order_ref,
        storefront_code=operation.storefront_code,
        channel_code=operation.channel_code,
        route_code=operation.route_code,
        service_level_code=operation.service_level_code,
        current_status=operation.current_status,
        payment_state=operation.payment_state,
        customer_name_snapshot=operation.customer_name_snapshot,
        customer_ref=operation.customer_ref,
        currency_code=operation.currency_code,
        order_total_amount=operation.order_total_amount,
        checkout_delivery_charge_amount=operation.checkout_delivery_charge_amount,
        odoo_sale_order_ref=operation.odoo_sale_order_ref,
        odoo_delivery_ref=operation.odoo_delivery_ref,
        placed_at=operation.placed_at,
        created_at=operation.created_at,
        lines=[
            OrderLineResponse(
                id=line.id,
                sku=line.sku,
                product_name_snapshot=line.product_name_snapshot,
                variant_name_snapshot=line.variant_name_snapshot,
                quantity_ordered=line.quantity_ordered,
                line_total_amount=line.line_total_amount,
            )
            for line in context.lines
        ],
        assignments=[
            AssignmentResponse(
                id=row.id,
                provider_code=row.provider_code,
                provider_name=(db.get(Provider, row.provider_code).provider_name if db.get(Provider, row.provider_code) else None),
                provider_mode=row.provider_mode,
                assignment_status=row.assignment_status,
                provider_reference=row.provider_reference,
                estimated_delivery_cost_amount=row.estimated_delivery_cost_amount,
                actual_delivery_cost_amount=row.actual_delivery_cost_amount,
                assigned_at=row.assigned_at,
                note=row.note,
            )
            for row in context.assignments
        ],
        resolutions=[
            ResolutionCaseResponse(
                id=row.id,
                resolution_type=row.resolution_type,
                current_status=row.current_status,
                request_channel=row.request_channel,
                request_source=row.request_source,
                request_reason_code=row.request_reason_code,
                request_reason_note=row.request_reason_note,
                financial_effect_mode=row.financial_effect_mode,
                created_at=row.created_at,
            )
            for row in context.resolutions
        ],
        payment_snapshots=[
            PaymentSnapshotResponse(
                id=row.id,
                payment_provider_code=row.payment_provider_code,
                payment_method_code=row.payment_method_code,
                provider_transaction_ref=row.provider_transaction_ref,
                amount_captured=row.amount_captured,
                currency_code=row.currency_code,
                payment_status=row.payment_status,
                verification_status=row.verification_status,
                settlement_status=_derive_settlement_status(row),
                verified_at=row.verified_at,
            )
            for row in context.payment_snapshots
        ],
        print_batch_ids=context.print_batch_ids,
    )


def list_delivery_assignment_options(db: Session, *, order_operation_id: UUID) -> DeliveryAssignmentOptionsResponse:
    context = _require_operation_context(db, order_operation_id)
    route = db.get(FulfillmentRoute, context.operation.route_code)
    required_fulfillment_method_code = _resolve_required_fulfillment_method_code(route)
    items: list[DeliveryAssignmentOptionResponse] = []
    for provider in list_providers(db):
        is_supported, _ = provider_supports_assignment(
            provider,
            required_fulfillment_method_code=required_fulfillment_method_code,
        )
        if not is_supported:
            continue
        items.append(
            DeliveryAssignmentOptionResponse(
                provider_code=provider.provider_code,
                provider_name=provider.provider_name,
                provider_mode=provider.provider_mode,
                fulfillment_method_codes=list(provider.fulfillment_method_codes or []),
                service_codes=list(provider.service_codes or []),
                coverage_codes=list(provider.coverage_codes or []),
                default_cost_policy=provider.default_cost_policy,
                supports_api=provider.supports_api,
                requires_manual_update=provider.requires_manual_update,
                integration_enabled=provider.integration_enabled,
            )
        )
    return DeliveryAssignmentOptionsResponse(
        order_operation_id=context.operation.id,
        route_code=context.operation.route_code,
        required_fulfillment_method_code=required_fulfillment_method_code,
        items=items,
    )


def get_timeline(db: Session, order_operation_id: UUID) -> list[TimelineEntry]:
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    events = [
        TimelineEntry(
            source="workflow",
            event_type=row.event_type,
            occurred_at=row.occurred_at,
            actor=row.actor_ref,
            from_status=row.from_status,
            to_status=row.to_status,
            note=row.note,
        )
        for row in list_fulfillment_events(db, order_operation_id)
    ]
    events.extend(
        TimelineEntry(
            source="resolution",
            event_type=row.event_type,
            occurred_at=row.created_at,
            actor=row.actor_ref,
            from_status=None,
            to_status=None,
            note=row.event_note,
        )
        for row in list_resolution_events(db, order_operation_id)
    )
    events.sort(key=lambda row: row.occurred_at, reverse=True)
    return events


def create_print_batch_for_orders(db: Session, *, auth: AuthContext, order_operation_ids: list[UUID], note: str | None = None) -> UUID:
    contexts = _require_operations(db, order_operation_ids)
    for context in contexts:
        classified = classify_order_bucket(context)
        if classified.bucket != "needs_printing":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only needs-printing orders can be printed")
        _require_actionable(context.operation)

    batch = PrintBatch(
        batch_type="daily_slip_run" if len(order_operation_ids) > 1 else "single_order_slip",
        printed_by=auth.email,
        document_count=len(order_operation_ids),
        note=note,
    )
    create_print_batch(db, batch, [context.operation.id for context in contexts])
    for context in contexts:
        _transition_operation(
            db,
            context.operation,
            to_status="ready_to_pack",
            event_type="slip_printed",
            actor_ref=auth.email,
            note=note,
        )
    db.commit()
    return batch.id


def mark_picked(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id)
    _require_actionable(context.operation)
    if context.operation.current_status != "ready_to_pack":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="finish printing before marking this order picked")
    _transition_operation(db, context.operation, "picked", "order_picked", auth.email, note)
    db.commit()


def mark_ready(db: Session, *, auth: AuthContext, order_operation_id: UUID, qc_reason_code: str | None = None, qc_note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id)
    if context.operation.current_status != "picked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order has not been picked yet")
    create_quality_check(
        db,
        QualityCheck(
            order_operation_id=order_operation_id,
            qc_result="passed",
            qc_reason_code=qc_reason_code,
            qc_note=qc_note,
            checked_by=auth.email,
        ),
    )
    _transition_operation(db, context.operation, "ready", "qc_passed", auth.email, qc_note)
    db.commit()


def return_for_rework(db: Session, *, auth: AuthContext, order_operation_id: UUID, qc_reason_code: str | None = None, qc_note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id)
    if context.operation.current_status != "picked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order has not been picked yet")
    create_quality_check(
        db,
        QualityCheck(
            order_operation_id=order_operation_id,
            qc_result="failed",
            qc_reason_code=qc_reason_code,
            qc_note=qc_note,
            checked_by=auth.email,
        ),
    )
    _transition_operation(db, context.operation, "ready_to_pack", "qc_rework_requested", auth.email, qc_note)
    db.commit()


def override_order_status(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    target_status: str,
    note: str | None = None,
) -> None:
    if target_status not in {"needs_printing", "ready_to_pack", "picked", "ready"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid override target")
    context = _require_operation_context(db, order_operation_id)
    current_status = context.operation.current_status
    workflow = ["needs_printing", "ready_to_pack", "picked", "ready"]
    if current_status not in workflow:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="this order is outside the controlled pre-dispatch workflow")
    if workflow.index(target_status) >= workflow.index(current_status):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="override target must move the order backward")
    _transition_operation(db, context.operation, target_status, "status_overridden", auth.email, note)
    db.commit()


def send_to_finance_review(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None = None) -> None:
    context = _require_operation_context(db, order_operation_id)
    _require_finance_lane_access(auth)
    _transition_operation(db, context.operation, "finance_review", "sent_to_finance_review", auth.email, note)
    db.commit()


def add_finance_note(db: Session, *, auth: AuthContext, order_operation_id: UUID, note: str | None) -> None:
    _require_finance_lane_access(auth)
    if not note or not note.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="finance note is required")
    context = _require_operation_context(db, order_operation_id)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="finance_note_added",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note.strip(),
        ),
    )
    context.operation.latest_operational_event_at = datetime.now(UTC)
    db.commit()


def open_resolution_case(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    resolution_type: str,
    request_source: str,
    request_channel: str,
    request_reason_code: str | None,
    request_reason_note: str | None,
    financial_effect_mode: str | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    row = create_resolution_case(
        db,
        ResolutionCase(
            order_operation_id=order_operation_id,
            resolution_type=resolution_type,
            resolution_stage="pre_handover" if context.operation.current_status in {"needs_printing", "ready_to_pack", "picked", "ready"} else "post_handover",
            current_status="requested",
            requested_by_actor_ref=auth.email,
            requested_by_actor_role=",".join(auth.role_codes),
            request_source=request_source,
            request_channel=request_channel,
            request_reason_code=request_reason_code,
            request_reason_note=request_reason_note,
            requires_approval=True,
            financial_effect_mode=financial_effect_mode,
        ),
    )
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=row.id,
            event_type="request_opened",
            event_note=request_reason_note,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    _transition_operation(db, context.operation, "needs_resolution", "resolution_case_opened", auth.email, request_reason_note)
    db.commit()
    return row.id


def record_payment_snapshot(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    payment_provider_code: str,
    payment_method_code: str | None,
    provider_transaction_ref: str | None,
    provider_payment_id: str | None,
    channel_transaction_ref: str | None,
    merchant_reference: str | None,
    amount_authorized: Decimal | None,
    amount_captured: Decimal | None,
    currency_code: str,
    payment_status: str,
    verification_status: str,
    verification_source: str | None,
    raw_reference_snapshot_json: dict | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    snapshot = create_payment_snapshot(
        db,
        PaymentTransactionSnapshot(
            order_operation_id=order_operation_id,
            payment_provider_code=payment_provider_code,
            payment_method_code=payment_method_code,
            provider_transaction_ref=provider_transaction_ref,
            provider_payment_id=provider_payment_id,
            channel_transaction_ref=channel_transaction_ref,
            merchant_reference=merchant_reference,
            amount_authorized=amount_authorized,
            amount_captured=amount_captured,
            currency_code=currency_code,
            payment_status=payment_status,
            verification_status=verification_status,
            verified_at=datetime.now(UTC) if verification_status == "verified" else None,
            verification_source=verification_source,
            raw_reference_snapshot_json=raw_reference_snapshot_json,
        ),
    )
    if verification_status == "verified" and payment_status in {"paid", "captured", "success"}:
        context.operation.payment_state = "cleared"
        context.operation.is_actionable = True
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="payment_snapshot_recorded",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=f"{payment_provider_code}:{verification_status}",
        ),
    )
    db.commit()
    return snapshot.id


def approve_resolution_case(
    db: Session,
    *,
    auth: AuthContext,
    resolution_case_id: UUID,
    note: str | None,
    customer_visible_outcome: str | None,
) -> UUID:
    case = _require_resolution_case(db, resolution_case_id)
    context = _require_operation_context(db, case.order_operation_id)
    _require_resolution_approval_permission(auth, case)
    if case.current_status not in {"requested", "awaiting_review"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="resolution case is not awaiting approval")
    case.current_status = "approved"
    case.approved_by_actor_ref = auth.email
    case.approved_at = datetime.now(UTC)
    case.customer_visible_outcome = customer_visible_outcome
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=case.id,
            event_type="approved",
            event_note=note,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=context.operation.id,
            event_type="resolution_case_approved",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note,
        ),
    )
    db.commit()
    return context.operation.id


def record_resolution_effect(
    db: Session,
    *,
    auth: AuthContext,
    resolution_case_id: UUID,
    effect_type: str,
    effect_status: str,
    target_system: str,
    target_reference: str | None,
    failure_reason: str | None,
    note: str | None,
) -> tuple[UUID, UUID]:
    case = _require_resolution_case(db, resolution_case_id)
    context = _require_operation_context(db, case.order_operation_id)
    if effect_type in {"refund", "payment_reversal"} and "refund.initiate" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if case.current_status != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="resolution case must be approved first")
    effect = create_resolution_execution_effect(
        db,
        ResolutionExecutionEffect(
            resolution_case_id=resolution_case_id,
            effect_type=effect_type,
            effect_status=effect_status,
            target_system=target_system,
            target_reference=target_reference,
            failure_reason=failure_reason,
        ),
    )
    create_resolution_event(
        db,
        ResolutionEvent(
            resolution_case_id=case.id,
            event_type=f"{effect_type}_{effect_status}",
            event_note=note or failure_reason,
            actor_ref=auth.email,
            actor_role=",".join(auth.role_codes),
            event_source="internal",
        ),
    )
    if effect_status in {"succeeded", "completed"}:
        case.current_status = "closed"
        _transition_operation(db, context.operation, "closed", "resolution_effect_completed", auth.email, note or effect_type)
    db.commit()
    return context.operation.id, effect.id


def assign_provider(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_code: str,
    provider_mode: str,
    estimated_delivery_cost_amount: Decimal | None,
    note: str | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    if context.operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready orders can be assigned")
    provider = db.get(Provider, provider_code)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider not found")
    route = db.get(FulfillmentRoute, context.operation.route_code)
    required_fulfillment_method_code = _resolve_required_fulfillment_method_code(route)
    is_supported, blocked_reason = provider_supports_assignment(
        provider,
        required_fulfillment_method_code=required_fulfillment_method_code,
    )
    if not is_supported:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=blocked_reason or "provider cannot be assigned")
    if provider_mode != provider.provider_mode:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="provider mode does not match provider configuration")
    row = create_provider_assignment(
        db,
        ProviderAssignment(
            order_operation_id=order_operation_id,
            provider_code=provider_code,
            provider_mode=provider.provider_mode,
            assignment_status="assigned",
            assigned_by=auth.email,
            estimated_delivery_cost_amount=estimated_delivery_cost_amount,
            note=note,
        ),
    )
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="provider_assigned",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note or provider_code,
        ),
    )
    db.commit()
    return row.id


def record_handover(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    handover_mode: str,
    handover_party_type: str,
    handover_party_ref: str | None,
    note: str | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    if context.operation.current_status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="only ready orders can be handed over")
    row = create_handover_record(
        db,
        HandoverRecord(
            order_operation_id=order_operation_id,
            handover_mode=handover_mode,
            handover_party_type=handover_party_type,
            handover_party_ref=handover_party_ref,
            handover_status="completed",
            handed_over_by=auth.email,
            note=note,
        ),
    )
    _transition_operation(db, context.operation, "in_progress", "handover_recorded", auth.email, note)
    db.commit()
    return row.id


def add_provider_status_update(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_code: str,
    provider_assignment_id: UUID,
    update_source_type: str,
    provider_status_code: str,
    mapped_internal_status: str,
    submitted_by_ref: str | None,
    submitted_by_display: str | None,
    status_note: str | None,
    actual_delivery_cost_amount: Decimal | None,
) -> UUID:
    context = _require_operation_context(db, order_operation_id)
    assignment = next((candidate for candidate in context.assignments if candidate.id == provider_assignment_id), None)
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider assignment not found")
    if actual_delivery_cost_amount is not None:
        assignment.actual_delivery_cost_amount = actual_delivery_cost_amount
        assignment.actual_delivery_cost_confirmed_at = datetime.now(UTC)
    row = create_provider_status_update(
        db,
        ProviderStatusUpdate(
            order_operation_id=order_operation_id,
            provider_assignment_id=provider_assignment_id,
            provider_code=provider_code,
            update_source_type=update_source_type,
            submitted_by_ref=submitted_by_ref or auth.email,
            submitted_by_display=submitted_by_display,
            provider_status_code=provider_status_code,
            mapped_internal_status=mapped_internal_status,
            status_note=status_note,
            actual_delivery_cost_amount=actual_delivery_cost_amount,
        ),
    )
    if mapped_internal_status in {"in_progress", "delivered", "delivery_exception", "returned"}:
        _transition_operation(db, context.operation, mapped_internal_status, "provider_status_updated", auth.email, status_note)
    else:
        create_fulfillment_event(
            db,
            FulfillmentEvent(
                order_operation_id=order_operation_id,
                event_type="provider_status_updated",
                from_status=context.operation.current_status,
                to_status=context.operation.current_status,
                actor_type="provider" if update_source_type != "internal_manual" else "user",
                actor_ref=submitted_by_ref or auth.email,
                note=status_note or provider_status_code,
            ),
        )
    db.commit()
    return row.id


def record_actual_delivery_cost(
    db: Session,
    *,
    auth: AuthContext,
    order_operation_id: UUID,
    provider_assignment_id: UUID,
    actual_delivery_cost_amount: Decimal,
    note: str | None,
) -> None:
    context = _require_operation_context(db, order_operation_id)
    assignment = next((row for row in context.assignments if row.id == provider_assignment_id), None)
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider assignment not found")
    assignment.actual_delivery_cost_amount = actual_delivery_cost_amount
    assignment.actual_delivery_cost_confirmed_at = datetime.now(UTC)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=order_operation_id,
            event_type="actual_delivery_cost_recorded",
            from_status=context.operation.current_status,
            to_status=context.operation.current_status,
            actor_type="user",
            actor_ref=auth.email,
            note=note or str(actual_delivery_cost_amount),
        ),
    )
    db.commit()


def classify_order_bucket(context: OrderOperationContext) -> ClassifiedOperation:
    operation = context.operation
    open_resolutions = [row for row in context.resolutions if row.current_status not in {"closed", "rejected"}]
    if operation.current_status == "finance_review":
        return ClassifiedOperation("finance_review", "Only finance can complete the next step on this order.")
    if open_resolutions or operation.current_status == "needs_resolution":
        return ClassifiedOperation("needs_resolution", None)
    if operation.current_status in TERMINAL_ORDER_STATUSES:
        return ClassifiedOperation("closed", None)
    if operation.current_status == "picked":
        return ClassifiedOperation("picked", None)
    if operation.current_status == "ready":
        return ClassifiedOperation("ready", None)
    if operation.current_status == "ready_to_pack":
        return ClassifiedOperation("ready_to_pack", None)
    blocked_reason = None
    if not operation.is_actionable or operation.payment_state != "cleared":
        blocked_reason = "This order cannot move forward because payment is still on hold."
    return ClassifiedOperation("needs_printing", blocked_reason)


def classify_delivery_bucket(context: OrderOperationContext) -> ClassifiedOperation | None:
    operation = context.operation
    if operation.current_status == "ready":
        return ClassifiedOperation("ready", None)
    if operation.current_status == "in_progress":
        return ClassifiedOperation("in_progress", None)
    if operation.current_status in DELIVERY_ATTENTION_STATUSES:
        return ClassifiedOperation("needs_attention", None)
    if operation.current_status in {"delivered", "closed"}:
        return ClassifiedOperation("completed", None)
    return None


def _build_queue_item(context: OrderOperationContext, classified: ClassifiedOperation) -> OrderQueueItem:
    latest_assignment = context.assignments[0] if context.assignments else None
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    proof_status = "Proof Missing" if context.operation.current_status in {"ready", "in_progress"} and not context.handovers else "Complete"
    return OrderQueueItem(
        id=context.operation.id,
        external_order_ref=context.operation.external_order_ref,
        customer_name=context.operation.customer_name_snapshot,
        channel_code=context.operation.channel_code,
        route_code=context.operation.route_code,
        service_level_code=context.operation.service_level_code,
        current_status=context.operation.current_status,
        payment_state=context.operation.payment_state,
        verification_status=latest_payment_snapshot.verification_status if latest_payment_snapshot else None,
        settlement_status=_derive_settlement_status(latest_payment_snapshot),
        item_count=sum(line.quantity_ordered for line in context.lines),
        order_total_amount=context.operation.order_total_amount,
        checkout_delivery_charge_amount=context.operation.checkout_delivery_charge_amount,
        latest_operational_event_at=context.operation.latest_operational_event_at,
        latest_provider_code=latest_assignment.provider_code if latest_assignment else None,
        latest_provider_reference=latest_assignment.provider_reference if latest_assignment else None,
        proof_status=proof_status,
        is_actionable=context.operation.is_actionable,
        bucket=classified.bucket,
        blocked_reason=classified.blocked_reason,
    )


def _visible_order_buckets(auth: AuthContext) -> list[str]:
    buckets = ["needs_printing", "ready_to_pack", "picked", "ready", "needs_resolution", "closed"]
    if _can_view_finance_lane(auth):
        buckets.append("finance_review")
    return buckets


def _can_view_finance_lane(auth: AuthContext) -> bool:
    return any(
        permission in auth.permissions
        for permission in {
            "payment_verification.review",
            "payment_status.read",
            "settlement_status.read",
            "payment_reference.read",
            "refund.initiate",
            "refund.approve",
        }
    )


def _require_finance_lane_access(auth: AuthContext) -> None:
    if not _can_view_finance_lane(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


def _include_in_finance_bucket(context: OrderOperationContext, classified: ClassifiedOperation, bucket: str) -> bool:
    if bucket == "finance_all":
        return True
    if bucket == "finance_review":
        return classified.bucket == "finance_review"
    return _matches_finance_bucket(context, classified, bucket)


def _matches_finance_bucket(context: OrderOperationContext, classified: ClassifiedOperation, bucket: str) -> bool:
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    verification_status = latest_payment_snapshot.verification_status if latest_payment_snapshot else None
    settlement_status = _derive_settlement_status(latest_payment_snapshot)

    if bucket == "payment_mismatch":
        return verification_status == "mismatch"
    if bucket == "missing_reference":
        return verification_status == "missing_reference"
    if bucket == "pending_settlement":
        return settlement_status == "pending_settlement"
    if bucket == "settlement_exception":
        return settlement_status == "settlement_exception"
    if bucket == "refund_ready":
        return _is_refund_ready(context, verification_status=verification_status)
    return False


def _derive_settlement_status(payment_snapshot: PaymentTransactionSnapshot | None) -> str | None:
    if payment_snapshot is None:
        return None
    raw = payment_snapshot.raw_reference_snapshot_json or {}
    raw_status = raw.get("settlement_status")
    if isinstance(raw_status, str) and raw_status.strip():
        return raw_status.strip()
    if payment_snapshot.payment_status in {"pending_settlement", "settled", "settlement_exception", "manually_reconciled"}:
        return payment_snapshot.payment_status
    return None


def _is_refund_ready(context: OrderOperationContext, *, verification_status: str | None) -> bool:
    latest_payment_snapshot = context.payment_snapshots[0] if context.payment_snapshots else None
    if latest_payment_snapshot is None or verification_status != "verified" or not latest_payment_snapshot.provider_transaction_ref:
        return False
    return any(
        case.approved_at is not None
        and case.current_status not in {"closed", "rejected"}
        and case.financial_effect_mode in {"refund_required", "full_refund", "partial_refund"}
        for case in context.resolutions
    )


def _require_operations(db: Session, order_operation_ids: list[UUID]) -> list[OrderOperationContext]:
    contexts = [_require_operation_context(db, order_operation_id) for order_operation_id in order_operation_ids]
    if not contexts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no order operations were provided")
    return contexts


def _require_operation_context(db: Session, order_operation_id: UUID) -> OrderOperationContext:
    context = get_order_operation_context(db, order_operation_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    return context


def _require_resolution_case(db: Session, resolution_case_id: UUID) -> ResolutionCase:
    case = get_resolution_case(db, resolution_case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="resolution case not found")
    return case


def _resolve_required_fulfillment_method_code(route: FulfillmentRoute | None) -> str | None:
    if route is None:
        return "provider_delivery"
    if route.provider_fulfillment_method_code:
        return route.provider_fulfillment_method_code
    if route.handover_mode == "provider_pickup":
        return "provider_pickup"
    return "provider_delivery"


def _require_resolution_approval_permission(auth: AuthContext, case: ResolutionCase) -> None:
    if case.resolution_type == "exchange" and "exchange.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if case.resolution_type == "cancellation" and case.financial_effect_mode in {"full_refund", "partial_refund", "refund_required"}:
        if "refund.approve" not in auth.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return
    if case.resolution_type == "cancellation" and "cancellation.approve" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")


def _require_actionable(operation: OrderOperation) -> None:
    if not operation.is_actionable or operation.payment_state != "cleared":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="payment is still on hold")


def _transition_operation(
    db: Session,
    operation: OrderOperation,
    to_status: str,
    event_type: str,
    actor_ref: str,
    note: str | None,
) -> None:
    previous_status = operation.current_status
    operation.current_status = to_status
    operation.latest_operational_event_at = datetime.now(UTC)
    create_fulfillment_event(
        db,
        FulfillmentEvent(
            order_operation_id=operation.id,
            event_type=event_type,
            from_status=previous_status,
            to_status=to_status,
            actor_type="user",
            actor_ref=actor_ref,
            note=note,
        ),
    )
