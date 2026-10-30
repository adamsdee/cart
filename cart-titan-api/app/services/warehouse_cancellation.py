"""Warehouse evidence precedes reversal of a completed stock booking."""
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select

from app.models import OrderOperationLine, ResolutionExecutionEffect, ResolutionItem
from app.services import stock_resolutions as stock


def required(case):
    decision = case.decision_json or {}
    snapshot = decision.get('native_preview', {}).get('native_snapshot', {})
    return (case.current_status not in stock.OPEN and decision.get('outcome') == 'cancel_order'
            and any(row.get('state') == 'done' for row in snapshot.get('deliveries', [])))


def confirmation(db, case):
    from app.services.stock_decisions import current_effect
    effect = current_effect(db, case, 'warehouse_confirmation') if case.decision_json else None
    return effect.response_payload_json if effect else None


def review(db, case):
    if not required(case):
        return None
    lines = {row.id: row for row in db.scalars(select(OrderOperationLine).where(
        OrderOperationLine.order_operation_id == case.order_operation_id))}
    missing = {}
    for item in db.scalars(select(ResolutionItem).where(ResolutionItem.resolution_case_id == case.id)):
        line = lines.get(item.order_operation_line_id)
        if line:
            missing[line.external_line_ref] = missing.get(line.external_line_ref, 0) + item.quantity_requested
    items, seen = [], set()
    for line in case.decision_json['original_lines']:
        reference = line.get('external_line_ref')
        if not reference or reference in seen:
            raise HTTPException(409, 'The original product identities need review before Warehouse confirmation')
        seen.add(reference)
        quantity = line['quantity_ordered']
        absent = missing.get(reference, 0)
        if absent > quantity:
            raise HTTPException(409, 'The reported missing quantity exceeds the original order')
        items.append({'line_ref': reference, 'name': line['product_name_snapshot'], 'sku': line['sku'],
                      'ordered_quantity': quantity, 'reported_missing_quantity': absent})
    return {'required': True, 'decision_hash': case.decision_json['decision_hash'],
            'items': items, 'confirmation': confirmation(db, case)}


def confirm(db, order_id, request, *, actor):
    from app.services.stock_decisions import current_effect
    order = stock.order_for_update(db, order_id)
    case = stock.active_case(db, order_id)
    if (not case or not required(case) or case.resolution_stage != 'pre_handover'
            or order.current_status != 'needs_resolution'):
        raise HTTPException(409, 'Warehouse confirmation is available for this held pre-handover cancellation only')
    data = review(db, case)
    if request.decision_hash != data['decision_hash']:
        raise HTTPException(409, 'Review the current customer decision before confirming stock')
    if len(request.note.strip()) < 3:
        raise HTTPException(422, 'Record where the goods were physically checked')
    expected = {item['line_ref']: item for item in data['items']}
    actual = {item.line_ref: item.quantity_present for item in request.items}
    if len(actual) != len(request.items) or set(actual) != set(expected):
        raise HTTPException(422, 'Confirm every original order line exactly once')
    for reference, quantity in actual.items():
        line = expected[reference]
        if quantity > line['ordered_quantity'] - line['reported_missing_quantity']:
            raise HTTPException(409, 'Reported missing goods cannot be returned to sellable stock by this confirmation')
    body = request.model_dump(mode='json')
    body['items'] = sorted(body['items'], key=lambda row: row['line_ref'])
    existing = current_effect(db, case, 'warehouse_confirmation')
    if existing:
        if existing.request_payload_json['confirmation'] != body:
            raise HTTPException(409, 'The recorded Warehouse confirmation must retain its original quantities and evidence')
        return case
    execution = current_effect(db, case, 'stock_resolution')
    if execution and execution.effect_status not in {'awaiting_payment', 'awaiting_refund', 'needs_review'}:
        raise HTTPException(409, 'Check the existing native execution before recording physical stock evidence')
    effect = ResolutionExecutionEffect(resolution_case_id=case.id, effect_type='warehouse_confirmation',
        effect_status='recorded', target_system='warehouse', request_payload_json={
            'decision': {'decision_hash': request.decision_hash}, 'confirmation': body})
    db.add(effect)
    db.flush()
    effect.response_payload_json = {'id': str(effect.id), 'case_id': str(case.id),
        'decision_hash': request.decision_hash, 'actor': actor, 'at': datetime.now(UTC).isoformat(),
        'note': request.note.strip(), 'items': [{**line, 'quantity_present': actual[line['line_ref']]} for line in data['items']],
        'stock_restored': False}
    stock.event(db, case, order, 'warehouse_cancellation_stock_confirmed', actor,
        'Warehouse recorded the goods physically present before cancellation; native stock corrections remain pending.')
    db.commit()
    return case
