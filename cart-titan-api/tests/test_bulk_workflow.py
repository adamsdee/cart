from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models import FulfillmentEvent, FulfillmentRoute
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


@pytest.mark.parametrize('case', ['unassigned', 'pickup', 'held'])
def test_single_handover_rejects_ineligible_orders(case, monkeypatch):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: None)
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        if case == 'pickup':
            db.add(FulfillmentRoute(route_code='pickup', route_name='Pickup', handover_mode='pickup', provider_fulfillment_method_code='store_pickup'))
            order.route_code = 'pickup'
        if case == 'held':
            order.is_actionable = False
            order.payment_state = 'pending'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'dispatch@buybetter.ng')
        response = client.post(f'/deliveries/{order.id}/handover', json={
            'handover_mode': 'provider_dispatch', 'handover_party_type': 'provider', 'handover_party_ref': 'provider',
        })
        assert response.status_code == 409, response.text
        db.refresh(order)
        assert order.current_status == 'ready'
        assert not db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'handover_recorded')).all()


def test_bulk_pick_persists_and_same_request_replays_without_duplicate_event():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready_to_pack'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'processor@buybetter.ng')
        eligibility = client.post('/workflow/eligibility', json={'order_operation_ids': [str(order.id)]})
        assert eligibility.status_code == 200, eligibility.text
        item = eligibility.json()['items'][0]
        assert item['actions']['picked'] is None
        request_id = str(uuid4())
        payload = {'request_id': request_id, 'expected_version': item['version'], 'note': 'Picked together'}
        url = f'/workflow/{order.id}/actions/picked'
        first = client.post(url, json=payload)
        assert first.status_code == 200, first.text
        assert first.json()['outcome'] == 'updated'
        assert client.post(url, json=payload).json()['outcome'] == 'no_change'
        assert client.get(f'/workflow/{order.id}/requests/{request_id}').json()['outcome'] == 'updated'
        db.refresh(order)
        assert order.current_status == 'picked'
        assert len(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'order_picked')).all()) == 1


def _eligibility(client, order):
    response = client.post('/workflow/eligibility', json={'order_operation_ids': [str(order.id)]})
    assert response.status_code == 200, response.text
    return response.json()['items'][0]


def _act(client, order, action, **values):
    item = _eligibility(client, order)
    return client.post(f'/workflow/{order.id}/actions/{action}', json={
        'request_id': str(uuid4()), 'expected_version': item['version'], **values,
    })


def test_delivery_assignment_handover_completion_and_repeat(monkeypatch):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: None)
    monkeypatch.setattr('app.services.operations.request_order_feedback_notification', lambda *a, **kw: None)
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        item = _eligibility(client, order)
        assert item['actions']['handover'] == 'Assign a provider first'
        assert [p['code'] for p in item['providers']] == ['fez']
        assert _act(client, order, 'assign', provider_code='island_only').status_code == 409
        assert _act(client, order, 'assign', provider_code='fez').status_code == 200
        assert _act(client, order, 'assign', provider_code='fez').status_code == 409
        assert _act(client, order, 'delivered', note='Proof').status_code == 409
        assert _act(client, order, 'handover', handover_reference='FEZ driver 001').status_code == 200
        assert _act(client, order, 'handover', handover_reference='FEZ driver 001').status_code == 409
        assert _act(client, order, 'delivered', note='Recipient signed', actual_delivery_cost_amount='1200').status_code == 200
        assert _act(client, order, 'delivered', note='Recipient signed').status_code == 409
        db.refresh(order)
        assert order.current_status == 'delivered'


def test_stale_snapshot_and_permission_denial_do_not_mutate():
    from datetime import UTC, datetime
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready_to_pack'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'processor@buybetter.ng')
        snapshot = _eligibility(client, order)
        order.latest_operational_event_at = datetime.now(UTC)
        db.commit()
        stale = client.post(f'/workflow/{order.id}/actions/picked', json={'request_id': str(uuid4()), 'expected_version': snapshot['version']})
        assert stale.status_code == 409
        forbidden = _act(client, order, 'handover', handover_reference='FEZ')
        assert forbidden.status_code == 403
        db.refresh(order)
        assert order.current_status == 'ready_to_pack'


def test_qc_eligibility_rejects_picker_and_allows_independent_actor():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready_to_pack'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'lead@buybetter.ng')
        assert _act(client, order, 'picked').status_code == 200
        assert 'did not print or pick' in _eligibility(client, order)['actions']['ready']
        assert _act(client, order, 'ready').status_code == 409
        _login(client, 'qc@buybetter.ng')
        assert _eligibility(client, order)['actions']['ready'] is None
        assert _act(client, order, 'rework', note='').status_code == 422
        assert _act(client, order, 'ready', note='Checked contents').status_code == 200


