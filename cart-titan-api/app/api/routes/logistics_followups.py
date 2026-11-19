from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.api.dependencies import get_db, require_permission
from app.services.token_auth import AuthContext
from app.services import logistics_followups as service

class FollowUpRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    expected_revision: int = Field(ge=0)
    owner_user_id: int | None = Field(default=None, gt=0)
    next_action: str = Field(min_length=1, max_length=1000)
    follow_up_at: AwareDatetime | None = None
    state: Literal['open','resolved'] = 'open'
    note: str | None = Field(default=None, max_length=1000)

router = APIRouter(tags=['logistics-follow-ups'])

@router.get('/logistics-follow-ups/owners')
def owners(db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return dict(items=service.owners(db))

@router.get('/logistics-follow-ups')
def worklist(filter: str = 'all', limit: int = Query(100, ge=1, le=250), offset: int = Query(0, ge=0),
             db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return service.worklist(db, auth, filter, limit, offset)

@router.get('/orders/{order_id}/follow-up')
def detail(order_id: UUID, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return service.detail(db, auth, order_id)

@router.post('/orders/{order_id}/follow-up')
def save(order_id: UUID, payload: FollowUpRequest, db: Session = Depends(get_db), auth: AuthContext = Depends(require_permission('order.read'))):
    return service.save(db, auth, order_id, payload)
