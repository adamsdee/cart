from copy import deepcopy
from decimal import Decimal

import pytest

from app.main import app
from app.models import FulfillmentEvent, OrderOperation, OrderOperationLine
from app.services.ymir_ingest import ingest_ymir_normalized_order
from test_fez_locker_submission import _build_session, _client, _seed_auth, _login


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr("app.services.ymir_ingest._attempt_auto_source_reconciliation", lambda *a, **kw: None)
    with _build_session() as db:
        _seed_auth(db)
        client = _client(db)
        _login(client)
        try:
            yield db, client
        finally:
            app.dependency_overrides.clear()


def source():
    return {"channel_code": "ECOM", "external_id": "woo_order:gift", "source_system": "woocommerce", "payload": {
        "external_order_id": "gift", "source_order_status": "processing", "payment_state": "cleared", "currency_code": "NGN",
        "route_code": "abuja_fez_locker_pickup", "locker_location_code": "abuja_apo_ap_locker", "fulfillment_method_code": "locker_pickup", "service_level_code": "locker",
        "total": "2637.50", "checkout_delivery_charge_amount": "2500.00",
        "commercial_charges": {"shipping": "2500.00", "fees": "137.50", "tax": "0.00"},
        "line_items": [{"id": "1", "sku": "GIFT", "product_ref": "woo:fixture", "quantity": 1, "unit_price": 0, "name": "Free fixture"}],
    }}


def approve(client, order_id):
    return client.post(f"/orders/{order_id}/zero-value-exception/approve", json={"reason_code": "goodwill", "note": "Reviewed promotion with paid delivery and fees"})


def test_paid_delivery_free_goods_approval_print_and_unchanged_replay(setup):
    db, client = setup
    data = source()
    order_id, _ = ingest_ymir_normalized_order(db, data)
    op = db.get(OrderOperation, order_id)
    assert op.current_status == "needs_reconciliation" and not op.is_actionable
    response = approve(client, order_id)
    assert response.status_code == 200, response.text
    assert response.json()["is_actionable"]
    assert op.order_total_amount == Decimal("2637.50")
    assert db.query(OrderOperationLine).filter_by(order_operation_id=order_id).one().line_total_amount == 0
    ingest_ymir_normalized_order(db, deepcopy(data))
    assert op.approved_zero_value_exception and op.current_status == "needs_printing" and op.is_actionable
    printed = client.post("/orders/print-batches", json={"order_operation_ids": [str(order_id)]})
    assert printed.status_code == 200, printed.text
    assert op.current_status == "ready_to_pack"
    ingest_ymir_normalized_order(db, deepcopy(data))
    assert op.current_status == "ready_to_pack", "Unchanged replay cannot reset workflow progress"
    assert db.query(FulfillmentEvent).filter_by(order_operation_id=order_id, event_type="zero_value_exception_approved").count() == 1


@pytest.mark.parametrize("change", [
    {"payment_state": "pending"}, {"commercial_charges": None},
    {"commercial_charges": {"shipping": "2500", "fees": "0", "tax": "0"}},
    {"commercial_charges": {"shipping": "2500", "fees": "-1", "tax": "138.50"}},
    {"total": "-1"}, {"line_items": []},
    {"line_items": [{"sku": "BAD", "quantity": 0, "unit_price": 0}]},
    {"line_items": [{"sku": "BAD", "quantity": 1, "unit_price": -1}]},
])
def test_invalid_or_unpaid_free_goods_cannot_be_approved(setup, change):
    db, client = setup
    data = source()
    data["payload"].update(change)
    order_id, _ = ingest_ymir_normalized_order(db, data)
    response = approve(client, order_id)
    assert response.status_code == 409, response.text
    assert not db.get(OrderOperation, order_id).approved_zero_value_exception


