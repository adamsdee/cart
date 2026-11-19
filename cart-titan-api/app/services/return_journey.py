"""Physical return and explicit next attempt on the original commercial order.

Receipts, counted contents and decisions reuse the existing immutable event log.
No historical trips, inventory movements or payment approvals are inferred.
"""
import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid5
from fastapi import HTTPException
from sqlalchemy import select
from app.models import FulfillmentEvent, FulfillmentRoute, ProviderAssignment
from app.repositories.operations import list_fulfillment_events
from app.services import logistics_records, operations as ops
from app.services.fulfillment_attempts import current_events, utc

EVENT = 'return_journey_saved'
PERMISSIONS = {
    'failed': {'provider_status.update', 'handover.record'},
    'receive': {'provider_status.update', 'handover.record'},
    'contents': {'provider_status.update', 'handover.record'},
    'redeliver': {'provider.assign'}, 'pickup': {'provider.assign'},
    'follow_up': {'resolution.case.create', 'provider.assign', 'provider_status.update', 'handover.record'},
    'refund_request': {'resolution.case.create'}, 'close': {'exception.manage'},
}


def allowed(auth, action):
    from app.services.logistics_followups import can_manage
    return ('provider_user' not in auth.role_codes and bool(PERMISSIONS[action].intersection(auth.permissions))
            and (action not in {'follow_up', 'close'} or can_manage(auth)))


def value(event):
    try:
        data = json.loads(event.note or '{}')
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def facts(db, context):
    events = list_fulfillment_events(db, context.operation.id)
    current = current_events(context.operation, events)
    receipt = next((row for row in current if row.event_type == 'returned_parcel_received'), None)
    changes = [(event, value(event)) for event in current if event.event_type == EVENT
               and value(event).get('expected_attempt') == context.operation.attempt_number]
    details = next((data for _, data in changes if data.get('action') in {'receive', 'contents'}), {})
    decision = next((data for _, data in changes if data.get('action') in {'redeliver', 'pickup', 'refund_request', 'close'}), None)
    return events, receipt, details, decision


def preparation_block_reason(context, counted):
    try:
        ops._require_actionable(context.operation)
    except HTTPException as exc:
        return str(exc.detail)
    items = counted.get('items')
    quantities = {str(row.id): row.quantity_ordered for row in context.lines}
    complete = isinstance(items, list) and len(items) == len(quantities) and bool(quantities) and {
        item['line_id'] for item in items} == set(quantities) and all(
            item['received'] == quantities[item['line_id']] and item['damaged'] == 0 for item in items)
    if not complete or counted.get('condition') != 'intact':
        return 'Unknown, short or damaged contents need Customer Service review before another delivery or pickup.'
    return None


def detail(db, auth, order_id):
    if 'provider_user' in auth.role_codes:
        raise HTTPException(403, 'Internal return handling is for BuyBetter staff.')
    context = ops._require_operation_context(db, order_id)
    order = context.operation
    events, receipt, details, decision = facts(db, context)
    routes = db.scalars(select(FulfillmentRoute).where(FulfillmentRoute.is_active.is_(True),
        FulfillmentRoute.provider_fulfillment_method_code == 'store_pickup',
        FulfillmentRoute.requires_provider_assignment.is_(False)).order_by(FulfillmentRoute.route_name)).all()
    history = db.scalars(select(ProviderAssignment).where(ProviderAssignment.order_operation_id == order_id)
        .order_by(ProviderAssignment.assigned_at.desc())).all()
    dispatched = any(row.handover_mode == 'provider_dispatch' and row.handover_status == 'completed' for row in context.handovers)
    actions = [action for action in PERMISSIONS if allowed(auth, action)]
    return dict(attempt=order.attempt_number, version=utc(order.latest_operational_event_at),
        relevant=bool(receipt or dispatched or any(event.event_type == EVENT for event in events) or order.current_status in {'in_progress', 'delivery_exception', 'returned', 'returned_complete'}),
        can_report_failed=logistics_records.can_report_failed(context), can_receive=logistics_records.can_receive_return(context),
        receipt=dict(at=utc(receipt.occurred_at), actor=receipt.actor_ref, note=receipt.note) if receipt else None,
        preparation_block_reason=preparation_block_reason(context, details) if receipt else None,
        details=details, decision=decision, allowed=actions,
        lines=[dict(id=str(row.id), name=row.product_name_snapshot, ordered=row.quantity_ordered) for row in context.lines],
        pickup_routes=[dict(code=row.route_code, name=row.route_name) for row in routes],
        assignments=[dict(id=str(row.id), provider=row.provider_code, reference=row.provider_reference,
            assigned_at=utc(row.assigned_at), estimated_cost=row.estimated_delivery_cost_amount,
            actual_cost=row.actual_delivery_cost_amount, current=any(row.id == item.id for item in context.assignments)) for row in history],
        history=[dict(at=utc(event.occurred_at), actor=event.actor_ref, **value(event)) for event in events if event.event_type == EVENT])


