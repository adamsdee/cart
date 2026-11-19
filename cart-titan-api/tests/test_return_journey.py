from datetime import UTC, datetime, timedelta
from uuid import uuid4
import pytest
from sqlalchemy import select
from app.main import app
from app.models import FulfillmentEvent, FulfillmentRoute, HandoverRecord, ProviderAssignment
from app.repositories.operations import get_order_operation_context, list_contexts_for_operations
from app.services.order_financials import physical_outcome
from test_api_workflow import _build_session, _seed_foundation, _client_with_seed, _login


@pytest.fixture
def parcel():
    with _build_session() as db:
        order = _seed_foundation(db)
        order.current_status = 'in_progress'
        assignment = ProviderAssignment(order_operation_id=order.id, provider_code='fez', provider_mode='sheet_update', assignment_status='assigned', assigned_by='fixture', provider_reference='FIRST-WAYBILL', actual_delivery_cost_amount=2500)
        db.add(assignment)
        db.add(HandoverRecord(order_operation_id=order.id, handover_mode='provider_dispatch', handover_party_type='provider', handover_status='completed', handed_over_by='fixture'))
        db.commit()
        client = _client_with_seed(db); _login(client, 'ops@buybetter.ng')
        yield db, order, client, assignment
    app.dependency_overrides.clear()


def current(client, order):
    response = client.get(f'/orders/{order.id}/return-journey')
    assert response.status_code == 200, response.text
    return response.json()


def payload(client, order, action, **extra):
    state = current(client, order)
    return dict(request_id=str(uuid4()), expected_version=state['version'], expected_attempt=state['attempt'], action=action,
        reason='Customer agreed the next step', **extra)


def post(client, order, body):
    return client.post(f'/orders/{order.id}/return-journey', json=body)


def receive(client, order):
    assert post(client, order, payload(client, order, 'failed')).status_code == 200
    state = current(client, order)
    assert state['can_receive'] and not state['receipt']
    contents = [dict(line_id=row['id'], received=row['ordered'], damaged=0) for row in state['lines']]
    body = payload(client, order, 'receive', condition='intact', physically_received=True, location='Lekki warehouse', items=contents)
    response = post(client, order, body)
    assert response.status_code == 200, response.text
    return body


def test_full_return_redelivery_preserves_history_and_requires_new_checks(parcel, monkeypatch):
    db, order, client, first = parcel
    before = (order.order_total_amount, order.payment_state, order.is_actionable, order.odoo_sale_order_ref, order.placed_at)
    body = receive(client, order)
    assert post(client, order, body).json()['status'] == 'no_change'
    stale = payload(client, order, 'redeliver')
    decision = post(client, order, stale)
    assert decision.status_code == 200, decision.text
    assert decision.json()['attempt'] == 2
    db.refresh(order)
    assert order.current_status == 'ready_to_pack'
    assert before == (order.order_total_amount, order.payment_state, order.is_actionable, order.odoo_sale_order_ref, order.placed_at)
    context = get_order_operation_context(db, order.id)
    assert not context.assignments and not context.handovers and not context.quality_checks
    assert not list_contexts_for_operations(db, [order])[order.id].assignments
    assert physical_outcome(db, order) is None
    first_row = current(client, order)['assignments'][0]
    assert first_row['reference'] == 'FIRST-WAYBILL' and float(first_row['actual_cost']) == 2500 and not first_row['current']
    assert client.post(f'/deliveries/{order.id}/handover', json=dict(handover_mode='provider_dispatch', handover_party_type='provider', handover_party_ref='new')).status_code == 409
    assert post(client, order, stale).json()['status'] == 'no_change'
    assert post(client, order, {**stale, 'request_id':str(uuid4())}).status_code == 409
    # Late callbacks from the earlier carrier cannot alter the new journey.
    old_update = dict(provider_code='fez', provider_assignment_id=str(first.id), update_source_type='internal_manual', provider_status_code='delivered', mapped_internal_status='delivered')
    assert client.post(f'/deliveries/{order.id}/status-updates', json=old_update).status_code in {404,409}
    # Replaying an old receipt does not put the returned parcel into a later attempt.
    assert post(client, order, body).json()['status'] == 'no_change'
    assert not current(client, order)['receipt']
    # Older single-order screens cannot act on a newly prepared delivery attempt.
    assert client.post(f'/orders/{order.id}/mark-picked',json={}).status_code==409
    assert client.post(f'/orders/{order.id}/mark-picked',json={'expected_attempt':1}).status_code==409
    assert client.post(f'/orders/{order.id}/mark-picked',json={'expected_attempt':2}).status_code==200


