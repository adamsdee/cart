"""Checkout corrections survive both Woo ingest and normalized-source replay."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.api.routes.ingest import router
from app.models import FulfillmentEvent, FulfillmentRoute, OrderOperation, OrderOperationLine, Provider, ProviderAssignment, ProviderOrderSubmission
from app.models.operations import NotificationHandoff, QualityCheck
from app.services.ymir_ingest import ingest_ymir_normalized_order, YmirOrderIngestValidationError
from test_fez_locker_submission import _build_session


def source(context="order_ingest_paid"):
    return {"external_id": "woo_order:543285-fixture", "source_system": "woocommerce", "channel_code": "ECOM", "payload": {
        "external_order_id": "543285-fixture", "source_ingest_context": context,
        "source_order_status": "processing", "occurred_at": "2026-10-19T10:00:00Z",
        "payment_state": "cleared", "is_actionable": True, "currency_code": "NGN",
        "total": "66847.42", "checkout_delivery_charge_amount": "6500.00",
        "route_code": "standard_delivery", "fulfillment_method_code": "provider_delivery",
        "fulfillment_mode": "delivery", "service_level_code": "extended", "provider_hint": "abc",
        "pickup_location_code": None, "pickup_location_label": None,
        "locker_location_code": None, "locker_location_label": None,
        "quote_snapshot": {"option": {"mode": "delivery", "provider_hint": "abc", "service_level_code": "extended"}},
        "shipping_address": {"address_1": "Fixture Abuja destination", "address_2": "", "city": "Abuja", "state": "FC", "country": "NG"},
        "line_items": [{"id": "1", "sku": "FIXTURE", "quantity": 1, "unit_price": "59261.00"}],
    }}


@pytest.fixture
def seeded(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Location correction must not make an outbound request")
    monkeypatch.setattr("httpx.post", forbidden)
    monkeypatch.setattr("httpx.get", forbidden)
    with _build_session() as db:
        db.add(Provider(provider_code="abc", provider_name="ABC", provider_mode="manual_update", approval_status="approved", integration_enabled=True))
        db.add(FulfillmentRoute(route_code="lekki_pickup", route_name="Lekki Store Pickup", handover_mode="pickup", provider_fulfillment_method_code="store_pickup"))
        db.commit()
        oid, _ = ingest_ymir_normalized_order(db, source())
        op = db.get(OrderOperation, oid)
        op.current_status = "ready"
        db.add(QualityCheck(order_operation_id=oid, qc_result="passed", checked_by="fixture"))
        db.add(FulfillmentEvent(order_operation_id=oid, event_type="qc_passed", from_status="picked", to_status="ready", actor_type="staff", actor_ref="fixture"))
        db.commit()
        yield db, op


def unchanged_facts(db, op):
    assert op.current_status == "ready" and op.payment_state == "cleared" and op.is_actionable
    assert op.order_total_amount == Decimal("66847.42")
    assert op.checkout_delivery_charge_amount == Decimal("6500.00")
    assert [(x.sku, x.quantity_ordered, x.line_total_amount) for x in db.query(OrderOperationLine).all()] == [("FIXTURE", 1, Decimal("59261.00"))]
    assert db.query(QualityCheck).count() == 1
    assert db.query(ProviderAssignment).one().provider_code == "abc"
    assert db.query(ProviderOrderSubmission).count() == db.query(NotificationHandoff).count() == 0
    assert db.query(FulfillmentEvent).filter_by(event_type="qc_passed").count() == 1


@pytest.mark.parametrize("context", ["order_ingest_paid", "order_ingest_completed", "ymir_normalized"])
def test_verified_delivery_correction_clears_stale_fields_and_preserves_ready_order(seeded, context):
    db, op = seeded
    op.route_code = "lekki_pickup"
    op.pickup_location_code = "lekki_store"
    op.pickup_location_label = "Lekki Store Pickup"
    op.delivery_address_line_2 = "Old store address line"
    db.commit()
    data = source(context)
    for _ in range(2):
        ingest_ymir_normalized_order(db, deepcopy(data))
        assert op.route_code == "standard_delivery"
        assert op.pickup_location_code is None and op.pickup_location_label is None
        assert op.delivery_address_line_2 is None
        assert op.delivery_address_line_1 == "Fixture Abuja destination"
        unchanged_facts(db, op)


def test_partial_update_omitting_location_fields_does_not_erase_them(seeded):
    db, op = seeded
    op.route_code = "lekki_pickup"
    op.pickup_location_code = "lekki_store"
    op.pickup_location_label = "Lekki Store Pickup"
    op.delivery_address_line_2 = "Retain this line"
    db.commit()
    data = source()
    for key in ["route_code", "fulfillment_method_code", "fulfillment_mode", "pickup_location_code", "pickup_location_label", "locker_location_code", "locker_location_label", "shipping_address", "quote_snapshot"]:
        data["payload"].pop(key)
    ingest_ymir_normalized_order(db, data)
    assert op.route_code == "lekki_pickup" and op.pickup_location_code == "lekki_store"
    assert op.delivery_address_line_2 == "Retain this line"
    unchanged_facts(db, op)


@pytest.mark.parametrize("context", ["order_ingest_paid", "order_ingest_completed", "ymir_normalized"])
def test_older_contradictory_route_cannot_undo_verified_checkout(seeded, context):
    db, op = seeded
    data = source(context)
    data["payload"].update(occurred_at="2026-10-16T10:00:00Z", route_code="lekki_pickup", fulfillment_mode="store_pickup", fulfillment_method_code="store_pickup", pickup_location_code="lekki_store", pickup_location_label="Lekki Store Pickup")
    before_events = db.query(FulfillmentEvent).count()
    with pytest.raises(YmirOrderIngestValidationError, match="fulfillment"):
        ingest_ymir_normalized_order(db, data)
    assert op.route_code == "standard_delivery" and op.pickup_location_code is None
    assert db.query(FulfillmentEvent).count() == before_events
    unchanged_facts(db, op)


def test_first_ingest_cannot_create_wrong_route_from_conflicting_checkout():
    with _build_session() as db:
        data = source()
        data["payload"].update(route_code="lekki_pickup", fulfillment_mode="store_pickup", fulfillment_method_code="store_pickup", pickup_location_code="lekki_store")
        with pytest.raises(YmirOrderIngestValidationError, match="fulfillment"):
            ingest_ymir_normalized_order(db, data)
        assert db.query(OrderOperation).count() == 0


@pytest.mark.parametrize("bad_field", ["route_code", "fulfillment_method_code", "fulfillment_mode"])
def test_individual_route_method_or_mode_conflict_is_rejected_before_mutation(seeded, bad_field):
    db, op = seeded
    data = source()
    data["payload"][bad_field] = "lekki_pickup" if bad_field == "route_code" else "store_pickup"
    with pytest.raises(YmirOrderIngestValidationError, match="fulfillment"):
        ingest_ymir_normalized_order(db, data)
    assert op.route_code == "standard_delivery"
    unchanged_facts(db, op)


@pytest.mark.parametrize("empty_value", [None, ""])
def test_quote_only_delivery_clears_explicit_empty_address_fields(seeded, empty_value):
    db, op = seeded
    op.pickup_location_code = "lekki_store"
    op.pickup_location_label = "Lekki Store Pickup"
    op.delivery_address_line_2 = "Old line"
    op.delivery_postcode = "Old postcode"
    db.commit()
    data = source()
    data["payload"].pop("fulfillment_mode")
    data["payload"]["shipping_address"].update(address_2=empty_value, postcode=empty_value)
    original = deepcopy(data)
    ingest_ymir_normalized_order(db, data)
    assert data == original
    assert op.pickup_location_code is None and op.pickup_location_label is None
    assert op.delivery_address_line_2 is None and op.delivery_postcode is None
    unchanged_facts(db, op)


def test_omitted_optional_address_fields_survive_complete_delivery_update(seeded):
    db, op = seeded
    op.delivery_address_line_2 = "Keep this line"
    op.delivery_postcode = "Keep this postcode"
    db.commit()
    data = source()
    data["payload"]["shipping_address"].pop("address_2")
    ingest_ymir_normalized_order(db, data)
    assert op.delivery_address_line_2 == "Keep this line" and op.delivery_postcode == "Keep this postcode"
    unchanged_facts(db, op)


def test_http_ingest_rejects_conflict_and_accepts_corrected_retry(seeded, monkeypatch):
    db, op = seeded
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr("app.api.routes.ingest.get_settings", lambda: SimpleNamespace(ymir_ingest_secret="fixture-secret"))
    data = source()
    data["occurred_at"] = data["payload"]["occurred_at"]
    bad = deepcopy(data)
    bad["payload"].update(route_code="lekki_pickup", fulfillment_mode="store_pickup", fulfillment_method_code="store_pickup")
    with TestClient(app) as client:
        response = client.post("/ingest/ymir/orders", json=bad, headers={"X-Cart-Titan-Ingest-Secret": "fixture-secret"})
        assert response.status_code == 422 and "fulfillment" in response.json()["detail"]
        assert op.route_code == "standard_delivery"
        unchanged_facts(db, op)
        response = client.post("/ingest/ymir/orders", json=data, headers={"X-Cart-Titan-Ingest-Secret": "fixture-secret"})
        assert response.status_code == 202 and response.json()["status"] == "existing"
        unchanged_facts(db, op)


def test_new_explicitly_flagged_checkout_conflict_remains_visible_for_review():
    with _build_session() as db:
        data = source()
        data["payload"].update(
            route_code="abuja_fez_locker_pickup", fulfillment_mode="locker_pickup",
            fulfillment_method_code="locker_pickup", locker_location_code="abuja_apo_ap_locker",
            service_level_code="locker", provider_hint="fez",
            fulfillment_mapping_issue="Saved fulfillment mode conflicts with the locker selection.",
        )
        oid, created = ingest_ymir_normalized_order(db, data)
        op = db.get(OrderOperation, oid)
        assert created and op.current_status == "needs_reconciliation" and not op.is_actionable
        assert "fulfillment_mapping_requires_review" in op.reconciliation_block_reasons
        assert db.query(ProviderOrderSubmission).count() == db.query(NotificationHandoff).count() == 0


def test_flagged_conflict_cannot_overwrite_an_existing_ready_order(seeded):
    db, op = seeded
    data = source()
    data["payload"].update(route_code="lekki_pickup", fulfillment_mode="store_pickup", fulfillment_method_code="store_pickup", fulfillment_mapping_issue="Conflicting saved choices require review")
    with pytest.raises(YmirOrderIngestValidationError, match="fulfillment"):
        ingest_ymir_normalized_order(db, data)
    assert op.route_code == "standard_delivery"
    unchanged_facts(db, op)
