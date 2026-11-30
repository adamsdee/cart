"""Queue eligibility and retry-safe per-order execution, using existing operations.

The request UUID is stored as an ordinary audit event in the same transaction as
its operation. This is a receipt, not a background batch/job system. Replaying
that UUID returns the receipt; it never repeats notification/provider work.
"""
from collections import defaultdict
from datetime import UTC
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import FulfillmentEvent, FulfillmentRoute, OrderOperation
from app.repositories.operations import list_contexts_for_operations
from app.repositories.providers import list_providers
from app.schemas.bulk_workflow import ActionRequest
from app.services import operations as ops
from app.services.token_auth import AuthContext
from app.services.fulfillment_attempts import current_events

PERMISSIONS = {
    'picked': 'order.pack.mark', 'ready': 'qc.perform', 'rework': 'qc.perform',
    'assign': 'provider.assign', 'handover': 'handover.record',
    'pickup_arrival': 'handover.record', 'locker_deposit': 'handover.record',
    'pickup_ready': 'pickup.notification.send', 'pickup_complete': 'pickup.collection.record',
    'delivered': 'provider_status.update',
}
RECEIPT_EVENT = 'bulk_workflow_completed'


def eligibility(db: Session, auth: AuthContext, ids: list[UUID]) -> dict:
    orders = list(db.scalars(select(OrderOperation).where(OrderOperation.id.in_(ids))))
    contexts = list_contexts_for_operations(db, orders)
    routes = {r.route_code: r for r in db.scalars(select(FulfillmentRoute))}
    providers = list_providers(db)
    events = defaultdict(list)
    for event in db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.order_operation_id.in_(ids))):
        events[event.order_operation_id].append(event)
    picked = {oid for oid, rows in events.items() if any(e.event_type == 'order_picked' and (e.actor_ref or '').casefold() == auth.email.casefold() for e in current_events(contexts[oid].operation, rows))}
    items = []
    for order in orders:
        context = contexts[order.id]
        route = routes.get(order.route_code)
        method = ops._resolve_required_fulfillment_method_code(route)
        delivery = method == 'provider_delivery'
        pickup = ops._is_pickup_fulfillment_method(method)
        availability = ops._pickup_availability_state(order, route, events[order.id])
        assignment = context.assignments[0] if context.assignments else None
        compatible = []
        for provider in providers:
            supported, _ = ops.provider_supports_assignment(provider, required_fulfillment_method_code=method,
                required_service_code=order.service_level_code, required_coverage_code=order.coverage_code)
            if supported:
                matches_order, _ = ops.provider_supports_assignment(provider, required_fulfillment_method_code=method,
                    required_service_code=order.service_level_code, required_coverage_code=order.coverage_code, matching_only=True)
                compatible.append({'code': provider.provider_code, 'name': provider.provider_name, 'mode': provider.provider_mode,
                    'matches_order': matches_order})
        hold = None
        try:
            ops._require_actionable(order)
        except HTTPException as exc:
            hold = str(exc.detail)
        actions = {}
        for action, permission in PERMISSIONS.items():
            if permission not in auth.permissions:
                continue
            reason = hold
            required_status = {'picked': 'ready_to_pack', 'ready': 'picked', 'rework': 'picked', 'delivered': 'in_progress'}.get(action, 'ready')
            if not reason and order.current_status != required_status:
                reason = f'Requires {required_status.replace("_", " ")}'
            if not reason and action == 'ready' and order.id in picked:
                reason = 'QC must be completed by someone who did not pick this order'
            if not reason and action in {'assign', 'handover', 'delivered'}:
                if not delivery:
                    reason = 'Use the pickup workflow for this order'
                elif action == 'assign':
                    if assignment:
                        reason = 'Provider already assigned'
                    elif not compatible:
                        reason = 'No approved compatible provider'
                elif not assignment:
                    reason = 'Assign a provider first'
                elif action == 'handover' and assignment.provider_code not in {p['code'] for p in compatible}:
                    reason = 'Assigned provider is no longer approved or compatible'
            if not reason and (action.startswith('pickup_') or action == 'locker_deposit'):
                if not pickup:
                    reason = 'This is not a pickup order'
                elif action in {'pickup_ready', 'pickup_complete'} and availability != 'available':
                    reason = ops._pickup_pending_note(order, route)
                elif action == 'pickup_arrival' and availability != 'arrival_pending':
                    reason = 'Arrival is not required or is already recorded'
                elif action == 'pickup_arrival' and 'surulere' in f'{ops._pickup_location_code(order, route)} {ops._pickup_location_label(order, route)}'.lower() and not any(e.event_type == 'pickup_shipped_to_surulere' for e in current_events(order, events[order.id])):
                    reason = 'Record shipment to Surulere first'
                elif action == 'locker_deposit' and (availability != 'deposit_pending' or order.route_code == 'abuja_fez_locker_pickup'):
                    reason = 'Deposit is not required, already recorded, or confirmed by the provider'
            actions[action] = reason
        items.append({'id': str(order.id), 'external_order_ref': order.external_order_ref,
                      'version': order.latest_operational_event_at.isoformat(), 'actions': actions,
                      'providers': compatible if delivery else [], 'assignment_id': str(assignment.id) if assignment else None,
                      'provider_code': assignment.provider_code if assignment else None})
    return {'items': items}


