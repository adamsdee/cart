from copy import deepcopy

import pytest
from sqlalchemy import select

from app.models import ResolutionExecutionEffect
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request, fake_gateway


def prepare(stock_order, monkeypatch):
    db, order, line, client = stock_order
    calls = fake_gateway(monkeypatch)
    preview = gateway.preview
    monkeypatch.setattr(gateway, 'preview', lambda order: {
        **preview(order), 'native_snapshot': {'deliveries': [{'id': 91, 'state': 'done'}]}})
    client.post(f'/orders/{order.id}/mark-pending', json=request(line)).raise_for_status()
    _login(client, 'cs@buybetter.ng')
    selected = client.post(f'/orders/{order.id}/stock-resolutions/decision', json={
        'outcome': 'cancel_order', 'customer_confirmed': True, 'contact_channel': 'phone',
        'note': 'Customer requests cancellation before handover'})
    assert selected.status_code == 200, selected.text
    _login(client, 'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Finance approves full cancellation'}).raise_for_status()
    review = selected.json()['warehouse_review']
    body = {'decision_hash': review['decision_hash'], 'confirmed': True, 'note': 'Checked shelf and packing area',
            'items': [{'line_ref': item['line_ref'], 'quantity_present': item['ordered_quantity'] - item['reported_missing_quantity']}
                      for item in review['items']]}
    return db, order, client, review, body, calls


def test_cancellation_cannot_start_native_execution_without_warehouse_evidence(stock_order, monkeypatch):
    db, order, client, _, _, calls = prepare(stock_order, monkeypatch)
    result = client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert result.status_code == 409 and 'Warehouse' in result.json()['detail']
    assert calls == []
    assert db.scalar(select(ResolutionExecutionEffect.id).where(ResolutionExecutionEffect.effect_type == 'stock_resolution')) is None


def test_warehouse_confirmation_is_bound_to_decision_and_changes_neither_stock_nor_fulfilment(stock_order, monkeypatch):
    db, order, client, _, body, calls = prepare(stock_order, monkeypatch)
    _login(client, 'processor@buybetter.ng')
    path = f'/orders/{order.id}/stock-resolutions/warehouse-confirmation'
    result = client.post(path, json=body)
    assert result.status_code == 200, result.text
    proof = result.json()['warehouse_review']['confirmation']
    assert proof['actor'] == 'processor@buybetter.ng' and proof['stock_restored'] is False
    assert proof['decision_hash'] == body['decision_hash']
    assert client.post(path, json=body).json()['warehouse_review']['confirmation'] == proof
    db.refresh(order)
    assert order.current_status == 'needs_resolution'
    assert calls == []
    effects = list(db.scalars(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.effect_type == 'warehouse_confirmation')))
    assert len(effects) == 1 and effects[0].effect_status == 'recorded'
    changed = deepcopy(body)
    changed['note'] = 'Changed physical check'
    assert client.post(path, json=changed).status_code == 409


@pytest.mark.parametrize('role', ['cs@buybetter.ng', 'finance@buybetter.ng', 'qc@buybetter.ng'])
def test_other_roles_cannot_confirm_warehouse_stock(stock_order, monkeypatch, role):
    _, order, client, _, body, _ = prepare(stock_order, monkeypatch)
    _login(client, role)
    assert client.post(f'/orders/{order.id}/stock-resolutions/warehouse-confirmation', json=body).status_code == 403


def test_missing_products_foreign_lines_and_stale_decisions_cannot_be_confirmed_as_stock(stock_order, monkeypatch):
    _, order, client, review, body, _ = prepare(stock_order, monkeypatch)
    _login(client, 'processor@buybetter.ng')
    path = f'/orders/{order.id}/stock-resolutions/warehouse-confirmation'
    missing = next(item for item in review['items'] if item['reported_missing_quantity'])
    changed = deepcopy(body)
    next(item for item in changed['items'] if item['line_ref'] == missing['line_ref'])['quantity_present'] = missing['ordered_quantity']
    assert client.post(path, json=changed).status_code == 409
    assert client.post(path, json={**body, 'decision_hash': 'b' * 64}).status_code == 409
    assert client.post(path, json={**body, 'items': body['items'] + [body['items'][0]]}).status_code == 422
    changed = deepcopy(body)
    changed['items'][0]['line_ref'] = 'another-order-line'
    assert client.post(path, json=changed).status_code == 422
    assert client.post(path, json={**body, 'confirmed': False}).status_code == 422
