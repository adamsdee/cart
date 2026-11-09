from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, DeliveryArea, FulfillmentEvent, FulfillmentRoute, OrderOperation, OrderOperationLine, PaymentTransactionSnapshot, Provider, ProviderAssignment
from app.services.auth_bootstrap import bootstrap_auth
from app.services.source_reconciliation import SourceReconciliationResult


def test_ymir_normalized_order_ingest_is_idempotent_and_creates_queue_row() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433736",
        "canonical_ref": "woo_order:433736",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433736",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "extended",
            "coverage_code": "lagos_mainland",
            "delivery_area_code": "yaba",
            "state_code": "LA",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 2.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    first = client.post("/ingest/ymir/orders", json=payload)
    second = client.post("/ingest/ymir/orders", json=payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["status"] == "created"
    assert second.json()["status"] == "existing"
    assert second.json()["order_operation_id"] == first.json()["order_operation_id"]
    operation = session.query(OrderOperation).one()
    assert operation.service_level_code == "extended"
    assert operation.coverage_code == "lagos_mainland"
    assert operation.delivery_area_code == "yaba"
    assert operation.state_code == "LA"
    assert operation.same_day_policy_version_used is None

    app.dependency_overrides.clear()


def test_ymir_ingest_resolves_state_and_coverage_from_delivery_area() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    session.add(
        DeliveryArea(
            store_code="woocommerce",
            delivery_area_code="lekki",
            state_code="LA",
            city_label="Lekki",
            zone_group_code="lagos_island",
        )
    )
    session.commit()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433737",
        "canonical_ref": "woo_order:433737",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433737",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "delivery_area_code": "lekki",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.delivery_area_code == "lekki"
    assert operation.state_code == "LA"
    assert operation.coverage_code == "lagos_island"

    app.dependency_overrides.clear()


def test_ymir_ingest_preserves_lagos_geography_despite_pricing_group_and_stale_source_metadata() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    session.add(
        DeliveryArea(
            store_code="woocommerce",
            delivery_area_code="agungi",
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
        )
    )
    session.commit()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433741",
        "canonical_ref": "woo_order:433741",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433741",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "delivery_area_code": "agungi",
            "checkout_delivery_charge_amount": 3000.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "433741").one()
    assert operation.delivery_area_code == "agungi"
    assert operation.state_code == "LA"
    assert operation.coverage_code == "lagos_island"

    # Later source events may retain the old checkout metadata and omit the
    # area. Resolve against the saved area rather than reintroducing the error.
    payload["payload"]["coverage_code"] = "interstate"
    payload["payload"].pop("delivery_area_code")
    operation.coverage_code = "interstate"
    session.commit()
    replay = client.post("/ingest/ymir/orders", json=payload)
    assert replay.status_code == 202, replay.text
    session.refresh(operation)
    assert operation.delivery_area_code == "agungi"
    assert operation.coverage_code == "lagos_island"

    app.dependency_overrides.clear()


def test_ymir_ingest_can_create_store_pickup_route_from_payload() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433738",
        "canonical_ref": "woo_order:433738",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433738",
            "occurred_at": "2026-07-09T10:30:00",
            "route_code": "pickup_lekki_store",
            "route_name": "Lekki Store Pickup",
            "fulfillment_method_code": "store_pickup",
            "service_level_code": "pickup",
            "pickup_location_code": "lekki_store",
            "pickup_location_label": "Lekki store",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.route_code == "pickup_lekki_store"
    assert operation.service_level_code == "pickup"
    assert operation.delivery_area_code is None
    assert operation.state_code is None
    assert operation.coverage_code is None
    assert operation.pickup_location_code == "lekki_store"
    assert operation.pickup_location_label == "Lekki store"
    route = session.query(FulfillmentRoute).filter(FulfillmentRoute.route_code == "pickup_lekki_store").one()
    assert route.route_name == "Lekki Store Pickup"
    assert route.handover_mode == "pickup"
    assert route.provider_fulfillment_method_code == "store_pickup"
    assert route.pickup_readiness_policy == "immediate"

    app.dependency_overrides.clear()