@pytest.mark.parametrize('case', ['unknown', 'short', 'damaged'])
def test_unknown_short_damaged_need_review_and_follow_up_can_be_updated(parcel, case):
    db, order, client, _ = parcel
    assert post(client, order, payload(client, order, 'failed')).status_code == 200
    lines = current(client, order)['lines']
    items = None if case == 'unknown' else [dict(line_id=row['id'], received=0 if case == 'short' else row['ordered'], damaged=row['ordered'] if case == 'damaged' else 0) for row in lines]
    receipt = payload(client, order, 'receive', condition='damaged' if case == 'damaged' else 'intact', location='Warehouse', physically_received=True, items=items)
    assert post(client, order, receipt).status_code == 200
    assert post(client, order, payload(client, order, 'redeliver')).status_code == 409
    follow = post(client, order, payload(client, order, 'follow_up'))
    assert follow.status_code == 200, follow.text
    assert client.get(f'/orders/{order.id}/follow-up').json()['item']['next_action']
    # Changing physical counts later is allowed after opening a follow-up.
    counts = [dict(line_id=row['id'], received=row['ordered'], damaged=0) for row in lines]
    assert post(client, order, payload(client, order, 'contents', condition='intact', items=counts)).status_code == 200


def test_pickup_reuses_existing_route_and_requires_new_arrival(parcel):
    db, order, client, _ = parcel
    db.add(FulfillmentRoute(route_code='new_pickup', route_name='Store pickup', handover_mode='pickup', provider_fulfillment_method_code='store_pickup', pickup_readiness_policy='immediate'))
    old = datetime.now(UTC)-timedelta(days=1)
    db.add(FulfillmentEvent(order_operation_id=order.id, event_type='pickup_arrived_at_location', actor_type='user', actor_ref='fixture', occurred_at=old))
    db.commit()
    receive(client, order)
    body = payload(client, order, 'pickup', pickup_route_code='new_pickup', customer_confirmed=True)
    response = post(client, order, body)
    assert response.status_code == 200, response.text
    db.refresh(order)
    from app.services import operations as ops
    from app.repositories.operations import list_fulfillment_events
    route = db.get(FulfillmentRoute, order.route_code)
    assert ops._pickup_readiness_policy(order, route) == 'arrival_required'
    order.current_status='ready';db.commit()
    assert ops._pickup_availability_state(order, route, list_fulfillment_events(db,order.id)) == 'arrival_pending'
    assert client.post(f'/pickup-workspace/orders/{order.id}/collect',json={'expected_attempt':2}).status_code==409


def test_permissions_counts_and_financial_hold_are_preserved(parcel):
    db, order, client, _ = parcel
    assert post(client, order, payload(client, order, 'failed')).status_code == 200
    order.current_status='needs_resolution';order.is_actionable=False;db.commit()
    receive_body=payload(client, order, 'receive', physically_received=True, condition='intact', location='Warehouse')
    assert post(client, order, receive_body).status_code==200
    db.refresh(order)
    assert order.current_status=='needs_resolution' and order.is_actionable is False
    assert physical_outcome(db,order)=='returned_complete'
    assert post(client,order,payload(client,order,'redeliver')).status_code==409
    _login(client,'processor@buybetter.ng')
    assert post(client,order,payload(client,order,'contents',items=[])).status_code==403