def _fingerprint(action: str, payload: ActionRequest) -> str:
    return hashlib.sha256((action + payload.model_dump_json()).encode()).hexdigest()


def receipt(db: Session, auth: AuthContext, order_id: UUID, request_id: UUID):
    event = db.get(FulfillmentEvent, request_id)
    if event is None or event.event_type != RECEIPT_EVENT or event.order_operation_id != order_id or event.actor_ref != auth.email:
        raise HTTPException(status_code=404, detail='No completed receipt for this request')
    return {'outcome': 'updated', 'order_operation_id': str(order_id), **json.loads(event.note)}


def execute(db: Session, auth: AuthContext, order_id: UUID, action: str, payload: ActionRequest):
    if PERMISSIONS[action] not in auth.permissions:
        raise HTTPException(status_code=403, detail='forbidden')
    context = ops._require_operation_context(db, order_id, lock=True)
    previous = db.get(FulfillmentEvent, payload.request_id)
    fingerprint = _fingerprint(action, payload)
    if previous:
        result = receipt(db, auth, order_id, payload.request_id)
        if result['fingerprint'] != fingerprint:
            raise HTTPException(status_code=409, detail='Request ID was already used for different input')
        return {**result, 'outcome': 'no_change'}
    current_version = context.operation.latest_operational_event_at
    if current_version.tzinfo is None:
        current_version = current_version.replace(tzinfo=UTC)
    expected_version = payload.expected_version
    if expected_version.tzinfo is None:
        expected_version = expected_version.replace(tzinfo=UTC)
    if current_version != expected_version:
        raise HTTPException(status_code=409, detail='Order changed since selection; refresh and review it')
    item = eligibility(db, auth, [order_id])['items'][0]
    if item['actions'].get(action):
        raise HTTPException(status_code=409, detail=item['actions'][action])
    if action in {'rework', 'delivered'} and not payload.note.strip():
        raise HTTPException(status_code=422, detail='A reason or confirmation note is required')
    common = {'auth': auth, 'order_operation_id': order_id, 'commit': False}
    note = payload.note.strip() or 'Bulk workflow action'
    if action == 'pickup_complete':
        if not payload.pickup_recipient or not payload.pickup_recipient.strip() or not payload.pickup_accepted:
            raise HTTPException(status_code=422, detail='Recipient and pickup acceptance are required for each order')
        note = f"Picked up by {payload.pickup_recipient.strip()} · Released by {auth.email} · Pickup confirmation accepted by recipient · {note}"
    if action == 'picked':
        ops.mark_picked(db, **common, note=note)
    elif action == 'ready':
        ops.mark_ready(db, **common, qc_note=note)
    elif action == 'rework':
        ops.return_for_rework(db, **common, qc_note=note)
    elif action == 'assign':
        if not payload.provider_code:
            raise HTTPException(status_code=422, detail='Choose a provider')
        ops.assign_provider(db, **common, provider_code=payload.provider_code, provider_mode=None,
                            estimated_delivery_cost_amount=payload.estimated_delivery_cost_amount, note=note)
    elif action == 'handover':
        handover_reference = (payload.handover_reference or '').strip() or item['provider_code']
        ops.record_handover(db, **common, handover_mode='provider_dispatch', handover_party_type='provider',
                            handover_party_ref=handover_reference, note=note)
    elif action == 'delivered':
        ops.add_provider_status_update(db, **common, provider_code=item['provider_code'],
            provider_assignment_id=UUID(item['assignment_id']), update_source_type='internal_manual',
            provider_status_code='delivered', mapped_internal_status='delivered', submitted_by_ref=auth.email,
            submitted_by_display=auth.name, status_note=note, actual_delivery_cost_amount=payload.actual_delivery_cost_amount)
    else:
        handler = {'pickup_arrival': ops.record_pickup_arrival, 'locker_deposit': ops.record_locker_deposit,
                   'pickup_ready': ops.send_pickup_ready_notification, 'pickup_complete': ops.mark_collected}[action]
        handler(db, **common, note=note)
    result = {'action': action, 'fingerprint': fingerprint, 'message': 'Updated'}
    db.add(FulfillmentEvent(id=payload.request_id, order_operation_id=order_id, event_type=RECEIPT_EVENT,
        actor_type='user', actor_ref=auth.email, from_status=context.operation.current_status,
        to_status=context.operation.current_status, note=json.dumps(result)))
    db.commit()
    return {'outcome': 'updated', 'order_operation_id': str(order_id), **result}