def test_ymir_ingest_sets_surulere_pickup_route_to_arrival_required() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433739",
        "canonical_ref": "woo_order:433739",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433739",
            "occurred_at": "2026-07-09T10:30:00",
            "route_code": "pickup_surulere_store",
            "route_name": "Surulere Store Pickup",
            "fulfillment_method_code": "store_pickup",
            "service_level_code": "pickup",
            "pickup_location_code": "surulere_store",
            "pickup_location_label": "Surulere store",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.pickup_location_code == "surulere_store"
    assert operation.pickup_location_label == "Surulere store"
    route = session.query(FulfillmentRoute).filter(FulfillmentRoute.route_code == "pickup_surulere_store").one()
    assert route.provider_fulfillment_method_code == "store_pickup"
    assert route.pickup_readiness_policy == "arrival_required"

    app.dependency_overrides.clear()


def test_ymir_ingest_sets_locker_pickup_route_to_deposit_required() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433740",
        "canonical_ref": "woo_order:433740",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433740",
            "occurred_at": "2026-07-09T10:30:00",
            "route_code": "locker_lekki_smart_locker",
            "route_name": "Lekki Smart Locker",
            "fulfillment_method_code": "locker_pickup",
            "service_level_code": "pickup",
            "locker_location_code": "lekki_smart_locker",
            "locker_location_label": "Lekki Smart Locker",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.pickup_location_code == "lekki_smart_locker"
    assert operation.pickup_location_label == "Lekki Smart Locker"
    route = session.query(FulfillmentRoute).filter(FulfillmentRoute.route_code == "locker_lekki_smart_locker").one()
    assert route.handover_mode == "pickup"
    assert route.provider_fulfillment_method_code == "locker_pickup"
    assert route.pickup_readiness_policy == "deposit_required"

    app.dependency_overrides.clear()


def test_ymir_ingest_preserves_abuja_fez_locker_pickup_route() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433741",
        "canonical_ref": "woo_order:433741",
        "occurred_at": "2026-08-27T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433741",
            "occurred_at": "2026-08-27T10:30:00",
            "route_code": "abuja_fez_locker_pickup",
            "route_name": "Abuja Fez Locker Pickup",
            "fulfillment_method_code": "locker_pickup",
            "fulfillment_mode": "locker_pickup",
            "service_level_code": "locker",
            "provider_hint": "fez",
            "locker_location_code": "abuja_maitama_ap_locker",
            "locker_location_label": "AP Filling Station, Maitama",
            "state_code": "FC",
            "coverage_code": "interstate",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.route_code == "abuja_fez_locker_pickup"
    assert operation.pickup_location_code == "abuja_maitama_ap_locker"
    assert operation.pickup_location_label == "AP Filling Station, Maitama"
    assert operation.service_level_code == "locker"
    assert operation.coverage_code == "interstate"
    route = session.query(FulfillmentRoute).filter(FulfillmentRoute.route_code == "abuja_fez_locker_pickup").one()
    assert route.handover_mode == "pickup"
    assert route.provider_fulfillment_method_code == "locker_pickup"
    assert route.pickup_readiness_policy == "deposit_required"

    app.dependency_overrides.clear()


def test_ymir_ingest_does_not_infer_coverage_from_state_without_area_mapping() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433738",
        "canonical_ref": "woo_order:433738",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433738",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "delivery_area_code": "unknown_area",
            "state_code": "ABJ",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "433738").one()
    assert operation.delivery_area_code == "unknown_area"
    assert operation.state_code == "ABJ"
    assert operation.coverage_code is None

    app.dependency_overrides.clear()


def test_ymir_ingest_records_audit_event_for_zero_delivery_without_free_delivery_marker() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433742",
        "canonical_ref": "woo_order:433742",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433742",
            "occurred_at": "2026-07-09T10:30:00",
            "fulfillment_mode": "delivery",
            "service_level_code": "standard",
            "delivery_area_code": "lekki",
            "state_code": "LA",
            "coverage_code": "lagos_island",
            "checkout_delivery_charge_amount": 0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    event = session.query(FulfillmentEvent).one()
    assert event.event_type == "free_delivery_quote_anomaly"
    assert "no free-delivery quote marker" in event.note

    app.dependency_overrides.clear()


def test_ymir_ingest_does_not_record_audit_event_for_marked_free_delivery() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433743",
        "canonical_ref": "woo_order:433743",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433743",
            "occurred_at": "2026-07-09T10:30:00",
            "fulfillment_mode": "delivery",
            "service_level_code": "standard",
            "delivery_area_code": "lekki",
            "state_code": "LA",
            "coverage_code": "lagos_island",
            "checkout_delivery_charge_amount": 0,
            "free_delivery_applied": "yes",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    assert session.query(FulfillmentEvent).count() == 0

    app.dependency_overrides.clear()