@pytest.mark.parametrize('policy,route_code,method,step', [
    ('arrival_required', 'pickup_surulere_store', 'store_pickup', 'pickup_arrival'),
    ('deposit_required', 'local_locker_pickup', 'locker_pickup', 'locker_deposit'),
])
def test_pickup_progression_requires_readiness_and_per_order_proof(policy, route_code, method, step, monkeypatch):
    monkeypatch.setattr('app.services.operations._emit_fulfillment_notification_to_ymir', lambda **kw: None)
    monkeypatch.setattr('app.services.operations.request_order_feedback_notification', lambda *a, **kw: None)
    with _build_session() as db:
        order = _seed_foundation(db)
        db.add(FulfillmentRoute(route_code=route_code, route_name='Test pickup', handover_mode='pickup', provider_fulfillment_method_code=method, pickup_readiness_policy=policy))
        order.route_code = route_code
        order.current_status = 'ready'
        db.commit()
        client = _client_with_seed(db)
        _login(client, 'ops@buybetter.ng')
        assert _act(client, order, 'pickup_complete', pickup_recipient='Customer', pickup_accepted=True).status_code == 409
        assert _act(client, order, step).status_code == 200
        assert _act(client, order, step).status_code == 409
        notification = _act(client, order, 'pickup_ready')
        assert notification.status_code == 200, notification.text
        assert _act(client, order, 'pickup_complete').status_code == 422
        assert _act(client, order, 'pickup_complete', pickup_recipient='Ada Buyer', pickup_accepted=True).status_code == 200
        event = db.scalar(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'pickup_completed'))
        assert 'Picked up by Ada Buyer' in event.note
        assert 'Pickup confirmation accepted by recipient' in event.note


def test_receipt_is_atomic_with_operation_and_owned_by_actor(monkeypatch):
    from app.services import bulk_workflow
    from app.services.token_auth import AuthContext
    from app.schemas.bulk_workflow import ActionRequest
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'ready_to_pack'
        db.commit()
        auth = AuthContext(1, 'processor@buybetter.ng', 'Processor', None, (), frozenset({'order.pack.mark'}))
        request = ActionRequest(request_id=uuid4(), expected_version=order.latest_operational_event_at)
        original_add = db.add
        def fail_receipt(row, *args, **kwargs):
            if isinstance(row, FulfillmentEvent) and row.event_type == bulk_workflow.RECEIPT_EVENT:
                raise RuntimeError('simulated persistence failure')
            return original_add(row, *args, **kwargs)
        monkeypatch.setattr(db, 'add', fail_receipt)
        with pytest.raises(RuntimeError):
            bulk_workflow.execute(db, auth, order.id, 'picked', request)
        db.rollback()
        db.refresh(order)
        assert order.current_status == 'ready_to_pack'
        assert not db.scalars(select(FulfillmentEvent)).all()


def test_postgres_competing_pick_requests_are_serialized():
    import os
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.schemas.bulk_workflow import ActionRequest
    from app.services.bulk_workflow import execute
    from app.services.token_auth import AuthContext
    from fastapi import HTTPException
    url = os.getenv('CT_TEST_POSTGRES_URL')
    if not url:
        pytest.skip('Set CT_TEST_POSTGRES_URL to run real PostgreSQL concurrency coverage')
    engine = create_engine(url)
    schema = 'ct_bulk_' + uuid4().hex
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA {schema}'))
    isolated = engine.execution_options(schema_translate_map={None: schema})
    try:
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            order = _seed_foundation(db)
            order.current_status = 'ready_to_pack'
            db.commit()
            oid, version = order.id, order.latest_operational_event_at
        barrier = Barrier(2)
        auth = AuthContext(1, 'processor@buybetter.ng', 'Processor', None, (), frozenset({'order.pack.mark'}))
        def attempt(request_id):
            with Session(isolated) as db:
                barrier.wait(timeout=10)
                try:
                    return execute(db, auth, oid, 'picked', ActionRequest(request_id=request_id, expected_version=version))['outcome']
                except HTTPException as exc:
                    db.rollback()
                    return exc.status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [uuid4(), uuid4()]))
        assert sorted(map(str, results)) == ['409', 'updated']
        with Session(isolated) as db:
            assert len(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type == 'order_picked')).all()) == 1
        # Concurrent replays of one request share one durable receipt.
        with Session(isolated) as db:
            order = db.get(__import__('app.models', fromlist=['OrderOperation']).OrderOperation, oid)
            order.current_status = 'ready_to_pack'
            db.commit()
            version = order.latest_operational_event_at
        same_id = uuid4()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [same_id, same_id]))
        assert sorted(results) == ['no_change', 'updated']
    finally:
        with engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA {schema} CASCADE'))
        engine.dispose()


def test_queue_exposes_print_history_for_bulk_reprint():
    with _build_session() as db:
        order = _seed_foundation(db)
        client = _client_with_seed(db)
        _login(client, 'processor@buybetter.ng')
        assert client.post('/orders/print-batches', json={'order_operation_ids': [str(order.id)]}).status_code == 200
        queue = client.get('/orders?bucket=ready_to_pack').json()
        assert queue['items'][0]['print_batch_count'] == 1
