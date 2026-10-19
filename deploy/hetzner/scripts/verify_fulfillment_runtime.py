"""Exercise checkout correction in the deployed image, using only an isolated DB."""
from copy import deepcopy
from decimal import Decimal
import socket

from app.db.session import build_engine, build_session_factory
from app.models import Base, FulfillmentRoute, OrderOperation, OrderOperationLine, ProviderOrderSubmission
from app.models.operations import NotificationHandoff
from app.services import ymir_ingest

socket.socket.connect = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Network disabled"))
ymir_ingest._attempt_auto_source_reconciliation = lambda *args, **kwargs: None
engine = build_engine("sqlite+pysqlite:///:memory:")
Base.metadata.create_all(engine)
source = {"source_system": "woocommerce", "channel_code": "ECOM", "external_id": "runtime-delivery", "payload": {
    "external_order_id": "runtime-delivery", "payment_state": "cleared", "is_actionable": True,
    "route_code": "standard_delivery", "fulfillment_method_code": "provider_delivery", "fulfillment_mode": "delivery",
    "service_level_code": "extended", "currency_code": "NGN", "total": "66847.42", "checkout_delivery_charge_amount": "6500.00",
    "pickup_location_code": None, "pickup_location_label": None,
    "quote_snapshot": {"option": {"mode": "delivery", "service_level_code": "extended"}},
    "shipping_address": {"address_1": "Fixture destination", "address_2": "", "state": "FC", "country": "NG"},
    "line_items": [{"id": "1", "sku": "FIXTURE", "name": "Fixture", "quantity": 1, "unit_price": "59261.00"}],
}}
with build_session_factory(engine)() as db:
    oid, _ = ymir_ingest.ingest_ymir_normalized_order(db, source)
    order = db.get(OrderOperation, oid)
    db.add(FulfillmentRoute(route_code="lekki_pickup", route_name="Lekki Store Pickup", handover_mode="pickup", provider_fulfillment_method_code="store_pickup"))
    db.flush()
    order.current_status = "ready"
    order.route_code = "lekki_pickup"
    order.pickup_location_code = "lekki_store"
    order.pickup_location_label = "Lekki Store Pickup"
    order.delivery_address_line_2 = "Old store address"
    db.commit()
    for _ in range(2):
        ymir_ingest.ingest_ymir_normalized_order(db, deepcopy(source))
        assert order.route_code == "standard_delivery"
        assert order.pickup_location_code is None and order.pickup_location_label is None
        assert order.delivery_address_line_2 is None
    bad = deepcopy(source)
    bad["payload"].update(route_code="lekki_pickup", fulfillment_mode="store_pickup", fulfillment_method_code="store_pickup")
    try:
        ymir_ingest.ingest_ymir_normalized_order(db, bad)
    except ymir_ingest.YmirOrderIngestValidationError:
        pass
    else:
        raise AssertionError("Contradictory replay was accepted")
    assert order.route_code == "standard_delivery" and order.current_status == "ready"
    assert order.is_actionable and order.payment_state == "cleared"
    assert order.order_total_amount == Decimal("66847.42") and order.checkout_delivery_charge_amount == Decimal("6500.00")
    assert db.query(OrderOperationLine).one().line_total_amount == Decimal("59261.00")
    assert db.query(ProviderOrderSubmission).count() == db.query(NotificationHandoff).count() == 0
print("ok: deployed checkout correction/replay preserves Ready/payment/items; isolated database; no external requests")
