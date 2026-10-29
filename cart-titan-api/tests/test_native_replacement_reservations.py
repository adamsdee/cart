from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models import ResolutionExecutionEffect
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request


def prepare(stock_order, monkeypatch):
    db, order, line, client = stock_order
    case = client.post(f'/orders/{order.id}/mark-pending', json=request(line)).json()
    _login(client, 'cs@buybetter.ng')
    price = str((Decimal(str(line.line_total_amount))/line.quantity_ordered).quantize(Decimal('.01')))
    monkeypatch.setattr(gateway, 'preview', lambda order: {'posted_correction_required': True, 'source_fingerprint': 'native-snapshot', 'reservation_required': True})
    monkeypatch.setattr(gateway, 'product', lambda ref, **context: {'product_ref': ref, 'odoo_product_id': 7,
        'sku': 'REPLACEMENT', 'name': 'Replacement wash', 'unit_price': price, 'price_version': 'quote-v1',
        'currency': order.currency_code, 'available_quantity': 10})
    payload = {'outcome': 'resolve_items', 'customer_confirmed': True, 'contact_channel': 'phone', 'note': 'Customer agreed to this replacement',
        'items': [{'resolution_item_id': case['items'][0]['id'], 'outcome': 'swap', 'replacement_product_ref': 'product.product:7',
            'replacement_unit_price': price, 'replacement_price_version': 'quote-v1'}]}
    def receipt(body):
        return {'reservation_id': body['reservation_id'], 'decision_hash': body['decision']['decision_hash'],
            'status': 'reserved', 'native_confirmed': True, 'availability_confirmed': True, 'native_picking_id': 77, 'expires_at': None,
            'lines': [{'product_id': 7, 'reserved_quantity': 1}]}
    return db, order, client, case, payload, receipt


def test_decision_persists_intent_before_native_call_and_waits_for_finance(stock_order, monkeypatch):
    db, order, client, case, payload, receipt = prepare(stock_order, monkeypatch)
    seen = []
    def reserve(body):
        persisted = db.get(ResolutionExecutionEffect, UUID(body['reservation_id']))
        assert persisted is not None
        assert persisted.request_payload_json == body
        seen.append(body)
        return receipt(body)
    monkeypatch.setattr(gateway, 'reserve', reserve)
    response = client.post(f'/orders/{order.id}/stock-resolutions/decision', json=payload)
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'awaiting_finance'
    assert len(seen) == 1
    db.refresh(order); assert order.current_status == 'needs_resolution'
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'CS cannot approve'}).status_code == 403


def test_unknown_ack_keeps_case_visible_and_retries_same_reservation(stock_order, monkeypatch):
    db, order, client, case, payload, receipt = prepare(stock_order, monkeypatch)
    seen = []
    def timeout(body):
        seen.append(body)
        raise HTTPException(503, 'Lost native acknowledgement')
    monkeypatch.setattr(gateway, 'reserve', timeout)
    assert client.post(f'/orders/{order.id}/stock-resolutions/decision', json=payload).status_code == 503
    current = client.get(f'/orders/{order.id}/stock-resolutions').json()['items'][0]
    assert current['status'] == 'stock_reservation_review'
    assert current['decision']['decision_hash'] == seen[0]['decision']['decision_hash']
    _login(client, 'finance@buybetter.ng')
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Not yet secured'}).status_code == 409
    _login(client, 'cs@buybetter.ng')
    def reserved(body):
        seen.append(body)
        return receipt(body)
    monkeypatch.setattr(gateway, 'reserve', reserved)
    response = client.post(f'/orders/{order.id}/stock-resolutions/reserve-stock')
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'awaiting_finance'
    assert seen[0] == seen[1]
    effects = list(db.scalars(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.resolution_case_id == UUID(case['id']))))
    assert len(effects) == 1
    assert effects[0].effect_status == 'reserved'


def test_partial_or_unbound_reservation_never_allows_finance(stock_order, monkeypatch):
    db, order, client, case, payload, receipt = prepare(stock_order, monkeypatch)
    monkeypatch.setattr(gateway, 'reserve', lambda body: {**receipt(body), 'lines': []})
    assert client.post(f'/orders/{order.id}/stock-resolutions/decision', json=payload).status_code == 409
    assert client.get(f'/orders/{order.id}/stock-resolutions').json()['items'][0]['status'] == 'stock_reservation_review'
    db.refresh(order); assert order.current_status == 'needs_resolution'


def test_changed_quote_is_rejected_before_intent_or_native_write(stock_order, monkeypatch):
    db, order, client, case, payload, receipt = prepare(stock_order, monkeypatch)
    payload['items'][0]['replacement_price_version'] = 'stale-quote'
    monkeypatch.setattr(gateway, 'reserve', lambda body: (_ for _ in ()).throw(AssertionError('must not reserve an unreviewed quote')))
    response = client.post(f'/orders/{order.id}/stock-resolutions/decision', json=payload)
    assert response.status_code == 409
    assert not list(db.scalars(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.resolution_case_id == UUID(case['id']))))


def test_search_requires_open_order_context_and_preserves_missing_quantity(stock_order, monkeypatch):
    db, order, line, client = stock_order
    _login(client, 'cs@buybetter.ng')
    assert client.get('/orders/replacement-products', params={'q': 'wash'}).status_code == 422
    assert client.get('/orders/replacement-products', params={'q': 'wash', 'order_id': str(order.id)}).status_code == 409
    _login(client, 'processor@buybetter.ng')
    client.post(f'/orders/{order.id}/mark-pending', json=request(line))
    _login(client, 'cs@buybetter.ng')
    seen = []
    monkeypatch.setattr(gateway, 'products', lambda query, **context: (seen.append((query, context)) or {'items': []}))
    response = client.get('/orders/replacement-products', params={'q': 'wash', 'order_id': str(order.id), 'quantity': 2})
    assert response.status_code == 200
    assert seen[0][0] == 'wash'
    assert seen[0][1]['order'].id == order.id
    assert seen[0][1]['quantity'] == 2
