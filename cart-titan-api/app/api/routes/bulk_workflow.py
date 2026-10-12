from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission
from app.schemas.bulk_workflow import Action, ActionRequest, EligibilityRequest
from app.services import bulk_workflow
from app.services.token_auth import AuthContext

router = APIRouter(prefix='/workflow', tags=['workflow'])


@router.post('/eligibility')
def eligibility(payload: EligibilityRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('queue.read'))):
    return bulk_workflow.eligibility(db, auth, payload.order_operation_ids)


@router.post('/{order_id}/actions/{action}')
def execute(order_id: UUID, action: Action, payload: ActionRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('queue.read'))):
    try:
        return bulk_workflow.execute(db, auth, order_id, action, payload)
    except Exception:
        db.rollback()
        raise


@router.get('/{order_id}/requests/{request_id}')
def receipt(order_id: UUID, request_id: UUID, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('queue.read'))):
    return bulk_workflow.receipt(db, auth, order_id, request_id)
