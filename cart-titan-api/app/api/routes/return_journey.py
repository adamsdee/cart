from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission
from app.schemas.return_journey import ReturnJourneyRequest
from app.services import return_journey as service
from app.services.token_auth import AuthContext

router = APIRouter(prefix='/orders', tags=['return-journey'])


@router.get('/{order_id}/return-journey')
def detail(order_id: UUID, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return service.detail(db, auth, order_id)


@router.post('/{order_id}/return-journey')
def save(order_id: UUID, payload: ReturnJourneyRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return service.save(db, auth, order_id, payload)
