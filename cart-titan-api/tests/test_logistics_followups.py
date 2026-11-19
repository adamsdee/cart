import json
from datetime import UTC,datetime,timedelta
from uuid import uuid4
from sqlalchemy import select
from app.models import AuthUser,FulfillmentEvent
from app.models.logistics_followups import LogisticsFollowUp
from test_api_workflow import _build_session,_seed_foundation,_client_with_seed,_login


def test_owner_date_transfer_resolution_and_replay_keep_order_unchanged():
    with _build_session() as db:
        order = _seed_foundation(db);db.commit()
        client=_client_with_seed(db);_login(client,'dispatch@buybetter.ng')
        url=f'/orders/{order.id}/follow-up'
        owner=db.scalar(select(AuthUser).where(AuthUser.email=='tracker@buybetter.ng'))
        milestone=order.latest_operational_event_at
        due=(datetime.now(UTC)-timedelta(hours=1)).isoformat()
        payload=dict(request_id=str(uuid4()),expected_revision=0,owner_user_id=owner.id,next_action='Call the rider',follow_up_at=due)
        first=client.post(url,json=payload)
        assert first.status_code==200,first.text
        assert first.json()['item']['overdue']
        assert client.post(url,json=payload).json()['status']=='no_change'
        assert client.get('/logistics-follow-ups?filter=overdue').json()['total']==1
        assert client.get('/logistics-follow-ups?filter=mine').json()['total']==0
        _login(client,'tracker@buybetter.ng')
        assert client.get('/logistics-follow-ups?filter=mine').json()['total']==1
        update={**payload,'request_id':str(uuid4()),'expected_revision':1,'owner_user_id':None,'follow_up_at':None}
        assert client.post(url,json=update).json()['item']['revision']==2
        assert client.get('/logistics-follow-ups?filter=unassigned').json()['total']==1
        assert client.get('/logistics-follow-ups?filter=overdue').json()['total']==0
        stale=client.post(url,json={**payload,'request_id':str(uuid4())})
        assert stale.status_code==409
        resolve={**update,'request_id':str(uuid4()),'expected_revision':2,'state':'resolved'}
        assert client.post(url,json=resolve).json()['item']['state']=='resolved'
        # An older network retry must not transfer the current responsibility back.
        assert client.post(url,json=payload).status_code==409
        _login(client,'dispatch@buybetter.ng')
        assert client.post(url,json=payload).json()['status']=='no_change'
        current=client.get(url).json()
        assert current['item']['state']=='resolved' and current['item']['owner_user_id'] is None
        assert len(current['history'])==3
        assert current['history'][-1]['change']['after']['owner_name']==owner.name
        assert client.get('/logistics-follow-ups?filter=all').json()['total']==0
        assert client.get('/logistics-follow-ups?filter=resolved').json()['total']==1
        db.refresh(order)
        assert order.current_status=='needs_printing' and order.latest_operational_event_at==milestone
        assert len(db.scalars(select(FulfillmentEvent)).all())==3


def test_invalid_owners_dates_and_permissions_are_guarded():
    with _build_session() as db:
        order=_seed_foundation(db);db.commit();client=_client_with_seed(db)
        url=f'/orders/{order.id}/follow-up'
        payload=dict(request_id=str(uuid4()),expected_revision=0,next_action='Contact customer')
        _login(client,'processor@buybetter.ng')
        assert client.get(url).json()['can_manage'] is False
        assert client.post(url,json=payload).status_code==403
        _login(client,'dispatch@buybetter.ng')
        finance=db.scalar(select(AuthUser).where(AuthUser.email=='finance@buybetter.ng'))
        assert client.post(url,json={**payload,'owner_user_id':finance.id}).status_code==422
        assert client.post(url,json={**payload,'follow_up_at':'2026-11-19T14:00:00'}).status_code==422
        assert client.post(url,json={**payload,'next_action':'   '}).status_code==422
        assert client.post(url,json={**payload,'state':'resolved'}).status_code==409
        assert client.post(url,json={**payload,'owner_user_id':-1}).status_code==422
        assert client.get('/logistics-follow-ups?filter=pretend').status_code==422
        assert db.get(LogisticsFollowUp,order.id) is None
        candidates=client.get('/logistics-follow-ups/owners').json()['items']
        assert finance.id not in {item['id'] for item in candidates}
        assert {'name','email','id'}==set(candidates[0])


