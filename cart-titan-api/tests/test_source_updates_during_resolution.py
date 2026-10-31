from copy import deepcopy
from sqlalchemy import select

from app.models import OrderOperationLine, ResolutionCase
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request, fake_gateway, decide


def test_intermediate_native_refund_snapshot_cannot_replace_approved_lines_or_unpause_order(stock_order, monkeypatch):
    db, order, line, client = stock_order
    fake_gateway(monkeypatch)
    opened = client.post(f'/orders/{order.id}/mark-pending', json=request(line)).json()
    decided = decide(client, order, opened, outcome='swap', replacement='product.product:7')
    assert decided.status_code == 200, decided.text
    case = db.scalar(select(ResolutionCase).where(ResolutionCase.order_operation_id == order.id))
    approved = deepcopy(case.decision_json)
    ids = list(db.scalars(select(OrderOperationLine.id).where(OrderOperationLine.order_operation_id == order.id)))
    total = order.order_total_amount
    identifier, created = ingest_ymir_normalized_order(db, {
        'source_system': order.storefront_code, 'external_id': order.external_order_ref,
        'payload': {'external_order_id': order.external_order_ref, 'source_order_status': 'refunded',
            'payment_state': 'cleared', 'is_actionable': True, 'total': '0.00',
            'line_items': [{'id': 'intermediate-line', 'sku': 'INTERMEDIATE', 'quantity': 1, 'unit_price': 0}]}})
    assert identifier == order.id and created is False
    db.refresh(order); db.refresh(case)
    assert order.current_status == 'needs_resolution'
    assert order.order_total_amount == total
    assert case.decision_json == approved
    assert case.current_status == 'awaiting_finance'
    assert list(db.scalars(select(OrderOperationLine.id).where(OrderOperationLine.order_operation_id == order.id))) == ids