def test_second_physical_return_and_new_qc_do_not_reuse_first_attempt(parcel):
    db,order,client,_=parcel
    db.add(FulfillmentEvent(order_operation_id=order.id,event_type='order_picked',actor_type='user',actor_ref='ops@buybetter.ng'))
    db.commit()
    receive(client,order)
    assert post(client,order,payload(client,order,'redeliver')).status_code==200
    # Earlier picking does not disqualify this person from independent QC now.
    from app.services.operations import _require_independent_qc_actor
    from app.services.token_auth import AuthContext
    auth=AuthContext(1,'ops@buybetter.ng','Ops',None,('head_ops',),frozenset({'qc.perform'}))
    _require_independent_qc_actor(db,context=get_order_operation_context(db,order.id),auth=auth)
    db.add(FulfillmentEvent(order_operation_id=order.id,event_type='order_picked',actor_type='user',actor_ref=auth.email))
    db.flush()
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        _require_independent_qc_actor(db,context=get_order_operation_context(db,order.id),auth=auth)
    second=ProviderAssignment(order_operation_id=order.id,provider_code='fez',provider_mode='sheet_update',assignment_status='assigned',assigned_by='fixture')
    db.add(second)
    db.add(HandoverRecord(order_operation_id=order.id,handover_mode='provider_dispatch',handover_party_type='provider',handover_status='completed',handed_over_by='fixture'))
    order.current_status='in_progress';db.commit()
    receive(client,order)
    assert len(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type=='returned_parcel_received')).all())==2
    assert current(client,order)['attempt']==2
    assert post(client,order,payload(client,order,'redeliver')).status_code==200
    assert current(client,order)['attempt']==3


def test_optional_unassigned_evidence_is_bound_to_opened_attempt(parcel):
    db,order,client,_=parcel
    receive(client,order)
    assert post(client,order,payload(client,order,'redeliver')).status_code==200
    assert not current(client,order)['assignments'][0]['current']
    url=f'/orders/{order.id}/delivery-details'
    stale=dict(request_id=str(uuid4()),expected_attempt='1',rider_name='Earlier rider')
    assert client.post(url,data=stale).status_code==409
    assert client.post(url,data={**stale,'expected_attempt':'2'}).status_code==200
    assert client.get(url).json()['items'][0]['current_attempt']


def test_source_replay_preserves_pickup_and_does_not_create_another_assignment():
    from test_fulfillment_choice_recovery import source
    from app.models import OrderOperation
    from app.services.ymir_ingest import ingest_ymir_normalized_order
    with _build_session() as db:
        data=source();oid,_=ingest_ymir_normalized_order(db,data)
        order=db.get(OrderOperation,oid)
        order.route_code='lekki_pickup';order.pickup_location_code='lekki_store';order.pickup_location_label='Lekki pickup'
        order.fulfillment_override=dict(kind='return_pickup');order.attempt_number=2;order.attempt_started_at=datetime.now(UTC)
        order.current_status='ready_to_pack';db.commit()
        before=(order.route_code,order.pickup_location_code,order.pickup_location_label,order.order_total_amount)
        data['payload']['provider_hint']='fez'
        ingest_ymir_normalized_order(db,data);db.refresh(order)
        assert before==(order.route_code,order.pickup_location_code,order.pickup_location_label,order.order_total_amount)
        assert not get_order_operation_context(db,oid).assignments
        assert order.attempt_number==2 and order.current_status=='ready_to_pack'


def test_refund_is_review_only_and_a_short_return_can_have_a_review_request(parcel):
    db,order,client,_=parcel
    receive(client,order)
    total=order.order_total_amount
    response=post(client,order,payload(client,order,'refund_request'))
    assert response.status_code==200,response.text
    case=client.get(f'/orders/{order.id}').json()['resolutions'][0]
    assert case['current_status']=='requested' and case['financial_effect_mode']=='refund_required'
    db.refresh(order)
    assert order.order_total_amount==total and order.current_status=='needs_resolution'


