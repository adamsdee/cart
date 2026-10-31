"""Source relays must preserve the line referenced by an open shortage report."""
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import OrderOperationLine, ResolutionItem
from app.services import resolution_gateway as gateway
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_api_workflow import _login
from test_stock_resolutions import stock_order, request


def setup_case(stock_order, monkeypatch, storefront):
    db, order, line, client = stock_order
    order.storefront_code = storefront
    order.channel_code = 'SHOPIFY_WHOLESALE' if storefront == 'shopify' else 'WOO_ECOM'
    order.order_total_amount = Decimal('8000.00')
    order.checkout_delivery_charge_amount = 0
    line.external_line_ref = '777'
    line.barcode = 'ORIGINAL-BARCODE'
    db.commit()
    response = client.post(f'/orders/{order.id}/mark-pending', json=request(line))
    assert response.status_code == 200, response.text
    monkeypatch.setattr(gateway, 'preview', lambda _, sku=line.sku: {'test_adapter': False, 'money_review': {
        'version': 'unchanged-native-money', 'currency': 'NGN', 'original_total': '8000.00',
        'lines': [{'line_ref': '777', 'sku': sku, 'quantity': 2, 'paid_total': '8000.00'}]}})
    return db, order, line, client


def replay(db, order, rows):
    identifier, created = ingest_ymir_normalized_order(db, {'channel_code': order.channel_code,
        'source_system': order.storefront_code, 'external_id': order.external_order_ref,
        'payload': {'order_total_amount': '8000.00', 'checkout_delivery_charge_amount': '0.00',
            'line_items': rows}})
    assert identifier == order.id and not created
    db.expire_all()


@pytest.mark.parametrize('storefront', ['shopify', 'woocommerce'])
@pytest.mark.parametrize('product_ref', ['sku:SKU-001', 'product.product:2432'])
def test_replay_and_canonical_product_alias_keep_the_pending_line_and_money_review(stock_order, monkeypatch, storefront, product_ref):
    db, order, line, client = setup_case(stock_order, monkeypatch, storefront)
    original_id, original_sku = line.id, line.sku
    rows = [{'id': '777', 'sku': original_sku, 'product_ref': product_ref,
        'quantity': 2, 'unit_price': '4000.00', 'name': 'Updated source display name'}]
    for _ in range(2):
        replay(db, order, rows)
        current = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
        item = db.scalar(select(ResolutionItem))
        assert current.id == original_id
        assert item.order_operation_line_id == original_id
        assert current.product_ref == product_ref
        assert current.barcode == 'ORIGINAL-BARCODE'
        assert item.quantity_requested == 1
        _login(client, 'cs@buybetter.ng')
        reviewed = client.get(f'/orders/{order.id}/stock-resolutions/money-review')
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()['items'] == [{'id': str(item.id), 'original_paid_amount': '4000.00'}]
        assert order.current_status == 'needs_resolution'


def test_changed_product_does_not_inherit_the_reported_missing_line(stock_order, monkeypatch):
    db, order, line, client = setup_case(stock_order, monkeypatch, 'shopify')
    original_id = line.id
    replay(db, order, [{'id': '777', 'sku': 'OTHER-SKU', 'product_ref': 'product.product:999',
        'quantity': 2, 'unit_price': '4000.00'}])
    current = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    assert current.id != original_id
    assert db.scalar(select(ResolutionItem)).order_operation_line_id != current.id
    _login(client, 'cs@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/money-review').status_code == 409


def test_changed_quantities_keep_identity_but_still_require_matching_native_money(stock_order, monkeypatch):
    db, order, line, client = setup_case(stock_order, monkeypatch, 'shopify')
    original_id = line.id
    replay(db, order, [{'id': '777', 'sku': line.sku, 'quantity': 1, 'unit_price': '8000.00'}])
    current = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    assert current.id == original_id
    assert db.scalar(select(ResolutionItem)).order_operation_line_id == original_id
    _login(client, 'cs@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/money-review').status_code == 409


def test_a_different_native_product_with_the_same_sku_cannot_inherit_the_pending_line(stock_order, monkeypatch):
    db, order, line, client = setup_case(stock_order, monkeypatch, 'shopify')
    line.product_ref = 'product.product:2432'
    db.commit()
    original_id = line.id
    replay(db, order, [{'id': '777', 'sku': line.sku, 'product_ref': 'product.product:999',
        'quantity': 2, 'unit_price': '4000.00'}])
    current = db.scalar(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id))
    assert current.id != original_id
    assert db.scalar(select(ResolutionItem)).order_operation_line_id != current.id
    _login(client, 'cs@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/money-review').status_code == 409


def test_ambiguous_source_rows_cannot_choose_a_pending_line_arbitrarily(stock_order, monkeypatch):
    db, order, line, client = setup_case(stock_order, monkeypatch, 'shopify')
    original_id = line.id
    row = {'id': '777', 'sku': line.sku, 'quantity': 1, 'unit_price': '4000.00'}
    replay(db, order, [row, dict(row)])
    current = list(db.scalars(select(OrderOperationLine).where(OrderOperationLine.order_operation_id == order.id)))
    assert len(current) == 2 and original_id not in {value.id for value in current}
    assert db.scalar(select(ResolutionItem)).order_operation_line_id not in {value.id for value in current}
    _login(client, 'cs@buybetter.ng')
    assert client.get(f'/orders/{order.id}/stock-resolutions/money-review').status_code == 409