@pytest.mark.parametrize("change", [
    {"payment_state": "pending"}, {"total": "3000"},
    {"line_items": [{"id": "1", "sku": "DIFFERENT", "product_ref": "woo:other", "quantity": 1, "unit_price": 0}]},
    {"line_items": [{"id": "1", "sku": "GIFT", "product_ref": "woo:fixture", "quantity": 2, "unit_price": 0}]},
])
def test_material_change_revokes_approval_and_blocks_printing(setup, change):
    db, client = setup
    data = source()
    order_id, _ = ingest_ymir_normalized_order(db, data)
    assert approve(client, order_id).status_code == 200
    data["payload"].update(change)
    ingest_ymir_normalized_order(db, data)
    op = db.get(OrderOperation, order_id)
    assert not op.approved_zero_value_exception and not op.is_actionable
    assert op.current_status == "needs_reconciliation"
    assert client.post("/orders/print-batches", json={"order_operation_ids": [str(order_id)]}).status_code == 409


def test_business_hold_is_not_released_by_approval(setup):
    db, client = setup
    order_id, _ = ingest_ymir_normalized_order(db, source())
    db.get(OrderOperation, order_id).current_status = "finance_review"
    db.commit()
    assert approve(client, order_id).status_code == 409
    assert db.get(OrderOperation, order_id).current_status == "finance_review"


@pytest.mark.parametrize("action,current_status", [("mark-picked", "ready_to_pack"), ("mark-ready", "picked")])
def test_changed_item_cannot_pass_normal_packing_or_qc(setup, action, current_status):
    db, client = setup
    order_id, _ = ingest_ymir_normalized_order(db, source())
    assert approve(client, order_id).status_code == 200
    op = db.get(OrderOperation, order_id)
    op.current_status = current_status
    db.query(OrderOperationLine).filter_by(order_operation_id=order_id).one().quantity_ordered = 2
    db.commit()
    result = client.post(f"/orders/{order_id}/{action}", json={"note": "Packing fixture", "qc_note": "QC fixture"})
    assert result.status_code == 409
    assert "approval no longer matches" in result.text
    assert op.current_status == current_status


def test_detail_exposes_verified_charges_for_reviewer(setup):
    db, client = setup
    order_id, _ = ingest_ymir_normalized_order(db, source())
    response = client.get(f"/orders/{order_id}")
    assert response.status_code == 200
    assert response.json()["source_charge_breakdown"] == {"shipping": "2500.00", "fees": "137.50", "tax": "0.00"}


@pytest.mark.parametrize("change", [{"total": "3000"}, {"currency_code": "USD"}, {"payment_state": "pending"}, {"commercial_charges": None}, {"line_items": []}])
def test_partial_material_update_invalidates_approval(setup, change):
    db, client = setup
    data = source()
    order_id, _ = ingest_ymir_normalized_order(db, data)
    assert approve(client, order_id).status_code == 200
    data["payload"] = {"external_order_id": "gift", **change}
    ingest_ymir_normalized_order(db, data)
    op = db.get(OrderOperation, order_id)
    assert not op.approved_zero_value_exception and not op.is_actionable
    assert op.current_status == "needs_reconciliation"


def test_unchanged_partial_payment_update_keeps_approval(setup):
    db, client = setup
    data = source()
    order_id, _ = ingest_ymir_normalized_order(db, data)
    assert approve(client, order_id).status_code == 200
    data["payload"] = {"external_order_id": "gift", "payment_state": "cleared"}
    ingest_ymir_normalized_order(db, data)
    op = db.get(OrderOperation, order_id)
    assert op.approved_zero_value_exception and op.is_actionable
    assert op.current_status == "needs_printing"


@pytest.mark.parametrize("missing", ["payment_state", "unit_price"])
def test_missing_source_evidence_is_not_an_approval(setup, missing):
    db, client = setup
    data = source()
    if missing == "payment_state":
        del data["payload"][missing]
    else:
        del data["payload"]["line_items"][0][missing]
    order_id, _ = ingest_ymir_normalized_order(db, data)
    assert approve(client, order_id).status_code == 409
    assert not db.get(OrderOperation, order_id).approved_zero_value_exception