def test_ymir_ingest_updates_existing_order_with_odoo_refs() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    initial_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433739",
        "canonical_ref": "woo_order:433739",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433739",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }
    linked_payload = {
        **initial_payload,
        "payload": {
            **initial_payload["payload"],
            "odoo_sale_order_ref": "S05008",
            "odoo_delivery_ref": "WH/OUT/0008",
        },
    }

    first = client.post("/ingest/ymir/orders", json=initial_payload)
    second = client.post("/ingest/ymir/orders", json=linked_payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["status"] == "existing"
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "433739").one()
    assert operation.odoo_sale_order_ref == "S05008"
    assert operation.odoo_delivery_ref == "WH/OUT/0008"

    app.dependency_overrides.clear()


def test_ymir_ingest_clears_existing_payment_hold_from_gateway_capture() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    initial_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "505228",
        "canonical_ref": "woo_order:505228",
        "occurred_at": "2026-08-09T13:41:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "505228",
            "occurred_at": "2026-08-09T13:41:00",
            "payment_state": "pending",
            "is_actionable": False,
            "service_level_code": "standard",
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }
    captured_payload = {
        **initial_payload,
        "occurred_at": "2026-08-09T13:42:00",
        "payload": {
            "external_order_id": "505228",
            "occurred_at": "2026-08-09T13:42:00",
            "payment_state": "captured",
            "is_actionable": True,
            "payment_gateway_code": "paystack",
            "payment_reference": "paystack_ref_505228",
        },
    }

    first = client.post("/ingest/ymir/orders", json=initial_payload)
    second = client.post("/ingest/ymir/orders", json=captured_payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["status"] == "existing"
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "505228").one()
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True
    assert operation.payment_cleared_at is not None
    snapshot = session.query(PaymentTransactionSnapshot).filter(PaymentTransactionSnapshot.order_operation_id == operation.id).one()
    assert snapshot.payment_provider_code == "paystack"
    assert snapshot.provider_transaction_ref == "paystack_ref_505228"
    assert snapshot.amount_captured == operation.order_total_amount
    assert snapshot.currency_code == "NGN"
    assert snapshot.payment_status == "captured"
    assert snapshot.verification_status == "verified"

    app.dependency_overrides.clear()


def test_ymir_ingest_applies_later_woo_cancelled_status_before_payment_gate() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    initial_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "523794",
        "canonical_ref": "woo_order:523794",
        "occurred_at": "2026-09-07T15:18:40",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "523794",
            "occurred_at": "2026-09-07T15:18:40",
            "source_order_status": "pending",
            "source_modified_at": "2026-09-07T15:18:40",
            "payment_state": "pending",
            "is_actionable": False,
            "service_level_code": "standard",
            "customer": {"name": "Paulina Amuyungesin", "email": "customer@example.com"},
            "checkout_delivery_charge_amount": 3500,
            "line_items": [
                {
                    "id": "2001",
                    "sku": "SKU000375",
                    "quantity": 1,
                    "unit_price": 17500,
                    "name": "Beauty of Joseon Glow Serum Propolis + Niacinamide 60ml",
                }
            ],
        },
    }
    cancelled_payload = {
        **initial_payload,
        "occurred_at": "2026-09-07T15:18:40",
        "payload": {
            **initial_payload["payload"],
            "occurred_at": "2026-09-07T15:18:40",
            "source_order_status": "cancelled",
            "source_modified_at": "2026-09-07T16:21:12",
        },
    }

    first = client.post("/ingest/ymir/orders", json=initial_payload)
    second = client.post("/ingest/ymir/orders", json=cancelled_payload)
    third = client.post("/ingest/ymir/orders", json=cancelled_payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert third.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "523794").one()
    assert operation.current_status == "cancelled_complete"
    assert operation.payment_state == "pending"
    assert operation.is_actionable is False
    terminal_events = (
        session.query(FulfillmentEvent)
        .filter(
            FulfillmentEvent.order_operation_id == operation.id,
            FulfillmentEvent.event_type == "source_terminal_status_applied",
        )
        .all()
    )
    assert len(terminal_events) == 1
    assert terminal_events[0].from_status == "needs_printing"
    assert terminal_events[0].to_status == "cancelled_complete"
    assert terminal_events[0].occurred_at == datetime(2026, 9, 7, 16, 21, 12)

    app.dependency_overrides.clear()


