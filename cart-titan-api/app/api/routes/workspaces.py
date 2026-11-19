from __future__ import annotations

from app.services.fulfillment_attempts import require_current_attempt

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_permission, require_provider_user
from app.schemas.operations import (
    PickupWorkspaceLookupResponse,
    ProviderWorkspaceOrdersResponse,
    ProviderWorkspaceStatusUpdateRequest,
    StatusNoteRequest,
    WorkflowMutationResponse,
)
from app.services.operations import (
    list_provider_workspace_orders,
    lookup_pickup_workspace_order,
    mark_collected,
    submit_provider_workspace_update,
)
from app.services.token_auth import AuthContext

router = APIRouter(tags=["workspaces"])


@router.get("/provider-workspace/orders", response_model=ProviderWorkspaceOrdersResponse)
def provider_workspace_orders(
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_provider_user),
) -> ProviderWorkspaceOrdersResponse:
    return list_provider_workspace_orders(db, auth=auth)


@router.post("/provider-workspace/orders/{order_operation_id}/status-update", response_model=WorkflowMutationResponse)
def provider_workspace_status_update(
    order_operation_id: UUID,
    payload: ProviderWorkspaceStatusUpdateRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_provider_user),
) -> WorkflowMutationResponse:
    update_id = submit_provider_workspace_update(
        db,
        auth=auth,
        order_operation_id=order_operation_id,
        provider_status_code=payload.provider_status_code,
        expected_assignment_id=payload.expected_assignment_id,
        delivery_fee_amount=payload.delivery_fee_amount,
        note=payload.note,
    )
    return WorkflowMutationResponse(status=f"provider_status_update:{update_id}", order_operation_id=order_operation_id)


@router.get("/pickup-workspace/orders/lookup", response_model=PickupWorkspaceLookupResponse)
def pickup_workspace_lookup(
    order_reference: str = Query(...),
    db: Session = Depends(get_db),
    _: AuthContext = Depends(require_permission("pickup.collection.record")),
) -> PickupWorkspaceLookupResponse:
    return lookup_pickup_workspace_order(db, order_reference=order_reference)


@router.post("/pickup-workspace/orders/{order_operation_id}/collect", response_model=WorkflowMutationResponse)
def pickup_workspace_collect(
    order_operation_id: UUID,
    payload: StatusNoteRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_permission("pickup.collection.record")),
) -> WorkflowMutationResponse:
    require_current_attempt(db, order_operation_id, payload.expected_attempt)
    mark_collected(db, auth=auth, order_operation_id=order_operation_id, note=payload.note)
    return WorkflowMutationResponse(status="pickup_collected", order_operation_id=order_operation_id)
