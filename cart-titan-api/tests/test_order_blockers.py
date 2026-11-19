from sqlalchemy import select
from app.models import FulfillmentEvent, PrintBatch
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


def test_unexplained_hold_does_not_invent_payment_or_case_and_read_is_safe():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'needs_resolution'
        order.payment_state = 'cleared'
        order.is_actionable = True
        db.commit()
        before = order.latest_operational_event_at
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        response = client.get(f'/orders/{order.id}/blockers')
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['payment_state'] == 'cleared'
        assert [r['code'] for r in data['blockers']] == ['unexplained_hold']
        assert not data['actions']['print']['allowed']
        assert 'Operational hold' in data['actions']['handover']['reason']
        assert db.scalars(select(PrintBatch)).all() == []
        assert db.scalars(select(FulfillmentEvent)).all() == []
        db.refresh(order)
        assert order.current_status == 'needs_resolution' and order.latest_operational_event_at == before


def test_multiple_holds_are_independent_and_dated():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'needs_reconciliation'
        order.payment_state = 'pending'
        order.is_actionable = False
        order.reconciliation_block_reasons = ['missing_line_items', 'zero_order_total']
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        response = client.get(f'/orders/{order.id}/blockers')
        assert response.status_code == 200, response.text
        data = response.json()
        assert {r['code'] for r in data['blockers']} == {'payment', 'source'}
        assert all(r['recorded_at'] and r['owner'] and r['next_action'] for r in data['blockers'])


def test_detail_print_explanation_is_actual_print_guard():
    with _build_session() as db:
        order = _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        detail = client.get(f'/orders/{order.id}').json()
        assert detail['print_block_reason'] is None
        from app.models import OrderOperationLine
        for line in db.scalars(select(OrderOperationLine)):
            line.line_total_amount = 0
        db.commit()
        detail = client.get(f'/orders/{order.id}').json()
        assert 'positive line total' in detail['print_block_reason']
        response = client.post('/orders/print-batches', json={'order_operation_ids': [str(order.id)]})
        assert response.status_code == 409, response.text
        assert response.json()['detail'] == detail['print_block_reason']
        assert not db.scalars(select(PrintBatch)).all()


def test_role_restrictions_are_not_business_holds():
    with _build_session() as db:
        order = _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, 'dispatch@buybetter.ng')
        response = client.get(f'/orders/{order.id}/blockers')
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['blockers'] == []
        assert data['actions']['print']['reason'] == 'Your role does not allow printing.'
        assert data['actions']['picked']['reason'] == 'Your role does not allow this action.'
