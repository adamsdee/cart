"""System observations must retain exact quantities and newer business state."""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app.api.routes import ingest
from app.config import RuntimeSettings
from app.models import FulfillmentEvent, OrderOperation, OrderOperationLine, ResolutionCase, ResolutionExecutionEffect
from app.services.stock_resolutions import order_version
from test_stock_resolutions import stock_order


@pytest.fixture
def automatic(stock_order, monkeypatch):
    monkeypatch.setattr(ingest, 'get_settings', lambda: RuntimeSettings(ymir_ingest_secret='shortage-test'))
    db, order, line, client = stock_order
    line.quantity_ordered = 5
    line.unit_price_amount = 2000
    line.line_total_amount = 10000
    order.order_total_amount = 10000
    db.commit()
    body = {'source_system': 'woocommerce', 'event_id': str(uuid4()),
            'items': [{'sku': line.sku, 'missing_quantity': 2}]}
    def post(payload=None):
        return client.post(f'/ingest/ymir/orders/{order.external_order_ref}/stock-shortage',
                           json=payload or body, headers={'X-Cart-Titan-Ingest-Secret': 'shortage-test'})
    return db, order, line, client, body, post


def test_exact_five_three_two_case_keeps_order_and_money_unchanged(automatic):
    db, order, line, _, _, post = automatic
    result = post()
    assert result.status_code == 202, result.text
    data = result.json()
    assert data['status'] == 'requested'
    assert data['items'][0]['missing_quantity'] == 2
    assert data['items'][0]['original_paid_amount'] == '4000.00'
    db.refresh(line); db.refresh(order)
    assert line.quantity_ordered == 5
    assert order.current_status == 'needs_resolution'
    assert db.query(ResolutionExecutionEffect).count() == 0
    audit = db.scalar(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'stock_shortage_reported'))
    assert (audit.actor_type, audit.actor_ref) == ('system', 'ymir')


@pytest.mark.parametrize('status', ['handed_over', 'completed', 'cancelled', 'delivered'])
@pytest.mark.parametrize('already_open', [True, False])
def test_terminal_order_cannot_be_reopened_even_with_existing_stock_case(automatic, status, already_open):
    db, order, _, _, body, post = automatic
    if already_open:
        assert post().status_code == 202
    order.current_status = status
    db.commit()
    response = post({**body, 'event_id': str(uuid4())})
    assert response.status_code == 409, response.text
    db.refresh(order)
    assert order.current_status == status


def test_stale_order_version_is_rejected_but_receipt_replay_is_idempotent(automatic):
    db, order, _, _, body, post = automatic
    original = order_version(order)
    accepted = post({**body, 'expected_order_version': original})
    assert accepted.status_code == 202, accepted.text
    order.current_status = 'handed_over'
    order.latest_operational_event_at += timedelta(seconds=1)
    db.commit()
    repeat = post({**body, 'expected_order_version': original})
    assert repeat.status_code == 202
    assert repeat.json()['id'] == accepted.json()['id']
    stale = post({**body, 'event_id': str(uuid4()), 'expected_order_version': original})
    assert stale.status_code == 409
    assert db.query(ResolutionCase).count() == 1


def test_source_fulfilment_or_payment_review_does_not_open_customer_stock_case(automatic):
    db, order, _, _, _, post = automatic
    order.is_actionable = False
    db.commit()
    assert post().status_code == 409
    assert db.query(ResolutionCase).count() == 0


def test_repeated_sku_with_different_paid_values_needs_exact_original_line(automatic):
    db, order, line, _, body, post = automatic
    db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref='different-price',
        product_ref=line.product_ref, sku=line.sku, product_name_snapshot='Other paid price',
        quantity_ordered=3, unit_price_amount=3000, line_total_amount=9000))
    db.commit()
    assert post().status_code == 409
    exact = post({**body, 'items': [{'sku': line.sku, 'missing_quantity': 2,
                                  'external_line_ref': 'different-price'}]})
    assert exact.status_code == 202, exact.text
    assert exact.json()['items'][0]['original_paid_amount'] == '6000.00'


def test_completed_customer_correction_does_not_open_a_second_case(automatic):
    db, order, _, _, body, post = automatic
    assert post().status_code == 202
    case = db.scalar(select(ResolutionCase))
    case.current_status = 'closed'
    case.decision_json = {'decision_hash': 'a' * 64}
    order.current_status = 'ready_to_pack'
    db.commit()
    assert post({**body, 'event_id': str(uuid4())}).status_code == 409
    assert db.query(ResolutionCase).count() == 1


def test_locked_intake_rechecks_handover_even_when_the_session_loaded_an_older_order(automatic):
    db, order, _, _, _, post = automatic
    assert order.current_status == 'ready_to_pack'
    db.execute(update(OrderOperation).where(OrderOperation.id == order.id).values(current_status='handed_over'),
               execution_options={'synchronize_session': False})
    assert order.current_status == 'ready_to_pack'  # Another writer's state is outside this identity map.
    assert post().status_code == 409
    db.refresh(order)
    assert order.current_status == 'handed_over'
    assert db.query(ResolutionCase).count() == 0


def test_intake_uses_current_line_demand_after_a_source_update(automatic):
    db, _, line, _, _, post = automatic
    db.execute(update(OrderOperationLine).where(OrderOperationLine.id == line.id)
        .values(quantity_ordered=1, line_total_amount=2000), execution_options={'synchronize_session': False})
    assert line.quantity_ordered == 5
    assert post().status_code == 422
    assert db.query(ResolutionCase).count() == 0


@pytest.mark.parametrize('outcome,price,refund,extra', [('refund', '2000.00', '4000.00', '0.00'),
    ('swap', '2000.00', '0.00', '0.00'), ('swap', '1500.00', '1000.00', '0.00')])
def test_automatically_opened_case_uses_existing_customer_finance_and_execution_flow(
        automatic, monkeypatch, outcome, price, refund, extra):
    from test_api_workflow import _login
    from test_stock_resolutions import fake_gateway, decide
    db, order, line, client, _, post = automatic
    # This is a Cart workflow contract check. Native execution is separately
    # covered by real Odoo tests and must not be inferred from this fake gateway.
    calls = fake_gateway(monkeypatch, price=price, posted=True)
    opened = post()
    assert opened.status_code == 202
    case = opened.json()
    chosen = decide(client, order, case, outcome, 'OTHER-PRODUCT' if outcome == 'swap' else None)
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()['decision']['refund_due'] == refund
    assert chosen.json()['decision']['additional_payment_due'] == extra
    assert chosen.json()['status'] == 'awaiting_finance'
    assert client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Customer agreed'}).status_code == 403
    _login(client, 'finance@buybetter.ng')
    client.post(f'/orders/{order.id}/stock-resolutions/approve', json={'note': 'Verified the approved correction'}).raise_for_status()
    applied = client.post(f'/orders/{order.id}/stock-resolutions/execute')
    assert applied.status_code == 200, applied.text
    assert client.post(f'/orders/{order.id}/stock-resolutions/execute').status_code == 200
    assert len(calls) == 1
    db.refresh(order)
    assert order.current_status == 'ready_to_pack'
    assert applied.json()['status'] == 'closed'
    actors = {event['actor'] for event in applied.json()['events']}
    assert {'ymir', 'cs@buybetter.ng', 'finance@buybetter.ng'} <= actors