def test_inactive_owner_can_be_reassigned_or_existing_followup_resolved():
    with _build_session() as db:
        order=_seed_foundation(db);db.commit();client=_client_with_seed(db);_login(client,'dispatch@buybetter.ng')
        owner=db.scalar(select(AuthUser).where(AuthUser.email=='tracker@buybetter.ng'))
        url=f'/orders/{order.id}/follow-up'
        payload=dict(request_id=str(uuid4()),expected_revision=0,owner_user_id=owner.id,next_action='Call the rider')
        assert client.post(url,json=payload).status_code==200
        owner.is_active=False;db.commit()
        assert client.get(url).json()['item']['owner_active'] is False
        assert client.post(url,json={**payload,'request_id':str(uuid4()),'expected_revision':1}).status_code==422
        assert client.post(url,json={**payload,'request_id':str(uuid4()),'expected_revision':1,'state':'resolved'}).status_code==200


def test_postgres_competing_followup_requests_are_serialized():
    import os
    import pytest
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine,text
    from sqlalchemy.orm import Session
    from app.models import Base
    from app.services.logistics_followups import save
    from app.services.token_auth import AuthContext
    from app.api.routes.logistics_followups import FollowUpRequest
    from fastapi import HTTPException
    url=os.getenv('CT_TEST_POSTGRES_URL')
    if not url:pytest.skip('PostgreSQL follow-up concurrency runs in the normal release gate')
    engine=create_engine(url);schema='ct_followup_'+uuid4().hex
    with engine.begin() as c:c.execute(text(f'CREATE SCHEMA {schema}'))
    isolated=engine.execution_options(schema_translate_map={None:schema})
    try:
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            order=_seed_foundation(db);db.commit();oid=order.id
        auth=AuthContext(1,'dispatch@buybetter.ng','Dispatch',None,('logistics_coordinator',),frozenset({'provider.assign'}))
        barrier=Barrier(2)
        def attempt(request_id):
            with Session(isolated) as db:
                barrier.wait(timeout=10)
                try:return save(db,auth,oid,FollowUpRequest(request_id=request_id,expected_revision=0,next_action='Contact the rider'))['status']
                except HTTPException as e:db.rollback();return str(e.status_code)
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(attempt,[uuid4(),uuid4()]))
        assert sorted(results)==['409','saved']
        with Session(isolated) as db:
            assert db.get(LogisticsFollowUp,oid).revision==1
            assert len(db.scalars(select(FulfillmentEvent)).all())==1
    finally:
        with engine.begin() as c:c.execute(text(f'DROP SCHEMA {schema} CASCADE'))
        engine.dispose()


def test_unowned_exceptions_remain_visible_without_inventing_a_saved_followup():
    with _build_session() as db:
        order=_seed_foundation(db);order.current_status='delivery_exception';db.commit()
        client=_client_with_seed(db);_login(client,'dispatch@buybetter.ng')
        result=client.get('/logistics-follow-ups?filter=unassigned').json()
        assert result['total']==1 and result['items'][0]['follow_up_recorded'] is False
        assert result['items'][0]['next_action'] is None
        assert db.get(LogisticsFollowUp,order.id) is None
        assert not db.scalars(select(FulfillmentEvent)).all()
        url=f'/orders/{order.id}/follow-up'
        assert client.post(url,json=dict(request_id=str(uuid4()),expected_revision=0,next_action='Call rider')).status_code==200
        assert client.post(url,json=dict(request_id=str(uuid4()),expected_revision=1,next_action='Call rider',state='resolved')).status_code==200
        result=client.get('/logistics-follow-ups?filter=unassigned').json()
        assert result['total']==1 and result['items'][0]['follow_up_recorded'] is False
        assert client.get(url).json()['item']['state']=='resolved'
        assert client.get('/logistics-follow-ups?filter=resolved').json()['total']==1


def test_followup_migration_from_previous_head_preserves_existing_order(tmp_path,monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine,inspect,text
    from sqlalchemy.orm import Session
    db_path=tmp_path/'prior-head.db';url=f'sqlite:///{db_path}'
    monkeypatch.setenv('CART_TITAN_DATABASE_URL',url)
    config=Config('alembic.ini');config.set_main_option('sqlalchemy.url',url)
    command.upgrade(config,'20261029_0044')
    engine=create_engine(url)
    # Initial bootstrap uses current metadata; remove only the new empty table
    # to represent a real database still on the preceding deployed schema.
    with engine.begin() as c:c.execute(text('DROP TABLE logistics_follow_up'))
    with Session(engine) as db:
        order=_seed_foundation(db);db.commit();oid=order.id;total=order.order_total_amount
    command.upgrade(config,'head')
    with Session(engine) as db:
        from app.models import OrderOperation
        assert db.get(OrderOperation,oid).order_total_amount==total
        assert db.get(LogisticsFollowUp,oid) is None
    inspector=inspect(engine)
    assert {'ix_logistics_follow_up_state_due','ix_logistics_follow_up_owner_user_id'} <= {row['name'] for row in inspector.get_indexes('logistics_follow_up')}
    engine.dispose()