def test_ymir_ingest_reopens_cancelled_woo_order_that_later_returns_to_processing() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    initial_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "525283",
        "canonical_ref": "woo_order:525283",
        "occurred_at": "2026-09-10T15:27:58",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "525283",
            "occurred_at": "2026-09-10T15:27:58",
            "source_order_status": "pending",
            "source_modified_at": "2026-09-10T15:27:58",
            "payment_state": "pending",
            "is_actionable": False,
            "service_level_code": "standard",
            "customer": {"name": "Ify Sophie", "email": "ifysophie@example.com"},
            "checkout_delivery_charge_amount": 3500,
            "line_items": [
                {
                    "id": "3001",
                    "sku": "BB-A-329407",
                    "quantity": 1,
                    "unit_price": 16400,
                    "name": "ACWELL Licorice pH Balancing Cleansing Toner 300ml",
                }
            ],
        },
    }
    cancelled_payload = {
        **initial_payload,
        "occurred_at": "2026-09-10T15:49:16",
        "payload": {
            **initial_payload["payload"],
            "occurred_at": "2026-09-10T15:49:16",
            "source_order_status": "cancelled",
            "source_modified_at": "2026-09-10T15:49:16",
        },
    }
    paid_processing_payload = {
        **initial_payload,
        "occurred_at": "2026-09-11T02:11:01",
        "payload": {
            **initial_payload["payload"],
            "occurred_at": "2026-09-11T02:11:01",
            "source_order_status": "processing",
            "source_modified_at": "2026-09-11T02:11:01",
            "payment_state": "captured",
            "payment_gateway_code": "paystack",
            "payment_reference": "paystack_ref_525283",
            "is_actionable": True,
        },
    }

    first = client.post("/ingest/ymir/orders", json=initial_payload)
    second = client.post("/ingest/ymir/orders", json=cancelled_payload)
    third = client.post("/ingest/ymir/orders", json=paid_processing_payload)
    fourth = client.post("/ingest/ymir/orders", json=paid_processing_payload)

    assert first.status_code == 202
    assert second.status_code == 202
    assert third.status_code == 202
    assert fourth.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "525283").one()
    assert operation.current_status == "needs_printing"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True
    reopen_events = (
        session.query(FulfillmentEvent)
        .filter(
            FulfillmentEvent.order_operation_id == operation.id,
            FulfillmentEvent.event_type == "source_terminal_status_reopened",
        )
        .all()
    )
    assert len(reopen_events) == 1
    assert reopen_events[0].from_status == "cancelled_complete"
    assert reopen_events[0].to_status == "needs_printing"
    assert reopen_events[0].occurred_at == datetime(2026, 9, 11, 2, 11, 1)

    app.dependency_overrides.clear()


def test_ymir_ingest_replaces_placeholder_lines_on_existing_order_update() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    session.add(
        FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
            requires_provider_assignment=True,
        )
    )
    operation = OrderOperation(
        external_order_ref="505228",
        storefront_code="woocommerce",
        channel_code="WOO_ECOM",
        route_code="standard_delivery",
        current_status="needs_printing",
        payment_state="pending",
        is_actionable=False,
        customer_name_snapshot="Customer",
        currency_code="NGN",
        order_total_amount=0,
        checkout_delivery_charge_amount=0,
        active_attempt_key="woocommerce:505228:1",
    )
    session.add(operation)
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="1",
            product_ref="sku:unknown-1",
            sku="unknown-1",
            product_name_snapshot="unknown-1",
            quantity_ordered=0,
            unit_price_amount=0,
            line_total_amount=0,
        )
    )
    session.commit()
    full_order_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "505228",
        "canonical_ref": "woo_order:505228",
        "occurred_at": "2026-08-09T13:45:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "505228",
            "occurred_at": "2026-08-09T13:45:00",
            "payment_state": "captured",
            "is_actionable": True,
            "odoo_sale_order_ref": "S05032",
            "checkout_delivery_charge_amount": 1500,
            "line_items": [
                {"id": "2003205", "sku": "BB-O-329510", "quantity": 1, "unit_price": 15609, "name": "Olay Body Wash"},
                {"id": "2003206", "sku": "75609215339", "quantity": 1, "unit_price": 15480, "name": "Olay Lotion"},
            ],
        },
    }

    second = client.post("/ingest/ymir/orders", json=full_order_payload)

    assert second.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "505228").one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True
    assert operation.odoo_sale_order_ref == "S05032"
    assert operation.order_total_amount == 32589
    assert [(line.sku, line.quantity_ordered, line.product_name_snapshot) for line in lines] == [
        ("BB-O-329510", 1, "Olay Body Wash"),
        ("75609215339", 1, "Olay Lotion"),
    ]

    app.dependency_overrides.clear()


