from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission
from app.schemas.operations import (
    DeliveryAssignmentOptionsResponse,
    DeliveryCostRequest,
    HandoverRequest,
    OrderQueueResponse,
    ProviderAssignmentRequest,
    ProviderStatusUpdateRequest,
    WorkflowMutationResponse,
)
from app.services.operations import (
    add_provider_status_update,
    assign_provider,
    list_delivery_assignment_options,
    list_deliveries_queue,
    record_actual_delivery_cost,
    record_handover,
)
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/deliveries", tags=["deliveries"])


@router.get("", response_model=OrderQueueResponse)
def list_deliveries(
    bucket: str = Query(default="ready"),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("queue.read")),
) -> OrderQueueResponse:
    buckets, items, total = list_deliveries_queue(db, bucket=bucket, search=search, limit=limit, offset=offset)
    return OrderQueueResponse(buckets=buckets, active_bucket=bucket, items=items, total=total, limit=limit, offset=offset)


@router.get("/{order_operation_id}/assignment-options", response_model=DeliveryAssignmentOptionsResponse)
def delivery_assignment_options(
    order_operation_id: UUID,
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("queue.read")),
) -> DeliveryAssignmentOptionsResponse:
    return list_delivery_assignment_options(db, order_operation_id=order_operation_id)


@router.post("/{order_operation_id}/assign-provider", response_model=WorkflowMutationResponse)
def delivery_assign_provider(
    order_operation_id: UUID,
    payload: ProviderAssignmentRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("provider.assign")),
) -> WorkflowMutationResponse:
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
