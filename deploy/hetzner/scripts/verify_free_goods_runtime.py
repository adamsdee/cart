"""Verify approval/replay behavior in the deployed image without live writes."""
from copy import deepcopy
from decimal import Decimal
import socket

from app.db.session import build_engine, build_session_factory
from app.models import Base, OrderOperation, OrderOperationLine
from app.services import ymir_ingest
from app.services.operations import approve_zero_value_exception, create_print_batch_for_orders
from app.services.token_auth import AuthContext

# No live database or external service is available to this isolated fixture.
socket.socket.connect = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Network disabled"))
ymir_ingest._attempt_auto_source_reconciliation = lambda *args, **kwargs: None
engine = build_engine("sqlite+pysqlite:///:memory:")
Base.metadata.create_all(engine)
auth = AuthContext(user_id=0, email="fixture@example.invalid", name="Fixture", provider_code=None, role_codes=("head_ops",), permissions=frozenset({"zero_value_exception.approve", "order.print"}))
source = {"source_system": "woocommerce", "channel_code": "ECOM", "external_id": "runtime-gift", "payload": {
    "external_order_id": "runtime-gift", "payment_state": "cleared", "route_code": "abuja_fez_locker_pickup", "locker_location_code": "abuja_apo_ap_locker", "fulfillment_method_code": "locker_pickup", "service_level_code": "locker", "currency_code": "NGN",
    "total": "2637.50", "commercial_charges": {"shipping": "2500.00", "fees": "137.50", "tax": "0.00"},
    "line_items": [{"id": "1", "sku": "FIXTURE", "name": "Free fixture", "quantity": 1, "unit_price": 0}],
}}
with build_session_factory(engine)() as db:
    order_id, _ = ymir_ingest.ingest_ymir_normalized_order(db, source)
    order = db.get(OrderOperation, order_id)
    assert order.current_status == "needs_reconciliation" and not order.is_actionable
    approve_zero_value_exception(db, auth=auth, order_operation_id=order_id, reason_code="goodwill", note="Isolated runtime fixture")
    create_print_batch_for_orders(db, auth=auth, order_operation_ids=[order_id])
    ymir_ingest.ingest_ymir_normalized_order(db, deepcopy(source))
    assert order.approved_zero_value_exception and order.current_status == "ready_to_pack"
    assert order.order_total_amount == Decimal("2637.50")
    assert db.query(OrderOperationLine).one().line_total_amount == 0
    revoked = deepcopy(source)
    revoked["payload"]["payment_state"] = "pending"
    ymir_ingest.ingest_ymir_normalized_order(db, revoked)
    assert not order.approved_zero_value_exception and not order.is_actionable
print("ok: deployed free-goods approval/printing/replay/revocation; isolated database; no external requests")