def test_ymir_ingest_repairs_terminal_order_snapshot_without_reopening_work() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    session.add(
        FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
            requires_provider_assignment=True,
        )
    )
    operation = OrderOperation(
        external_order_ref="524806",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        current_status="closed",
        payment_state="cleared",
        is_actionable=False,
        customer_name_snapshot="Angel Wuche",
        customer_email="angelwuchewikpe@gmail.com",
        currency_code="NGN",
        order_total_amount=6500,
        checkout_delivery_charge_amount=6500,
        latest_operational_event_at=datetime.fromisoformat("2026-09-09T15:00:00+00:00"),
        active_attempt_key="woocommerce:524806:1",
    )
    session.add(operation)
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="unknown-1",
            product_ref="sku:unknown-1",
            sku="unknown-1",
            product_name_snapshot="unknown-1",
            quantity_ordered=0,
            unit_price_amount=0,
            line_total_amount=0,
        )
    )
    session.commit()
    full_order_payload = {
        "channel_code": "ECOM",
        "external_id": "524806",
        "canonical_ref": "woo_order:524806",
        "occurred_at": "2026-09-09T14:19:34",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "524806",
            "occurred_at": "2026-09-09T14:19:34",
            "payment_state": "captured",
            "source_order_status": "shipped",
            "checkout_delivery_charge_amount": 6500,
            "total": 45062.47,
            "line_items": [
                {"id": "1", "sku": "BB-A-329407", "quantity": 1, "unit_price": 16400, "name": "ACWELL Licorice pH Balancing Cleansing Toner 300ml"},
                {"id": "2", "sku": "BB-T-330432", "quantity": 1, "unit_price": 10648, "name": "TIAM Vita B3 Source 40ml"},
                {"id": "3", "sku": "BB-KU-333813", "quantity": 1, "unit_price": 10750, "name": "Kojivit Ultra Gel 30g"},
            ],
        },
    }

    response = client.post("/ingest/ymir/orders", json=full_order_payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "524806").one()
    lines = (
        session.query(OrderOperationLine)
        .filter(OrderOperationLine.order_operation_id == operation.id)
        .order_by(OrderOperationLine.external_line_ref)
        .all()
    )
    assert operation.current_status == "closed"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is False
    assert operation.latest_operational_event_at.isoformat() == "2026-09-09T15:00:00"
    assert operation.order_total_amount == Decimal("45062.47")
    assert [(line.sku, line.quantity_ordered, line.product_name_snapshot) for line in lines] == [
        ("BB-A-329407", 1, "ACWELL Licorice pH Balancing Cleansing Toner 300ml"),
        ("BB-T-330432", 1, "TIAM Vita B3 Source 40ml"),
        ("BB-KU-333813", 1, "Kojivit Ultra Gel 30g"),
    ]

    app.dependency_overrides.clear()


