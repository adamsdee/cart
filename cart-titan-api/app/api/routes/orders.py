from __future__ import annotations

from app.services.fulfillment_attempts import require_current_attempt

import logging
from datetime import date
from time import perf_counter
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_auth_context, get_db, require_permission
from app.config import get_settings
from app.repositories.operations import get_order_operation
from app.schemas.operations import (
    OrderDetailResponse,
    OrderCustomerCommsResponse,
    CustomerCommRetryResponse,
    DeliveryMappingOptionsResponse,
    DeliveryMappingUpdateRequest,
    OrderQueueResponse,
    OrderSourceReconciliationRetryResponse,
    OrderSourceTruthResponse,
    PackingSlipPdfRequest,
    PaymentSnapshotCreateRequest,
    PrintBatchRequest,
    QualityCheckRequest,
    ResolutionCaseCreateRequest,
    StatusOverrideRequest,
    StatusNoteRequest,
    TimelineEntry,
    WorkflowMutationResponse,
    ZeroValueExceptionApprovalRequest,
    ZeroValueExceptionApprovalResponse,
)
from app.services.order_customer_comms import (
    can_retry_customer_comms,
    fetch_order_customer_comms,
    replay_order_customer_comms,
    retry_order_customer_comm_notification,
)
from app.services.operations import (
    add_finance_note,
    approve_zero_value_exception,
    create_print_batch_for_orders,
    get_order_detail,
    get_order_source_truth,
    get_timeline,
    list_delivery_mapping_options,
    list_orders_queue,
    queue_provider_filters,
    mark_ready,
    mark_picked,
    open_resolution_case,
    override_order_status,
    record_payment_snapshot,
    retry_order_source_reconciliation,
    return_for_rework,
    send_to_finance_review,
    update_order_delivery_mapping,
)
from app.services.packing_slips import generate_packing_slips_pdf
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/orders", tags=["orders"])
logger = logging.getLogger(__name__)


@router.get("", response_model=OrderQueueResponse)
def list_orders(
    bucket: str = Query(default="needs_printing"),
    search: str | None = Query(default=None),
    fulfillment: str | None = Query(default=None),
    service_level: str | None = Query(default=None),
    route_filter: str | None = Query(default=None),
    provider_filter: str | None = Query(default=None, max_length=1000),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    owner_filter: str = Query(default="all_work"),
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("queue.read")),
) -> OrderQueueResponse:
    buckets, items, total, fulfillment_filters, service_level_filters, route_filters = list_orders_queue(
        db,
        auth=auth,
        bucket=bucket,
        search=search,
        fulfillment=fulfillment,
        service_level=service_level,
        route_filter=route_filter,
        provider_filter=provider_filter,
        date_from=date_from,
        date_to=date_to,
        owner_filter=owner_filter,
        limit=limit,
        offset=offset,
    )
    return OrderQueueResponse(
        buckets=buckets,
        active_bucket=bucket,
        fulfillment_filters=fulfillment_filters,
        service_level_filters=service_level_filters,
        route_filters=route_filters,
        provider_filters=queue_provider_filters(db),
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/packing-slips/pdf")
def create_packing_slips_pdf(
    payload: PackingSlipPdfRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> Response:
    settings = get_settings()
    order_count = len(payload.order_operation_ids)
    if order_count > settings.packing_slip_max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"packing slip batch exceeds limit of {settings.packing_slip_max_batch_size} orders",
        )
    if payload.record_print_batch:
        if "print_batch.create" not in auth.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    elif "order.read" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")

    started_at = perf_counter()
    try:
        pdf_bytes = generate_packing_slips_pdf(
            db,
            payload.order_operation_ids,
            packing_slip_format=payload.packing_slip_format,
        )
        if payload.record_print_batch:
            create_print_batch_for_orders(db, auth=auth, order_operation_ids=payload.order_operation_ids, note=payload.note)
    except Exception:
        elapsed_ms = round((perf_counter() - started_at) * 1000, 2)
        logger.exception(
            "packing_slip_pdf_failed",
            extra={
                "order_count": order_count,
                "record_print_batch": payload.record_print_batch,
                "requested_by": auth.email,
                "generation_ms": elapsed_ms,
            },
        )
        raise

    elapsed_ms = round((perf_counter() - started_at) * 1000, 2)
    logger.info(
        "packing_slip_pdf_generated",
        extra={
            "order_count": order_count,
            "record_print_batch": payload.record_print_batch,
            "requested_by": auth.email,
            "generation_ms": elapsed_ms,
            "pdf_bytes": len(pdf_bytes),
            "packing_slip_format": payload.packing_slip_format,
        },
    )

    filename = "cart-titan-packing-slip.pdf" if len(payload.order_operation_ids) == 1 else "cart-titan-packing-slips.pdf"
    headers = {
        "Content-Disposition": f'inline; filename="{filename}"',
        "X-Cart-Titan-Packing-Slip-Count": str(order_count),
        "X-Cart-Titan-Packing-Slip-Generation-Ms": str(elapsed_ms),
        "X-Cart-Titan-Packing-Slip-Format": payload.packing_slip_format,
    }
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


@router.get("/{order_operation_id}", response_model=OrderDetailResponse)
def order_detail(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("order.read")),
) -> OrderDetailResponse:
    return get_order_detail(db, order_operation_id)


