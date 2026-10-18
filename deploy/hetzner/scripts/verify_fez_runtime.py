"""Exercise the deployed API image using only an in-memory DB and fake FEZ."""
import httpx
from sqlalchemy import select

from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.models import Base, Provider, FulfillmentRoute, FulfillmentLogicRule, OrderOperation, OrderOperationLine, ProviderOrderSubmission
from app.services import fez_locker

engine = build_engine("sqlite+pysqlite:///:memory:")
Base.metadata.create_all(engine)
fez_locker.get_settings = lambda: RuntimeSettings(fez_auto_submit_enabled=True, fez_api_base_url="https://fez-fixture.invalid", fez_user_id="fixture", fez_password="fixture", fez_secret_key="fixture", fez_sender_name="Fixture", fez_sender_address="Fixture", fez_sender_phone="08000000000")
creates = []
def post(url, **kwargs):
    assert url.startswith("https://fez-fixture.invalid/")
    if url.endswith("/user/authenticate"):
        return httpx.Response(200, json={"status": "Success", "authDetails": {"authToken": "fixture"}})
    creates.append(kwargs["json"])
    raise httpx.ReadTimeout("Synthetic lost response")
httpx.post = post
httpx.get = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Unexpected GET"))
with build_session_factory(engine)() as db:
    db.add(Provider(provider_code="fez", provider_name="Fixture", provider_mode="api"))
    db.add(FulfillmentRoute(route_code="abuja_fez_locker_pickup", route_name="Fixture", handover_mode="pickup"))
    db.flush()
    db.add(FulfillmentLogicRule(rule_name="Fixture", area_label="Fixture", scope_type="pickup_point", store_code="uby", provider_code="fez", fulfillment_method_code="locker_pickup", pickup_location_code="abuja_apo_ap_locker", provider_location_id="2100016566", approval_status="approved", is_active=True))
    order = OrderOperation(external_order_ref="RUNTIME-FIXTURE", storefront_code="woocommerce", channel_code="ECOM", route_code="abuja_fez_locker_pickup", pickup_location_code="abuja_apo_ap_locker", current_status="ready", payment_state="cleared", is_actionable=True, customer_name_snapshot="Fixture", currency_code="NGN", order_total_amount=1000)
    db.add(order)
    db.flush()
    db.add(OrderOperationLine(order_operation_id=order.id, external_line_ref="1", product_ref="fixture", sku="FIXTURE", product_name_snapshot="Fixture", quantity_ordered=1, unit_price_amount=1000, line_total_amount=1000))
    db.commit()
    fez_locker.auto_submit_fez_locker_order(db, operation=order, actor_ref="isolated-runtime-check")
    assert creates == []
    db.commit()
    fez_locker.deliver_pending_fez_bookings(db)
    assert db.scalar(select(ProviderOrderSubmission)).submission_status == "unknown"
    fez_locker.submit_fez_locker_order(db, order_operation_id=order.id, actor_ref="isolated-runtime-check")
    fez_locker.deliver_pending_fez_bookings(db)
    assert len(creates) == 1
print("ok: deployed FEZ intent/timeout/replay checks; isolated database; no external requests")