def test_concurrent_physical_receipt_records_once():
    import os
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.schemas.return_journey import ReturnJourneyRequest
    from app.services.return_journey import save
    from app.services.token_auth import AuthContext
    url=os.getenv('CT_TEST_POSTGRES_URL')
    if not url:pytest.skip('PostgreSQL return concurrency runs in the normal release gate')
    engine=create_engine(url);schema='ct_returns_'+uuid4().hex
    with engine.begin() as c:c.execute(text(f'CREATE SCHEMA {schema}'))
    isolated=engine.execution_options(schema_translate_map={None:schema})
    try:
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            order=_seed_foundation(db);order.current_status='returned'
            db.add(HandoverRecord(order_operation_id=order.id,handover_mode='provider_dispatch',handover_party_type='provider',handover_status='completed',handed_over_by='fixture'))
            db.commit();oid=order.id
            body=ReturnJourneyRequest(request_id=uuid4(),expected_version=order.latest_operational_event_at,expected_attempt=1,
                action='receive',physically_received=True,condition='intact',location='Warehouse',reason='Customer unavailable')
        auth=AuthContext(1,'ops@buybetter.ng','Ops',None,('head_ops',),frozenset({'provider_status.update'}))
        barrier=Barrier(2)
        def receive_once(_):
            with Session(isolated) as db:
                barrier.wait(timeout=10)
                return save(db,auth,oid,body)['status']
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(receive_once,range(2)))
        assert sorted(results)==['no_change','saved']
        with Session(isolated) as db:
            assert len(db.scalars(select(FulfillmentEvent).where(FulfillmentEvent.event_type=='returned_parcel_received')).all())==1
    finally:
        with engine.begin() as c:c.execute(text(f'DROP SCHEMA {schema} CASCADE'))
        engine.dispose()