@router.get("/{order_operation_id}/blockers")
def order_blockers(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.read")),
) -> dict:
    from app.services.order_blockers import get_order_blockers
    return get_order_blockers(db, auth, order_operation_id)


@router.get("/{order_operation_id}/timeline", response_model=list[TimelineEntry])
def order_timeline(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("order.read")),
) -> list[TimelineEntry]:
    return get_timeline(db, order_operation_id)


@router.get("/{order_operation_id}/source-truth", response_model=OrderSourceTruthResponse)
def order_source_truth(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("order.read")),
) -> OrderSourceTruthResponse:
    return get_order_source_truth(db, order_operation_id)


@router.get("/{order_operation_id}/customer-comms", response_model=OrderCustomerCommsResponse)
def order_customer_comms(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.read")),
) -> OrderCustomerCommsResponse:
    operation = get_order_operation(db, order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    return fetch_order_customer_comms(operation=operation, auth=auth)


@router.get("/{order_operation_id}/delivery-mapping-options", response_model=DeliveryMappingOptionsResponse)
def order_delivery_mapping_options(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("order.read")),
) -> DeliveryMappingOptionsResponse:
    return list_delivery_mapping_options(db, order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/delivery-mapping", response_model=WorkflowMutationResponse)
def order_update_delivery_mapping(
    order_operation_id: UUID,
    payload: DeliveryMappingUpdateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.reconciliation.retry")),
) -> WorkflowMutationResponse:
    update_order_delivery_mapping(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        delivery_area_code=payload.delivery_area_code,
        coverage_code=payload.coverage_code,
        note=payload.note,
    )
    return WorkflowMutationResponse(status="delivery_mapping_updated", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/customer-comms/{notification_id}/retry", response_model=CustomerCommRetryResponse)
def order_retry_customer_comm(
    order_operation_id: UUID,
    notification_id: UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> CustomerCommRetryResponse:
    operation = get_order_operation(db, order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    if not can_retry_customer_comms(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    return retry_order_customer_comm_notification(notification_id)


@router.post("/{order_operation_id}/customer-comms/replay")
def order_replay_customer_comms(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> dict[str, object]:
    operation = get_order_operation(db, order_operation_id)
    if operation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order operation not found")
    return replay_order_customer_comms(operation=operation, auth=auth)


@router.post("/print-batches", response_model=WorkflowMutationResponse)
def create_print_batch(
    payload: PrintBatchRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("print_batch.create")),
) -> WorkflowMutationResponse:
    batch_id = create_print_batch_for_orders(db, auth=auth, order_operation_ids=payload.order_operation_ids, note=payload.note)
    return WorkflowMutationResponse(status=f"print_batch:{batch_id}", order_operation_id=payload.order_operation_ids[0])


@router.post("/{order_operation_id}/mark-picked", response_model=WorkflowMutationResponse)
def order_mark_picked(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.pack.mark")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_picked(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="picked", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/send-to-qc", response_model=WorkflowMutationResponse)
def order_send_to_qc_legacy_alias(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.pack.mark")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_picked(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="picked", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/mark-ready", response_model=WorkflowMutationResponse)
def order_mark_ready(
    order_operation_id: UUID,
    payload: QualityCheckRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("qc.perform")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_ready(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        qc_reason_code=payload.qc_reason_code,
        qc_note=payload.qc_note,
    )
    return WorkflowMutationResponse(status="ready", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/return-for-rework", response_model=WorkflowMutationResponse)
def order_return_for_rework(
    order_operation_id: UUID,
    payload: QualityCheckRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("qc.perform")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    return_for_rework(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        qc_reason_code=payload.qc_reason_code,
        qc_note=payload.qc_note,
    )
    return WorkflowMutationResponse(status="returned_for_rework", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/override-status", response_model=WorkflowMutationResponse)
def order_override_status(
    order_operation_id: UUID,
    payload: StatusOverrideRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.status.override")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    override_order_status(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        target_status=payload.target_status,
        note=payload.note,
    )
    return WorkflowMutationResponse(status=f"override:{payload.target_status}", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/source-reconciliation/retry", response_model=OrderSourceReconciliationRetryResponse)
def order_retry_source_reconciliation(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("order.reconciliation.retry")),
) -> OrderSourceReconciliationRetryResponse:
    return retry_order_source_reconciliation(db, auth=auth, order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/zero-value-exception/approve", response_model=ZeroValueExceptionApprovalResponse)
def order_approve_zero_value_exception(
    order_operation_id: UUID,
    payload: ZeroValueExceptionApprovalRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("zero_value_exception.approve")),
) -> ZeroValueExceptionApprovalResponse:
    return approve_zero_value_exception(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        reason_code=payload.reason_code,
        note=payload.note,
    )


@router.post("/{order_operation_id}/send-to-finance-review", response_model=WorkflowMutationResponse)
def order_send_to_finance(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> WorkflowMutationResponse:
    if "payment_verification.review" not in auth.permissions and "exception.manage" not in auth.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    send_to_finance_review(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="finance_review", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/finance-notes", response_model=WorkflowMutationResponse)
def order_add_finance_note(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> WorkflowMutationResponse:
    add_finance_note(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="finance_note_added", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/resolution-cases", response_model=WorkflowMutationResponse)
def order_open_resolution(
    order_operation_id: UUID,
    payload: ResolutionCaseCreateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("resolution.case.create")),
) -> WorkflowMutationResponse:
    case_id = open_resolution_case(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        resolution_type=payload.resolution_type,
        request_source=payload.request_source,
        request_channel=payload.request_channel,
        request_reason_code=payload.request_reason_code,
        request_reason_note=payload.request_reason_note,
        financial_effect_mode=payload.financial_effect_mode,
    )
    return WorkflowMutationResponse(status=f"resolution_case:{case_id}", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/payment-snapshots", response_model=WorkflowMutationResponse)
def order_record_payment_snapshot(
    order_operation_id: UUID,
    payload: PaymentSnapshotCreateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("payment_verification.review")),
) -> WorkflowMutationResponse:
    snapshot_id = record_payment_snapshot(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        payment_provider_code=payload.payment_provider_code,
        payment_method_code=payload.payment_method_code,
        provider_transaction_ref=payload.provider_transaction_ref,
        provider_payment_id=payload.provider_payment_id,
        channel_transaction_ref=payload.channel_transaction_ref,
        merchant_reference=payload.merchant_reference,
        amount_authorized=payload.amount_authorized,
        amount_captured=payload.amount_captured,
        currency_code=payload.currency_code,
        payment_status=payload.payment_status,
        verification_status=payload.verification_status,
        verification_source=payload.verification_source,
        raw_reference_snapshot_json=payload.raw_reference_snapshot_json,
    )
    return WorkflowMutationResponse(status=f"payment_snapshot:{snapshot_id}", order_operation_id=order_operation_id)