def test_ymir_ingest_holds_placeholder_only_update_for_existing_placeholder_order() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    session.add(
        FulfillmentRoute(
            route_code="standard_delivery",
            route_name="Standard delivery",
            handover_mode="provider_dispatch",
            provider_fulfillment_method_code="provider_delivery",
            requires_provider_assignment=True,
        )
    )
    operation = OrderOperation(
        external_order_ref="509707",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        current_status="needs_printing",
        payment_state="pending",
        is_actionable=False,
        customer_name_snapshot="Customer",
        currency_code="NGN",
        order_total_amount=0,
        checkout_delivery_charge_amount=0,
        active_attempt_key="woocommerce:509707:1",
    )
    session.add(operation)
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="1",
            product_ref="sku:unknown-1",
            sku="unknown-1",
            product_name_snapshot="unknown-1",
            quantity_ordered=0,
            unit_price_amount=0,
            line_total_amount=0,
        )
    )
    session.commit()
    placeholder_update = {
        "channel_code": "ECOM",
        "external_id": "509707",
        "canonical_ref": "woo_order:509707",
        "occurred_at": "2026-08-20T10:56:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "509707",
            "occurred_at": "2026-08-20T10:56:24",
            "payment_state": "captured",
            "is_actionable": True,
            "line_items": [{"sku": "unknown-1", "quantity": 0, "unit_price": 0, "name": "unknown-1"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=placeholder_update)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "509707").one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    assert operation.current_status == "needs_reconciliation"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is False
    assert operation.reconciliation_block_reasons == [
        "missing_positive_quantity_line_items",
        "missing_positive_line_total",
        "zero_order_total",
    ]
    assert [(line.sku, line.quantity_ordered, line.product_name_snapshot) for line in lines] == [
        ("unknown-1", 0, "unknown-1")
    ]

    app.dependency_overrides.clear()


def test_ymir_ingest_ignores_placeholder_only_lines_for_existing_real_order() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    initial_payload = {
        "channel_code": "ECOM",
        "external_id": "509341",
        "canonical_ref": "woo_order:509341",
        "occurred_at": "2026-08-20T10:00:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "509341",
            "occurred_at": "2026-08-20T10:00:00",
            "payment_state": "captured",
            "is_actionable": True,
            "checkout_delivery_charge_amount": 0,
            "line_items": [
                {"id": "1", "sku": "8809640731433", "quantity": 1, "unit_price": 16135.75, "name": "ANUA HEARTLEAF 77% Soothing Toner 250ml"},
                {"id": "2", "sku": "SKU000993", "quantity": 1, "unit_price": 17157, "name": "DR ALTHEA PDRN Reju 5000 Cream"},
            ],
        },
    }
    placeholder_replay = {
        **initial_payload,
        "occurred_at": "2026-08-20T10:30:00",
        "payload": {
            "external_order_id": "509341",
            "occurred_at": "2026-08-20T10:30:00",
            "payment_state": "captured",
            "odoo_sale_order_ref": "S509341",
            "line_items": [{"sku": "unknown-1", "quantity": 0, "unit_price": 0, "name": "unknown-1"}],
        },
    }

    first = client.post("/ingest/ymir/orders", json=initial_payload)
    second = client.post("/ingest/ymir/orders", json=placeholder_replay)

    assert first.status_code == 202
    assert second.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "509341").one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    assert operation.odoo_sale_order_ref == "S509341"
    assert [(line.sku, line.quantity_ordered, line.product_name_snapshot) for line in lines] == [
        ("8809640731433", 1, "ANUA HEARTLEAF 77% Soothing Toner 250ml"),
        ("SKU000993", 1, "DR ALTHEA PDRN Reju 5000 Cream"),
    ]

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_holds_zero_quantity_placeholder_shell() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "512071",
        "canonical_ref": "woo_order:512071",
        "occurred_at": "2026-08-18T11:54:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512071",
            "payment_state": "pending",
            "is_actionable": False,
            "customer": {"name": "Hannah Salami"},
            "line_items": [{"sku": "unknown-1", "quantity": 0, "unit_price": 0, "name": "unknown-1"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.current_status == "needs_reconciliation"
    assert operation.is_actionable is False
    assert operation.reconciliation_block_reasons == [
        "missing_positive_quantity_line_items",
        "missing_positive_line_total",
        "zero_order_total",
    ]
    events = session.query(FulfillmentEvent).filter(FulfillmentEvent.order_operation_id == operation.id).all()
    assert [event.event_type for event in events] == [
        "source_reconciliation_required",
        "source_reconciliation_attempted",
        "source_reconciliation_failed",
    ]
    assert events[0].note == (
        "No item on the order has a quantity greater than zero.; "
        "No item on the order has a positive line total.; "
        "The order total received from Woo is zero."
    )

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_holds_new_empty_order_shell() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "509129",
        "canonical_ref": "woo_order:509129",
        "occurred_at": "2026-08-14T10:00:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "509129",
            "payment_state": "captured",
            "is_actionable": True,
            "customer": {"name": "Customer", "email": "customer@example.com"},
            "line_items": [],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    assert operation.current_status == "needs_reconciliation"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is False
    assert operation.reconciliation_block_reasons == [
        "missing_line_items",
        "missing_positive_quantity_line_items",
        "missing_positive_line_total",
        "zero_order_total",
    ]

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_holds_positive_quantity_zero_total_shell() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "512069",
        "canonical_ref": "woo_order:512069",
        "occurred_at": "2026-08-18T11:54:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512069",
            "payment_state": "captured",
            "is_actionable": True,
            "total": 0,
            "customer": {"name": "Onyeka Favour"},
            "line_items": [{"sku": "SKU123", "quantity": 1, "unit_price": 4500, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    assert operation.current_status == "needs_reconciliation"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is False
    assert operation.order_total_amount == 0
    assert operation.reconciliation_block_reasons == ["zero_order_total"]
    assert [(line.sku, line.quantity_ordered, line.line_total_amount) for line in lines] == [("SKU123", 1, 4500)]

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_auto_reconciles_bad_shell_from_source(monkeypatch) -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    def fake_source_reconciliation(operation):
        assert operation.external_order_ref == "512071"
        return SourceReconciliationResult(
            status="available",
            source_ref="woo_order:512071",
            envelope={
                "channel_code": "WOO_ECOM",
                "external_id": "512071",
                "canonical_ref": "woo_order:512071",
                "occurred_at": "2026-08-18T11:55:24",
                "source_system": "woocommerce",
                "payload": {
                    "external_order_id": "512071",
                    "occurred_at": "2026-08-18T11:55:24",
                    "payment_state": "captured",
                    "is_actionable": True,
                    "route_code": "surulere_pickup",
                    "route_name": "Surulere pickup",
                    "fulfillment_method_code": "store_pickup",
                    "service_level_code": "pickup",
                    "delivery_area_code": "surulere",
                    "state_code": "LA",
                    "pickup_location_code": "surulere",
                    "pickup_location_label": "Surulere Experience Centre",
                    "currency_code": "NGN",
                    "total": 4500,
                    "customer": {"name": "Hannah Salami", "email": "hannah@example.com"},
                    "shipping_address": {
                        "address_1": "43 Bode Thomas",
                        "city": "Surulere",
                        "state": "LA",
                        "country": "NG",
                    },
                    "line_items": [
                        {"id": "1", "sku": "SKU123", "quantity": 1, "unit_price": 4500, "name": "CeraVe Cream 200ml"}
                    ],
                },
            },
        )

    monkeypatch.setattr("app.services.ymir_ingest.fetch_source_reconciliation_envelope", fake_source_reconciliation)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "512071",
        "canonical_ref": "woo_order:512071",
        "occurred_at": "2026-08-18T11:54:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512071",
            "payment_state": "captured",
            "is_actionable": True,
            "total": 0,
            "customer": {"name": "Hannah Salami"},
            "line_items": [{"sku": "unknown-1", "quantity": 0, "unit_price": 0, "name": "unknown-1"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    events = session.query(FulfillmentEvent).filter(FulfillmentEvent.order_operation_id == operation.id).all()
    assert operation.current_status == "needs_printing"
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True
    assert operation.order_total_amount == 4500
    assert operation.route_code == "surulere_pickup"
    assert operation.service_level_code == "pickup"
    assert operation.delivery_area_code == "surulere"
    assert operation.state_code == "LA"
    assert operation.pickup_location_code == "surulere"
    assert operation.pickup_location_label == "Surulere Experience Centre"
    assert operation.customer_ref == "hannah@example.com"
    assert operation.customer_name_snapshot == "Hannah Salami"
    assert operation.delivery_address_line_1 == "43 Bode Thomas"
    assert operation.delivery_city == "Surulere"
    assert operation.reconciliation_block_reasons == []
    assert [(line.sku, line.quantity_ordered, line.line_total_amount) for line in lines] == [("SKU123", 1, 4500)]
    assert [event.event_type for event in events] == [
        "source_reconciliation_required",
        "source_reconciliation_attempted",
        "source_reconciliation_resolved",
    ]

    app.dependency_overrides.clear()


def test_held_order_detail_exposes_reconciliation_reasons() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"headops@buybetter.ng","name":"Head Ops","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )
    session.commit()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    login = client.post("/auth/login", json={"email": "headops@buybetter.ng", "password": "secret"})
    assert login.status_code == 200
    client.headers.update({"X-CSRF-Token": client.cookies["cart_titan_csrf"]})
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "512070",
        "canonical_ref": "woo_order:512070",
        "occurred_at": "2026-08-18T11:54:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512070",
            "payment_state": "captured",
            "is_actionable": True,
            "total": 0,
            "customer": {"name": "Held Customer"},
            "line_items": [{"sku": "SKU123", "quantity": 1, "unit_price": 4500, "name": "CeraVe Cream 200ml"}],
        },
    }

    ingest = client.post("/ingest/ymir/orders", json=payload)
    assert ingest.status_code == 202
    operation_id = ingest.json()["order_operation_id"]

    detail = client.get(f"/orders/{operation_id}")

    assert detail.status_code == 200
    body = detail.json()
    assert body["current_status"] == "needs_reconciliation"
    assert body["is_actionable"] is False
    assert body["reconciliation_block_reasons"] == ["zero_order_total"]

    app.dependency_overrides.clear()


def test_ymir_ingest_normalizes_gateway_capture_on_new_order() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "505229",
        "canonical_ref": "woo_order:505229",
        "occurred_at": "2026-08-09T13:45:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "505229",
            "occurred_at": "2026-08-09T13:45:00",
            "payment_state": "captured",
            "is_actionable": True,
            "service_level_code": "standard",
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "505229").one()
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True

    app.dependency_overrides.clear()


def test_ymir_ingest_persists_delivery_address_snapshot() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "433740",
        "canonical_ref": "woo_order:433740",
        "occurred_at": "2026-07-09T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "433740",
            "occurred_at": "2026-07-09T10:30:00",
            "service_level_code": "standard",
            "delivery_area_code": "lekki",
            "state_code": "LA",
            "checkout_delivery_charge_amount": 2500.0,
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "shipping_address": {
                "address_1": "16a Aliu Animashaun Avenue",
                "address_2": "Lekki Phase 1",
                "city": "Lagos",
                "state": "Lagos",
                "postcode": "106104",
                "country": "NG",
            },
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "433740").one()
    assert operation.delivery_address_line_1 == "16a Aliu Animashaun Avenue"
    assert operation.delivery_address_line_2 == "Lekki Phase 1"
    assert operation.delivery_city == "Lagos"
    assert operation.delivery_state == "Lagos"
    assert operation.delivery_postcode == "106104"
    assert operation.delivery_country == "NG"

    app.dependency_overrides.clear()


def test_ymir_ingest_creates_checkout_selected_provider_assignment() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()
    session.add(
        Provider(
            provider_code="abc",
            provider_name="ABC",
            provider_mode="manual_update",
            service_codes=["extended", "standard"],
            coverage_codes=["interstate"],
            fulfillment_method_codes=["provider_delivery"],
            contact_phone="08000000000",
            approval_status="approved",
            approval_required=False,
            is_active=True,
        )
    )
    session.commit()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "ECOM",
        "external_id": "526679",
        "canonical_ref": "woo_order:526679",
        "occurred_at": "2026-09-14T10:00:00+01:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "526679",
            "occurred_at": "2026-09-14T10:00:00+01:00",
            "fulfillment_method_code": "provider_delivery",
            "service_level_code": "extended",
            "coverage_code": "interstate",
            "delivery_area_code": "ajah",
            "state_code": "LA",
            "checkout_delivery_charge_amount": 6000,
            "provider_hint": "abc",
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "shipping_address": {
                "address_1": "20 Mufutau Ayodeji Street",
                "city": "Ajah",
                "state": "LA",
                "country": "NG",
            },
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "526679").one()
    assignment = session.query(ProviderAssignment).filter(ProviderAssignment.order_operation_id == operation.id).one()
    assert assignment.provider_code == "abc"
    assert assignment.assignment_status == "selected_at_checkout"
    assert assignment.assigned_by == "woo_checkout"
    assert assignment.estimated_delivery_cost_amount == 6000
    assert "Customer selected ABC at checkout." in (assignment.note or "")
    event = session.query(FulfillmentEvent).filter_by(order_operation_id=operation.id, event_type="checkout_provider_selected").one()
    assert "abc" in (event.note or "")

    app.dependency_overrides.clear()


def test_ymir_ingest_records_unmatched_checkout_provider_without_fake_assignment() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "ECOM",
        "external_id": "526680",
        "canonical_ref": "woo_order:526680",
        "occurred_at": "2026-09-14T10:00:00+01:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "526680",
            "occurred_at": "2026-09-14T10:00:00+01:00",
            "fulfillment_method_code": "provider_delivery",
            "service_level_code": "extended",
            "coverage_code": "interstate",
            "delivery_area_code": "ajah",
            "checkout_delivery_charge_amount": 6000,
            "provider_hint": "unknown_provider",
            "customer": {"name": "Jane Doe", "email": "jane@example.com"},
            "line_items": [{"sku": "SKU123", "quantity": 1.0, "unit_price": 4500.0, "name": "CeraVe Cream 200ml"}],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "526680").one()
    assert session.query(ProviderAssignment).filter(ProviderAssignment.order_operation_id == operation.id).count() == 0
    event = session.query(FulfillmentEvent).filter_by(order_operation_id=operation.id, event_type="checkout_provider_selection_unmatched").one()
    assert "unknown_provider" in (event.note or "")

    app.dependency_overrides.clear()