def _contents(context, items):
    if items is None:
        return None
    lines = {row.id: row for row in context.lines}
    if len(items) != len(lines) or {item.line_id for item in items} != set(lines):
        raise HTTPException(422, 'Count each order line once, including zero when nothing came back.')
    for item in items:
        if item.received > lines[item.line_id].quantity_ordered or item.damaged > item.received:
            raise HTTPException(422, 'Returned counts cannot exceed the order; damaged counts cannot exceed the received count.')
    return [item.model_dump(mode='json') for item in items]


def save(db, auth, order_id, payload):
    if not allowed(auth, payload.action):
        raise HTTPException(403, 'You do not have permission for this return action.')
    context = ops._require_operation_context(db, order_id, lock=True)
    order = context.operation
    body = payload.model_dump(mode='json', exclude={'request_id'})
    body['reason'] = body['reason'].strip()
    if not body['reason']:
        raise HTTPException(422, 'Enter the reason or next step.')
    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    prior = db.get(FulfillmentEvent, payload.request_id)
    if prior:
        if prior.event_type != EVENT or prior.order_operation_id != order_id or prior.actor_ref != auth.email or value(prior).get('fingerprint') != fingerprint:
            raise HTTPException(409, 'This save reference belongs to another action.')
        return dict(status='no_change', **detail(db, auth, order_id))
    if payload.expected_attempt != order.attempt_number or utc(payload.expected_version) != utc(order.latest_operational_event_at):
        raise HTTPException(409, 'The order changed. Refresh and review its current return details.')
    _, receipt, counted, decision = facts(db, context)
    action = payload.action
    previous_status = order.current_status
    extra = {}
    if action == 'failed':
        if not logistics_records.can_report_failed(context):
            raise HTTPException(409, 'Only a dispatched delivery can be reported unsuccessful.')
        assignment = context.assignments[0]
        ops.add_provider_status_update(db, auth=auth, order_operation_id=order_id,
            provider_code=assignment.provider_code, provider_assignment_id=assignment.id,
            update_source_type='internal_manual', provider_status_code='customer_unavailable', mapped_internal_status='delivery_exception',
            submitted_by_ref=auth.email, submitted_by_display=auth.name, status_note=body['reason'], actual_delivery_cost_amount=None, commit=False)
    elif action in {'receive', 'contents'}:
        items = _contents(context, payload.items)
        if action == 'receive':
            if receipt:
                raise HTTPException(409, 'Physical receipt is already recorded. Update counted contents instead.')
            if not (payload.location or '').strip():
                raise HTTPException(422, 'Record where the parcel was physically received.')
            logistics_records.receive_return(db, auth=auth, order_id=order_id,
                physically_received=payload.physically_received, condition=payload.condition, reason=body['reason'], commit=False, expected_attempt=payload.expected_attempt)
        elif not receipt:
            raise HTTPException(409, 'Confirm physical receipt before counting the returned goods.')
        elif decision:
            raise HTTPException(409, 'A next step has already been recorded for this return.')
        if action == 'contents' and items is None:
            raise HTTPException(422, 'Enter the actual returned counts.')
        extra.update(items=items, location=(payload.location or '').strip() or counted.get('location'),
            condition=payload.condition or counted.get('condition'), receipt_attempt=order.attempt_number)
    else:
        if not receipt:
            raise HTTPException(409, 'Confirm that the parcel is back before choosing its next step.')
        if decision:
            raise HTTPException(409, 'This return already has a next step. Review its history and follow-up.')
        if action in {'redeliver', 'pickup'}:
            reason = preparation_block_reason(context, counted)
            if reason:
                raise HTTPException(409, reason)
            if action == 'pickup':
                route = db.get(FulfillmentRoute, payload.pickup_route_code) if payload.pickup_route_code else None
                if not payload.customer_confirmed or not route or not route.is_active or route.provider_fulfillment_method_code != 'store_pickup' or route.requires_provider_assignment:
                    raise HTTPException(422, 'Confirm the customer requested pickup and choose an active store pickup point.')
                order.fulfillment_override = dict(kind='return_pickup', source_route=order.route_code,
                    source_service=order.service_level_code, confirmed_by=auth.email, reason=body['reason'])
                order.route_code = route.route_code
                order.pickup_location_code = route.route_code
                order.pickup_location_label = route.route_name
            now = datetime.now(UTC)
            extra.update(receipt_attempt=order.attempt_number, next_attempt=order.attempt_number + 1)
            order.attempt_number += 1
            order.attempt_started_at = now
            # Same order and goods; normal picking, independent QC and dispatch follow.
            order.current_status = 'ready_to_pack'
        elif action == 'follow_up':
            from app.schemas.logistics_followups import FollowUpRequest
            from app.services.logistics_followups import save as save_follow_up
            result = save_follow_up(db, auth, order_id, FollowUpRequest(request_id=uuid5(payload.request_id, 'follow-up'),
                expected_revision=payload.expected_follow_up_revision, next_action=body['reason'],
                owner_user_id=payload.owner_user_id, follow_up_at=payload.follow_up_at), commit=False)
            extra['follow_up_revision'] = result['item']['revision']
        elif action == 'refund_request':
            extra['case_id'] = str(ops.open_resolution_case(db, auth=auth, order_operation_id=order_id,
                resolution_type='refund', request_source='internal', request_channel='logistics',
                request_reason_code='parcel_returned', request_reason_note=body['reason'], financial_effect_mode='refund_required', commit=False))
        elif action == 'close':
            from app.models.logistics_followups import LogisticsFollowUp
            from app.schemas.logistics_followups import FollowUpRequest
            from app.services.logistics_followups import save as save_follow_up
            follow_up = db.get(LogisticsFollowUp, order_id)
            if (follow_up.revision if follow_up else 0) != payload.expected_follow_up_revision:
                raise HTTPException(409, 'The follow-up changed. Review it before closing Logistics work.')
            if follow_up and follow_up.state == 'open':
                save_follow_up(db, auth, order_id, FollowUpRequest(request_id=uuid5(payload.request_id, 'close-follow-up'),
                    expected_revision=payload.expected_follow_up_revision, next_action=follow_up.next_action,
                    owner_user_id=follow_up.owner_user_id, follow_up_at=follow_up.follow_up_at,
                    state='resolved', note=body['reason']), commit=False)
        # Closing Logistics never cancels the sale or closes a financial case.
    order.latest_operational_event_at = datetime.now(UTC)
    db.add(FulfillmentEvent(id=payload.request_id, order_operation_id=order_id, event_type=EVENT,
        from_status=previous_status, to_status=order.current_status, actor_type='user', actor_ref=auth.email,
        note=json.dumps({**body, **extra, "fingerprint":fingerprint}, default=str)))
    db.commit()
    return dict(status='saved', **detail(db, auth, order_id))
