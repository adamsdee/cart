from copy import deepcopy

from sqlalchemy import select

from app.models import ResolutionExecutionEffect, ResolutionItem
from app.services import resolution_gateway as gateway
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request, fake_gateway


def test_unposted_cancellation_sends_original_missing_quantities_before_native_stock_release(stock_order, monkeypatch):
    db, order, line, client = stock_order
    calls = fake_gateway(monkeypatch, posted=False, first_status='needs_review')
    client.post(f'/orders/{order.id}/mark-pending', json=request(line)).raise_for_status()
    _login(client, 'cs@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/decision', json={
        'outcome': 'cancel_order', 'customer_confirmed': True, 'contact_channel': 'phone',
        'note': 'Customer agreed to a full cancellation before handover'}).raise_for_status()
    _login(client, 'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Finance approves the full refund'}).raise_for_status()
    result = client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert result.status_code == 200, result.text
    assert result.json()['status'] == 'needs_review'
    assert calls[0]['reported_missing_items'] == [{'line_ref': line.external_line_ref, 'quantity': 1}]
    effect = db.scalar(select(ResolutionExecutionEffect).where(ResolutionExecutionEffect.effect_type == 'stock_resolution'))
    assert effect.request_payload_json['reported_missing_items'] == calls[0]['reported_missing_items']
    assert not calls[0].get('warehouse_confirmation')


def test_retry_preserves_the_report_bound_before_first_native_execution(stock_order, monkeypatch):
    db, order, line, client = stock_order
    calls = fake_gateway(monkeypatch, posted=False, first_status='needs_review')
    client.post(f'/orders/{order.id}/mark-pending', json=request(line)).raise_for_status()
    _login(client, 'cs@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/decision', json={
        'outcome': 'cancel_order', 'customer_confirmed': True, 'contact_channel': 'phone',
        'note': 'Customer confirmed cancellation'}).raise_for_status()
    _login(client, 'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Finance approved'}).raise_for_status()
    client.post(f'/orders/{order.id}/stock-resolutions/execute').raise_for_status()
    first = deepcopy(calls[0])
    item = db.scalar(select(ResolutionItem))
    item.quantity_requested += 1
    db.commit()
    monkeypatch.setattr(gateway, 'receipt', lambda identity: {'execution_id': identity,
        'decision_hash': first['decision']['decision_hash'], 'status': 'needs_review', 'retry_safe': True})
    client.post(f'/orders/{order.id}/stock-resolutions/execute').raise_for_status()
    assert len(calls) == 2
    assert calls[1]['execution_id'] == first['execution_id']
    assert calls[1]['decision'] == first['decision']
    assert calls[1]['reported_missing_items'] == first['reported_missing_items']
