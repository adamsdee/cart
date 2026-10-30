from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from app.db.session import build_engine, build_session_factory
from app.models import Base, Provider, ProviderAssignment
from app.repositories.operations import get_order_operation_context
from app.services.operations import ClassifiedOperation, _build_queue_item
from app.services.ymir_ingest import ingest_ymir_normalized_order

@pytest.fixture
def db():
    engine=build_engine('sqlite+pysqlite:///:memory:')
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as session:
        for code,name in [('abc','ABC Logistics'),('fez','FEZ Delivery'),('future_courier','Future Courier')]:
            session.add(Provider(provider_code=code,provider_name=name,provider_mode='manual_update',
                service_codes=['extended'],coverage_codes=['interstate'],fulfillment_method_codes=['provider_delivery'],
                approval_status='approved',approval_required=False,is_active=True))
        session.commit()
        yield session
    engine.dispose()

def envelope(provider='abc', *, quote_only=False):
    return {'channel_code':'ECOM','source_system':'woocommerce','external_id':'543283','payload':{
        'external_order_id':'543283','occurred_at':'2026-10-14T04:51:08Z','fulfillment_mode':'delivery',
        'service_level_code':'extended','coverage_code':'interstate','state_code':'DE',
        'delivery_area_code':'de_standard_delivery','checkout_delivery_charge_amount':6500,
        'customer':{'name':'Test buyer'},'line_items':[{'sku':'TEST','quantity':1,'unit_price':10000}],
        **({'quote_snapshot':{'option':{'mode':'delivery','provider_hint':provider}}} if quote_only else {'provider_hint':provider})}}

@pytest.mark.parametrize('provider,name',[('abc','ABC Logistics'),('fez','FEZ Delivery'),('future_courier','Future Courier')])
@pytest.mark.parametrize('quote_only',[False,True])
def test_checkout_selection_is_assigned_and_visible_in_queue(db,provider,name,quote_only):
    data=envelope(provider,quote_only=quote_only)
    order_id,_=ingest_ymir_normalized_order(db,data)
    ingest_ymir_normalized_order(db,data)
    assignments=list(db.scalars(select(ProviderAssignment)))
    assert len(assignments)==1
    assert assignments[0].provider_code==provider
    assert assignments[0].assigned_by=='woo_checkout'
    context=get_order_operation_context(db,order_id)
    item=_build_queue_item(db,context,ClassifiedOperation('needs_printing',None)).model_dump()
    assert item['latest_provider_code']==provider
    assert item['latest_provider_name']==name
    assert context.operation.current_status=='needs_printing'


def test_checkout_does_not_replace_staff_assignment(db):
    order_id,_=ingest_ymir_normalized_order(db,envelope('abc'))
    db.add(ProviderAssignment(order_operation_id=order_id,provider_code='fez',provider_mode='manual_update',
        assignment_status='assigned',assigned_by='staff@example.test',assigned_at=datetime.now(UTC)))
    db.commit()
    ingest_ymir_normalized_order(db,envelope('future_courier',quote_only=True))
    context=get_order_operation_context(db,order_id)
    assert len(context.assignments)==2
    assert context.assignments[0].provider_code=='fez'


def test_unknown_checkout_partner_does_not_create_fake_assignment(db):
    ingest_ymir_normalized_order(db,envelope('unknown_courier',quote_only=True))
    assert not list(db.scalars(select(ProviderAssignment)))
