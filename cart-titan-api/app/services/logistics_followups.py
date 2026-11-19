import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import and_, or_, func, select
from sqlalchemy.orm import Session, selectinload
from app.models import AuthRole, AuthUser, FulfillmentEvent, OrderOperation
from app.models.logistics_followups import LogisticsFollowUp
from app.services.operations import _require_operation_context, _as_utc

PERMISSIONS = frozenset({'provider.assign', 'provider_status.update', 'handover.record', 'resolution.case.create', 'exception.manage'})
OWNER_ROLES = frozenset({'logistics_coordinator','logistics_tracker','logistics_lead','customer_service','head_ops'})
EVENT = 'logistics_follow_up_saved'


def can_manage(auth):
    return bool(OWNER_ROLES.intersection(auth.role_codes)) and bool(PERMISSIONS.intersection(auth.permissions)) and 'provider_user' not in auth.role_codes


def owners(db):
    rows = db.scalars(select(AuthUser).join(AuthUser.roles).where(AuthUser.is_active.is_(True),
        AuthUser.provider_code.is_(None), AuthRole.code.in_(OWNER_ROLES)).options(selectinload(AuthUser.roles)).distinct().order_by(AuthUser.name, AuthUser.id)).all()
    return [dict(id=row.id, name=row.name, email=row.email) for row in rows]


def _snapshot(db, row):
    if row is None:
        return None
    owner = db.get(AuthUser, row.owner_user_id) if row.owner_user_id else None
    return dict(order_id=str(row.order_operation_id), owner_user_id=row.owner_user_id,
        owner_name=owner.name if owner else None, owner_active=owner.is_active if owner else None,
        next_action=row.next_action, follow_up_at=_as_utc(row.follow_up_at) if row.follow_up_at else None, state=row.state,
        overdue=row.state == 'open' and row.follow_up_at is not None and _as_utc(row.follow_up_at) < datetime.now(UTC),
        resolved_at=_as_utc(row.resolved_at) if row.resolved_at else None, revision=row.revision, updated_by=row.updated_by, updated_at=_as_utc(row.updated_at))


def detail(db, auth, order_id):
    _require_operation_context(db, order_id)
    row = db.get(LogisticsFollowUp, order_id)
    history = db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.order_operation_id == order_id,
        FulfillmentEvent.event_type == EVENT).order_by(FulfillmentEvent.occurred_at.desc(), FulfillmentEvent.id)).all()
    return dict(item=_snapshot(db, row), can_manage=can_manage(auth),
                history=[dict(actor=event.actor_ref, at=event.occurred_at, change=json.loads(event.note or '{}')) for event in history])


def save(db, auth, order_id, payload, *, commit=True):
    if not can_manage(auth):
        raise HTTPException(403, 'forbidden')
    _require_operation_context(db, order_id, lock=True)
    body = payload.model_dump(mode='json', exclude={'request_id'})
    body['next_action'] = body['next_action'].strip()
    if not body['next_action']:
        raise HTTPException(422, 'Enter the next follow-up action')
    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    prior = db.get(FulfillmentEvent, payload.request_id)
    if prior:
        value = json.loads(prior.note or '{}') if prior.event_type == EVENT else {}
        if prior.order_operation_id != order_id or prior.actor_ref != auth.email or value.get('fingerprint') != fingerprint:
            raise HTTPException(409, 'This save reference belongs to a different action')
        return dict(status='no_change', **detail(db, auth, order_id))
    row = db.get(LogisticsFollowUp, order_id)
    if payload.expected_revision != (row.revision if row else 0):
        raise HTTPException(409, 'The follow-up changed. Refresh and review it before saving.')
    if payload.state == 'resolved' and row is None:
        raise HTTPException(409, 'There is no follow-up to resolve')
    if payload.owner_user_id is not None and payload.owner_user_id not in {item['id'] for item in owners(db)}:
        # An inactive existing assignee may be retained while resolving, not newly assigned.
        if not (row and payload.state == 'resolved' and payload.owner_user_id == row.owner_user_id):
            raise HTTPException(422, 'Choose an active Logistics or Customer Service staff member')
    before = _snapshot(db, row)
    now = datetime.now(UTC)
    if row is None:
        row = LogisticsFollowUp(order_operation_id=order_id, revision=0)
        db.add(row)
    row.owner_user_id = payload.owner_user_id
    row.next_action = body['next_action']
    row.follow_up_at = payload.follow_up_at
    row.state = payload.state
    row.resolved_at = (row.resolved_at or now) if payload.state == 'resolved' else None
    row.revision += 1
    row.updated_by = auth.email
    row.updated_at = now
    db.flush()
    after = _snapshot(db, row)
    db.add(FulfillmentEvent(id=payload.request_id, order_operation_id=order_id, event_type=EVENT,
        actor_type='user', actor_ref=auth.email, note=json.dumps(dict(fingerprint=fingerprint, before=before, after=after, note=payload.note), default=str)))
    if commit:
        db.commit()
    return dict(status='saved', **detail(db, auth, order_id))


def worklist(db: Session, auth, filter: str, limit: int, offset: int):
    if filter not in {'all','mine','unassigned','overdue','resolved'}:
        raise HTTPException(422, 'Choose a supported follow-up view')
    # Missing ownership is a view of current exceptions, not an invented saved task.
    exception_without_open_followup = and_(OrderOperation.current_status.in_({'needs_resolution','delivery_exception','returned'}),
        or_(LogisticsFollowUp.order_operation_id.is_(None), LogisticsFollowUp.state == 'resolved'))
    conditions = [or_(LogisticsFollowUp.state == 'open', exception_without_open_followup)]
    if filter == 'resolved': conditions = [LogisticsFollowUp.state == 'resolved']
    if filter == 'mine': conditions.extend([LogisticsFollowUp.state == 'open', LogisticsFollowUp.owner_user_id == auth.user_id])
    if filter == 'unassigned': conditions.append(or_(and_(LogisticsFollowUp.state == 'open', LogisticsFollowUp.owner_user_id.is_(None)), exception_without_open_followup))
    if filter == 'overdue': conditions.extend([LogisticsFollowUp.state == 'open', LogisticsFollowUp.follow_up_at.is_not(None), LogisticsFollowUp.follow_up_at < datetime.now(UTC)])
    base = select(OrderOperation, LogisticsFollowUp).outerjoin(LogisticsFollowUp, OrderOperation.id == LogisticsFollowUp.order_operation_id).where(*conditions)
    count = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(base.order_by(LogisticsFollowUp.follow_up_at.asc().nullsfirst(),
        func.coalesce(LogisticsFollowUp.updated_at,OrderOperation.latest_operational_event_at), OrderOperation.id).limit(limit).offset(offset)).all()
    items=[]
    for order,row in rows:
        saved = row is not None and (row.state == 'open' or filter == 'resolved')
        value = _snapshot(db,row) if saved else dict(order_id=str(order.id), owner_user_id=None, owner_name=None,
            owner_active=None, next_action=None, follow_up_at=None, state=None, overdue=False, revision=row.revision if row else 0,
            updated_by=None, updated_at=None)
        items.append(dict(**value, follow_up_recorded=saved, external_order_ref=order.external_order_ref, current_status=order.current_status))
    return dict(total=count, limit=limit, offset=offset, items=items)