def test_migration_adds_only_nullable_attempt_context_preserving_existing_order(tmp_path,monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import Session
    from app.models import OrderOperation
    url=f"sqlite:///{tmp_path/'returns-prior-head.db'}"
    monkeypatch.setenv('CART_TITAN_DATABASE_URL',url)
    config=Config('alembic.ini');config.set_main_option('sqlalchemy.url',url)
    command.upgrade(config,'20261119_0045')
    engine=create_engine(url)
    with Session(engine) as db:
        order=_seed_foundation(db);db.commit();oid=order.id;total=order.order_total_amount
    # Bootstrap creates current metadata; emulate the actual previous deployed schema.
    with engine.begin() as c:
        c.execute(text('ALTER TABLE order_operation DROP COLUMN attempt_started_at'))
        c.execute(text('ALTER TABLE order_operation DROP COLUMN fulfillment_override'))
    command.upgrade(config,'head')
    with Session(engine) as db:
        order=db.get(OrderOperation,oid)
        assert order.order_total_amount==total and order.attempt_number==1
        assert order.attempt_started_at is None and order.fulfillment_override is None
    assert {'attempt_started_at','fulfillment_override'} <= {col['name'] for col in inspect(engine).get_columns('order_operation')}
    engine.dispose()


@pytest.mark.parametrize('held_status',['needs_resolution','needs_reconciliation'])
def test_failed_tracking_and_physical_receipt_do_not_release_an_existing_hold(parcel,held_status):
    db,order,client,_=parcel
    order.current_status=held_status;order.is_actionable=False;db.commit()
    assert current(client,order)['can_report_failed']
    assert post(client,order,payload(client,order,'failed')).status_code==200
    db.refresh(order)
    assert order.current_status==held_status and not order.is_actionable
    assert current(client,order)['can_receive']
    body=payload(client,order,'receive',condition='intact',physically_received=True,location='Warehouse')
    assert post(client,order,body).status_code==200
    db.refresh(order)
    assert order.current_status==held_status and not order.is_actionable
    assert not current(client,order)['can_report_failed']


@pytest.mark.parametrize('choice',['redeliver','pickup'])
def test_existing_packing_bulk_dispatch_and_pickup_finish_new_attempt_without_optional_proof(parcel,monkeypatch,choice):
    from test_api_workflow import _mock_ymir_customer_comms
    from app.models import FulfillmentProof
    from app.services.operations import submit_provider_workspace_update
    from app.services.token_auth import AuthContext
    from fastapi import HTTPException
    db,order,client,first=parcel
    _mock_ymir_customer_comms(monkeypatch,db)
    before=(order.order_total_amount,order.checkout_delivery_charge_amount,order.odoo_sale_order_ref,order.payment_state)
    if choice=='pickup':
        db.add(FulfillmentRoute(route_code='return_pickup',route_name='Return pickup point',handover_mode='pickup',provider_fulfillment_method_code='store_pickup',pickup_readiness_policy='immediate'));db.commit()
    receive(client,order)
    extra=dict(pickup_route_code='return_pickup',customer_confirmed=True) if choice=='pickup' else {}
    response=post(client,order,payload(client,order,choice,**extra))
    assert response.status_code==200,response.text
    assert client.post(f'/orders/{order.id}/mark-picked',json={'expected_attempt':2}).status_code==200
    assert client.post(f'/orders/{order.id}/mark-ready',json={'expected_attempt':2}).status_code==409
    _login(client,'qc@buybetter.ng')
    response=client.post(f'/orders/{order.id}/mark-ready',json={'expected_attempt':2})
    assert response.status_code==200,response.text
    _login(client,'ops@buybetter.ng')
    def workflow(action,**extra):
        eligibility=client.post('/workflow/eligibility',json={'order_operation_ids':[str(order.id)]}).json()['items'][0]
        assert eligibility['actions'][action] is None,eligibility
        body=dict(request_id=str(uuid4()),expected_version=eligibility['version'],note='New return attempt',**extra)
        result=client.post(f'/workflow/{order.id}/actions/{action}',json=body)
        assert result.status_code==200,result.text
    if choice=='redeliver':
        workflow('assign',provider_code='fez',estimated_delivery_cost_amount='2500')
        workflow('handover',handover_reference='FEZ return dispatch')
        context=get_order_operation_context(db,order.id)
        assert context.assignments[0].id!=first.id and len(context.handovers)==1
        provider=AuthContext(77,'rider@example.invalid','Provider', 'fez', ('provider_user',),frozenset())
        for stale in [None,first.id]:
            with pytest.raises(HTTPException) as error:
                submit_provider_workspace_update(db,auth=provider,order_operation_id=order.id,
                    provider_status_code='delivered',delivery_fee_amount=None,note=None,expected_assignment_id=stale)
            assert error.value.status_code==409
        workflow('delivered')
    else:
        lookup=client.get('/pickup-workspace/orders/lookup',params={'order_reference':order.external_order_ref})
        assert lookup.status_code==409
        workflow('pickup_arrival')
        lookup=client.get('/pickup-workspace/orders/lookup',params={'order_reference':order.external_order_ref})
        assert lookup.status_code==200,lookup.text
        assert lookup.json()['attempt_number']==2 and lookup.json()['pickup_availability_state']=='available'
        assert client.post(f'/pickup-workspace/orders/{order.id}/collect',json={'expected_attempt':1}).status_code==409
        response=client.post(f'/pickup-workspace/orders/{order.id}/collect',json={'expected_attempt':2,'note':'Customer collection confirmed'})
        assert response.status_code==200,response.text
    db.refresh(order)
    assert order.current_status==('delivered' if choice=='redeliver' else 'pickup_completed')
    assert before==(order.order_total_amount,order.checkout_delivery_charge_amount,order.odoo_sale_order_ref,order.payment_state)
    assert not db.scalars(select(FulfillmentProof)).all()
    assert db.get(ProviderAssignment,first.id).provider_reference=='FIRST-WAYBILL'
