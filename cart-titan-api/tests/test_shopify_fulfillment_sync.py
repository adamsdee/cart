from datetime import UTC,datetime,timedelta
from uuid import uuid4
import httpx
import pytest
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.config import RuntimeSettings
from app.models import FulfillmentRoute,OrderOperation,FulfillmentEvent
from app.models.operations import OrderOperationLine,ShopifyFulfillmentSync
from app.services import shopify_fulfillment_sync as sync
from test_notification_handoff import engine


@pytest.fixture
def parcel(engine):
    with Session(engine) as db:
        db.add(FulfillmentRoute(route_code='pickup',route_name='Pickup',handover_mode='pickup'))
        db.flush()
        op=OrderOperation(external_order_ref='10',storefront_code='shopify',channel_code='WHOLESALE',route_code='pickup',
            current_status='ready',payment_state='cleared',customer_name_snapshot='Fixture',currency_code='NGN',order_total_amount=6000)
        db.add(op);db.flush()
        db.add(OrderOperationLine(order_operation_id=op.id,external_line_ref='11',sku='SKU1',product_name_snapshot='Fixture',quantity_ordered=6,unit_price_amount=1000,line_total_amount=6000))
        db.commit();return op.id


@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    monkeypatch.setattr(sync,'get_settings',lambda:RuntimeSettings(shopify_fulfillment_sync_enabled=True,
        ymir_admin_base_url='https://ymir.invalid',ymir_api_token='fixture'))


def event(db,oid,kind='handover_recorded',target='in_progress'):
    op=db.get(OrderOperation,oid);op.current_status=target
    row=FulfillmentEvent(order_operation_id=oid,event_type=kind,from_status='ready',to_status=target,actor_type='user',actor_ref='fixture')
    db.add(row);db.flush();sync.enqueue_milestone(db,op,row);return row


def due(db,oid):
    db.get(ShopifyFulfillmentSync,oid).next_attempt_at=datetime.now(UTC)-timedelta(seconds=1);db.commit()


def test_only_physical_milestones_enqueue_and_rollback_with_the_floor_action(engine,parcel):
    with Session(engine) as db:
        event(db,parcel,'status_overridden','in_progress')
        assert db.get(ShopifyFulfillmentSync,parcel) is None
        event(db,parcel);db.rollback()
        assert db.get(ShopifyFulfillmentSync,parcel) is None
        assert db.get(OrderOperation,parcel).current_status=='ready'
        event(db,parcel);db.commit()
        assert db.get(ShopifyFulfillmentSync,parcel).target_status=='shipped'


def test_dispatch_snapshot_survives_source_edits_and_delivery_cannot_regress(engine,parcel):
    with Session(engine) as db:
        event(db,parcel);db.commit()
        row=db.get(ShopifyFulfillmentSync,parcel)
        first=row.payload_json.copy()
        db.scalar(select(OrderOperationLine)).quantity_ordered=5
        db.get(OrderOperation,parcel).order_total_amount=5000
        event(db,parcel,'provider_status_updated','delivered');db.commit()
        assert row.payload_json['expected_lines']==first['expected_lines']
        assert row.payload_json['expected_total']==first['expected_total']
        assert row.target_status=='completed' and row.payload_json['event_id']!=first['event_id']
        event(db,parcel);db.commit()
        assert row.target_status=='completed'


def test_lost_response_retries_same_snapshot_without_another_physical_event(engine,parcel,monkeypatch):
    calls=[]
    def post(url,**kwargs):
        assert url.endswith('/internal/orders/shopify_order:10/fulfillment')
        calls.append(kwargs['json'])
        if len(calls)==1:raise httpx.ReadTimeout('lost after source acceptance')
        return httpx.Response(200,json={'status':'updated'})
    monkeypatch.setattr(sync.httpx,'post',post)
    with Session(engine) as db:
        event(db,parcel);db.commit()
        assert sync.deliver_pending_milestones(db)==0
        assert db.get(ShopifyFulfillmentSync,parcel).status=='retrying'
        due(db,parcel)
        assert sync.deliver_pending_milestones(db)==1
        assert db.get(ShopifyFulfillmentSync,parcel).status=='updated'
        assert db.get(OrderOperation,parcel).current_status=='in_progress'
        assert db.scalar(select(func.count()).select_from(FulfillmentEvent))==1
    assert calls[0]==calls[1] and calls[0]['expected_lines']==[{'line_id':'11','quantity':6}]


