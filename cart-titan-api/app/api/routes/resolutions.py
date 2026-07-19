from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_auth_context, get_db
from app.schemas.operations import ResolutionApprovalRequest, ResolutionEffectRequest, WorkflowMutationResponse
from app.services.operations import approve_resolution_case, record_resolution_effect
from app.services.token_auth import AuthContext

router = APIRouter(prefix="/resolution-cases", tags=["resolution-cases"])


@router.post("/{resolution_case_id}/approve", response_model=WorkflowMutationResponse)
def resolution_approve(
    resolution_case_id: UUID,
    payload: ResolutionApprovalRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> WorkflowMutationResponse:
    order_operation_id = approve_resolution_case(
        db,
        auth=auth,
        resolution_case_id=resolution_case_id,
        note=payload.note,
        customer_visible_outcome=payload.customer_visible_outcome,
    )
    return WorkflowMutationResponse(status="resolution_approved", order_operation_id=order_operation_id)


@router.post("/{resolution_case_id}/effects", response_model=WorkflowMutationResponse)
def resolution_effect(
    resolution_case_id: UUID,
    payload: ResolutionEffectRequest,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth_context),
) -> WorkflowMutationResponse:
    order_operation_id, effect_id = record_resolution_effect(
        db,
        auth=auth,
        resolution_case_id=resolution_case_id,
        effect_type=payload.effect_type,
        effect_status=payload.effect_status,
        target_system=payload.target_system,
        target_reference=payload.target_reference,
        failure_reason=payload.failure_reason,
        note=payload.note,
    )
    return WorkflowMutationResponse(status=f"resolution_effect:{effect_id}", order_operation_id=order_operation_id)
