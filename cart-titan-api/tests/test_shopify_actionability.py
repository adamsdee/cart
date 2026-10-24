from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, OrderOperation


@pytest.fixture
def ingest():
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as db:
        def override_db():
            yield db
        app.dependency_overrides[get_db] = override_db
        try:
            yield TestClient(app), db
        finally:
            app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def envelope(*, actionable, status="fulfilled", source="shopify"):
    return {
        "source_system": source, "channel_code": "SHOPIFY_WHOLESALE" if source == "shopify" else "WOO_ECOM",
        "external_id": "18964536721641", "canonical_ref": "shopify_order:18964536721641",
        "payload": {
            "external_order_id": "18964536721641", "payment_state": "cleared", "is_actionable": actionable,
            "source_fulfillment_status": status, "source_modified_at": "2026-10-24T00:00:00Z",
            "customer": {"name": "Wholesale Buyer", "email": "buyer@example.test"},
            "checkout_delivery_charge_amount": 0, "total": 6000, "currency_code": "NGN",
            "line_items": [{"product_ref": "product.product:1109", "sku": "SOURCE-1109",
                            "name": "Cleanser", "quantity": 6, "unit_price": 1000}],
        },
    }


@pytest.mark.parametrize("status", ["fulfilled", "partially_fulfilled", "unfulfilled"])
def test_verified_payment_does_not_override_an_explicit_shopify_packing_hold(ingest, status):
    client, db = ingest
    message = envelope(actionable=False, status=status)
    if status == "unfulfilled":
        message["payload"]["integration_hold_reason"] = "awaiting_odoo_order_link"
    response = client.post("/ingest/ymir/orders", json=message)
    assert response.status_code == 202, response.text
    order = db.query(OrderOperation).one()
    assert order.payment_state == "cleared"
    assert order.is_actionable is False


@pytest.mark.parametrize("edited", [False, True])
def test_a_later_shopify_fulfillment_holds_the_existing_order_even_when_lines_change(ingest, edited):
    client, db = ingest
    message = envelope(actionable=True, status="unfulfilled")
    first = client.post("/ingest/ymir/orders", json=message)
    assert first.status_code == 202
    order = db.query(OrderOperation).one()
    assert order.is_actionable is True
    update = deepcopy(message)
    update["payload"].update(is_actionable=False, source_fulfillment_status="fulfilled")
    if edited:
        update["payload"]["line_items"][0]["quantity"] = 12
        update["payload"]["total"] = 12000
    second = client.post("/ingest/ymir/orders", json=update)
    assert second.status_code == 202, second.text
    db.refresh(order)
    assert second.json()["order_operation_id"] == first.json()["order_operation_id"]
    assert db.query(OrderOperation).count() == 1
    assert order.payment_state == "cleared"
    assert order.is_actionable is False


def test_a_current_shopify_source_can_release_its_hold_after_the_order_is_ready(ingest):
    client, db = ingest
    message = envelope(actionable=False, status="unfulfilled")
    assert client.post("/ingest/ymir/orders", json=message).status_code == 202
    message["payload"]["is_actionable"] = True
    assert client.post("/ingest/ymir/orders", json=message).status_code == 202
    order = db.query(OrderOperation).one()
    assert order.payment_state == "cleared"
    assert order.is_actionable is True


def test_existing_woo_cleared_payment_behavior_is_preserved(ingest):
    client, db = ingest
    response = client.post("/ingest/ymir/orders", json=envelope(actionable=False, source="woocommerce"))
    assert response.status_code == 202
    order = db.query(OrderOperation).one()
    assert order.payment_state == "cleared"
    assert order.is_actionable is True
