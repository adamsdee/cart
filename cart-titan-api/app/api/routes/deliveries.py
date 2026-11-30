from __future__ import annotations

from app.services.fulfillment_attempts import require_current_attempt

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission, require_any_permission
from app.schemas.operations import (
    DeliveryAssignmentOptionsResponse,
    DeliveryCostRequest,
    FezLockerSubmissionResponse,
    FezBookingReconcileRequest,
    HandoverRequest,
    OrderQueueResponse,
    PickupCompletionRequest,
    PickupDeliveryRequest,
    ProviderAssignmentRequest,
    ProviderStatusUpdateRequest,
    StatusNoteRequest,
    WorkflowMutationResponse,
    WaybillRequest,
    ReturnReceiptRequest,
)
from app.services.logistics_records import record_waybill, receive_return
from app.services.fez_locker import submit_fez_locker_order, reconcile_fez_booking
from app.services.operations import (
    add_provider_status_update,
    assign_provider,
    can_access_logistics_workspace,
    list_delivery_assignment_options,
    list_deliveries_queue,
    queue_provider_filters,
    mark_collected,
    record_actual_delivery_cost,
    record_handover,
    record_locker_deposit,
    record_pickup_arrival,
    ship_to_surulere,
    convert_pickup_to_delivery,
    send_pickup_ready_notification,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


@router.post("/{order_operation_id}/retry-woo-sync", response_model=WorkflowMutationResponse)
def retry_woo_sync(order_operation_id: UUID, db: Session = Depends(get_db),
                   auth: AuthContext = Depends(require_any_permission("provider_status.update", "pickup.collection.record"))):
    from app.services.woo_fulfillment_sync import retry_sync
    retry_sync(db, order_operation_id)
    return WorkflowMutationResponse(status="pending", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/retry-shopify-sync", response_model=WorkflowMutationResponse)
def retry_shopify_sync(order_operation_id: UUID, db: Session = Depends(get_db),
                       auth: AuthContext = Depends(require_any_permission("provider_status.update", "pickup.collection.record"))):
    from app.services.shopify_fulfillment_sync import retry_sync
    retry_sync(db, order_operation_id)
    return WorkflowMutationResponse(status="pending", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/waybill", response_model=WorkflowMutationResponse)
def save_waybill(
    order_operation_id: UUID,
    payload: WaybillRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_any_permission("provider.assign", "provider_status.update")),
) -> WorkflowMutationResponse:
    record_waybill(db, auth=auth, order_id=order_operation_id, **payload.model_dump())
    return WorkflowMutationResponse(status="waybill_saved", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/receive-return", response_model=WorkflowMutationResponse)
def receive_returned_parcel(
    order_operation_id: UUID,
    payload: ReturnReceiptRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider_status.update")),
) -> WorkflowMutationResponse:
    receive_return(db, auth=auth, order_id=order_operation_id, **payload.model_dump())
    return WorkflowMutationResponse(status="returned_complete", order_operation_id=order_operation_id)


@router.get("", response_model=OrderQueueResponse)
def list_deliveries(
    bucket: str = Query(default="ready"),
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
    buckets, items, total, fulfillment_filters, service_level_filters, route_filters = list_deliveries_queue(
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


@router.get("/{order_operation_id}/assignment-options", response_model=DeliveryAssignmentOptionsResponse)
def delivery_assignment_options(
    order_operation_id: UUID,
    matching_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("queue.read")),
) -> DeliveryAssignmentOptionsResponse:
    if not can_access_logistics_workspace(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    return list_delivery_assignment_options(db, order_operation_id=order_operation_id, matching_only=matching_only)


@router.post("/{order_operation_id}/assign-provider", response_model=WorkflowMutationResponse)
def delivery_assign_provider(
    order_operation_id: UUID,
    payload: ProviderAssignmentRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider.assign")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    assignment_id = assign_provider(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        provider_code=payload.provider_code,
        provider_mode=payload.provider_mode,
        estimated_delivery_cost_amount=payload.estimated_delivery_cost_amount,
        note=payload.note,
    )
    return WorkflowMutationResponse(status=f"provider_assignment:{assignment_id}", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/handover", response_model=WorkflowMutationResponse)
def delivery_record_handover(
    order_operation_id: UUID,
    payload: HandoverRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("handover.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    handover_id = record_handover(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        handover_mode=payload.handover_mode,
        handover_party_type=payload.handover_party_type,
        handover_party_ref=payload.handover_party_ref,
        note=payload.note,
    )
    return WorkflowMutationResponse(status=f"handover:{handover_id}", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/status-updates", response_model=WorkflowMutationResponse)
def delivery_status_update(
    order_operation_id: UUID,
    payload: ProviderStatusUpdateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider_status.update")),
) -> WorkflowMutationResponse:
    update_id = add_provider_status_update(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        provider_code=payload.provider_code,
        provider_assignment_id=payload.provider_assignment_id,
        update_source_type=payload.update_source_type,
        provider_status_code=payload.provider_status_code,
        mapped_internal_status=payload.mapped_internal_status,
        submitted_by_ref=payload.submitted_by_ref,
        submitted_by_display=payload.submitted_by_display,
        status_note=payload.status_note,
        actual_delivery_cost_amount=payload.actual_delivery_cost_amount,
    )
    return WorkflowMutationResponse(status=f"provider_status_update:{update_id}", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/delivery-cost", response_model=WorkflowMutationResponse)
def delivery_cost(
    order_operation_id: UUID,
    payload: DeliveryCostRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("delivery_cost.record")),
) -> WorkflowMutationResponse:
    record_actual_delivery_cost(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        provider_assignment_id=payload.provider_assignment_id,
        actual_delivery_cost_amount=payload.actual_delivery_cost_amount,
        note=payload.note,
    )
    return WorkflowMutationResponse(status="delivery_cost_recorded", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/pickup-notification", response_model=WorkflowMutationResponse)
def pickup_notification(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("pickup.notification.send")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    send_pickup_ready_notification(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_ready_email_requested", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/pickup-to-delivery", response_model=WorkflowMutationResponse)
def pickup_to_delivery(order_operation_id: UUID, payload: PickupDeliveryRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission("provider.assign"))) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    convert_pickup_to_delivery(db, auth=auth, order_operation_id=order_operation_id, address=payload.address, fee=payload.fee, customer_confirmed=payload.customer_confirmed)
    return WorkflowMutationResponse(status="pickup_changed_to_delivery", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/ship-to-surulere", response_model=WorkflowMutationResponse)
def pickup_ship_to_surulere(order_operation_id: UUID, payload: StatusNoteRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission("handover.record"))) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    ship_to_surulere(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_shipped_to_surulere", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/pickup-arrival", response_model=WorkflowMutationResponse)
def pickup_arrival(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("handover.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    record_pickup_arrival(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_arrived_at_location", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/locker-deposit", response_model=WorkflowMutationResponse)
def locker_deposit(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("handover.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    record_locker_deposit(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="locker_deposited", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/fez-locker/submit", response_model=FezLockerSubmissionResponse)
def fez_locker_submit(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider.assign")),
) -> FezLockerSubmissionResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    if not can_access_logistics_workspace(auth):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    result = submit_fez_locker_order(db, order_operation_id=order_operation_id, actor_ref=auth.email)
    return FezLockerSubmissionResponse(**result.__dict__)


@router.post("/{order_operation_id}/fez-locker/reconcile", response_model=FezLockerSubmissionResponse)
def fez_locker_reconcile(
    order_operation_id: UUID,
    payload: FezBookingReconcileRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider.assign")),
) -> FezLockerSubmissionResponse:
    if not can_access_logistics_workspace(auth):
        raise HTTPException(status_code=403, detail="forbidden")
    result = reconcile_fez_booking(db, order_operation_id=order_operation_id, provider_reference=payload.provider_reference,
                                   note=payload.note, actor_ref=auth.email)
    return FezLockerSubmissionResponse(**result.__dict__)


@router.post("/{order_operation_id}/collect", response_model=WorkflowMutationResponse)
def pickup_collect(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("pickup.collection.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_collected(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_completed", order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/pickup-complete", response_model=WorkflowMutationResponse)
def pickup_complete(
    order_operation_id: UUID,
    payload: PickupCompletionRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("pickup.collection.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_collected(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_completed", order_operation_id=order_operation_id)