def test_queued_source_command_is_not_misreported_as_a_native_acknowledgement(engine,parcel,monkeypatch):
    monkeypatch.setattr(sync.httpx,'post',lambda *a,**k:httpx.Response(200,json={'status':'queued'}))
    with Session(engine) as db:
        event(db,parcel);db.commit()
        assert sync.deliver_pending_milestones(db)==0
        assert db.get(ShopifyFulfillmentSync,parcel).status=='retrying'


@pytest.mark.parametrize('response_status',[409,422])
def test_source_conflict_preserves_floor_work_and_requires_review(engine,parcel,monkeypatch,response_status):
    monkeypatch.setattr(sync.httpx,'post',lambda *a,**k:httpx.Response(response_status))
    with Session(engine) as db:
        event(db,parcel);db.commit();sync.deliver_pending_milestones(db)
        row=db.get(ShopifyFulfillmentSync,parcel)
        assert row.status=='needs_attention'
        assert db.get(OrderOperation,parcel).current_status=='in_progress'
        sync.retry_sync(db,parcel)
        assert row.status=='pending'


def test_disabled_environment_retains_intent_without_network(engine,parcel,monkeypatch):
    monkeypatch.setattr(sync,'get_settings',lambda:RuntimeSettings())
    monkeypatch.setattr(sync.httpx,'post',lambda *a,**k:pytest.fail('No staging storefront write'))
    with Session(engine) as db:
        event(db,parcel);db.commit()
        assert sync.deliver_pending_milestones(db)==0
        assert db.get(ShopifyFulfillmentSync,parcel).status=='pending'


def test_returned_parcel_does_not_send_a_stale_dispatch(engine,parcel,monkeypatch):
    monkeypatch.setattr(sync.httpx,'post',lambda *a,**k:pytest.fail('No source shipment after physical return'))
    with Session(engine) as db:
        event(db,parcel);db.get(OrderOperation,parcel).current_status='returned_complete';db.commit()
        sync.deliver_pending_milestones(db)
        assert db.get(ShopifyFulfillmentSync,parcel).status=='needs_attention'


def test_missing_line_proof_is_visible_without_rolling_back_physical_work(engine,parcel):
    with Session(engine) as db:
        db.scalar(select(OrderOperationLine)).external_line_ref=None
        event(db,parcel);db.commit()
        row=db.get(ShopifyFulfillmentSync,parcel)
        assert row.status=='needs_attention' and row.payload_json['expected_lines']==[]
        assert db.get(OrderOperation,parcel).current_status=='in_progress'


def test_stale_dispatch_ack_cannot_overwrite_new_delivery_or_hold_floor_locks(engine,parcel,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    started,release=Event(),Event()
    def slow(*a,**k):
        started.set();assert release.wait(10)
        return httpx.Response(200,json={'status':'updated'})
    monkeypatch.setattr(sync.httpx,'post',slow)
    with Session(engine) as db:event(db,parcel);db.commit()
    def send():
        with Session(engine) as db:return sync.deliver_pending_milestones(db)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future=executor.submit(send)
        assert started.wait(10)
        with Session(engine) as db:
            event(db,parcel,'provider_status_updated','delivered');db.commit()
        release.set();assert future.result(timeout=10)==0
    with Session(engine) as db:
        row=db.get(ShopifyFulfillmentSync,parcel)
        assert row.target_status=='completed' and row.status=='pending'
        assert row.payload_json['expected_lines']==[{'line_id':'11','quantity':6}]


def test_a_conflicting_storefront_reference_cannot_send_a_shopify_milestone_to_woo(engine,parcel,monkeypatch):
    monkeypatch.setattr(sync.httpx,'post',lambda *a,**k:pytest.fail('No cross-storefront fulfillment'))
    with Session(engine) as db:
        event(db,parcel)
        db.get(OrderOperation,parcel).external_order_ref='woo_order:10'
        db.commit();sync.deliver_pending_milestones(db)
        assert db.get(ShopifyFulfillmentSync,parcel).status=='needs_attention'
