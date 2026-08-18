from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, DeliveryArea, FulfillmentEvent, FulfillmentRoute, OrderOperation, OrderOperationLine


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


def test_ymir_ingest_accepts_json_encoded_line_items_from_bridge() -> None:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = build_session_factory(engine)()

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "504694",
        "canonical_ref": "woo_order:504694",
        "occurred_at": "2026-08-07T10:30:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "504694",
            "occurred_at": "2026-08-07T10:30:00",
            "service_level_code": "standard",
            "checkout_delivery_charge_amount": "6500.00",
            "customer": {"name": "Jane Doe", "email": "jane@example.com", "phone": "08000000000"},
            "line_items": json.dumps(
                [{"sku": "SKU123", "quantity": "2", "unit_price": "4500.00", "name": "CeraVe Cream 200ml"}]
            ),
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "504694").one()
    assert operation.order_total_amount == 15500
    assert operation.customer_name_snapshot == "Jane Doe"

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


def test_ymir_ingest_treats_non_provider_area_group_as_interstate_coverage() -> None:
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
    assert operation.coverage_code == "interstate"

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
    route = session.query(FulfillmentRoute).filter(FulfillmentRoute.route_code == "pickup_lekki_store").one()
    assert route.route_name == "Lekki Store Pickup"
    assert route.handover_mode == "pickup"
    assert route.provider_fulfillment_method_code == "store_pickup"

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
        external_order_ref="512071",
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
        active_attempt_key="woocommerce:512071:1",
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
        "external_id": "512071",
        "canonical_ref": "woo_order:512071",
        "occurred_at": "2026-08-18T11:54:24",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512071",
            "occurred_at": "2026-08-18T11:54:24",
            "payment_state": "captured",
            "is_actionable": True,
            "total": 14817.50,
            "line_items": [
                {
                    "id": "2004001",
                    "sku": "NINELESS-A10",
                    "quantity": 1,
                    "unit_price": 14500,
                    "name": "NINELESS A-Control 10 Azelaic Acid Serum",
                },
            ],
        },
    }

    response = client.post("/ingest/ymir/orders", json=full_order_payload)

    assert response.status_code == 202
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "512071").one()
    lines = session.query(OrderOperationLine).filter(OrderOperationLine.order_operation_id == operation.id).all()
    assert operation.payment_state == "cleared"
    assert operation.is_actionable is True
    assert operation.order_total_amount == 14817.50
    assert [(line.sku, line.quantity_ordered, line.product_name_snapshot) for line in lines] == [
        ("NINELESS-A10", 1, "NINELESS A-Control 10 Azelaic Acid Serum"),
    ]

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_rejects_zero_quantity_placeholder_shell() -> None:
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

    assert response.status_code == 422
    assert response.json()["detail"] == "order relay missing positive-quantity line items"
    assert session.query(OrderOperation).count() == 0

    app.dependency_overrides.clear()


def test_ymir_normalized_order_ingest_rejects_new_empty_order_shell() -> None:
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
        "occurred_at": "2026-08-18T11:52:10",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512069",
            "payment_state": "captured",
            "is_actionable": True,
            "customer": {"name": "Onyeka Favour"},
            "line_items": [],
        },
    }

    response = client.post("/ingest/ymir/orders", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"] == "order relay missing line items"
    assert session.query(OrderOperation).count() == 0

    app.dependency_overrides.clear()


def test_ymir_ingest_rejects_payment_only_clear_on_existing_placeholder() -> None:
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
        external_order_ref="512056",
        storefront_code="woocommerce",
        channel_code="WOO_ECOM",
        route_code="standard_delivery",
        current_status="needs_printing",
        payment_state="pending",
        is_actionable=False,
        customer_name_snapshot="Ngozi Nebeolisa",
        currency_code="NGN",
        order_total_amount=0,
        checkout_delivery_charge_amount=0,
        active_attempt_key="woocommerce:512056:1",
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
    payment_only_payload = {
        "channel_code": "WOO_ECOM",
        "external_id": "512056",
        "canonical_ref": "woo_order:512056",
        "occurred_at": "2026-08-18T13:53:00",
        "source_system": "woocommerce",
        "payload": {
            "external_order_id": "512056",
            "payment_state": "captured",
            "is_actionable": True,
        },
    }

    response = client.post("/ingest/ymir/orders", json=payment_only_payload)

    assert response.status_code == 422
    assert response.json()["detail"] == "order relay cannot clear placeholder order without line items"
    operation = session.query(OrderOperation).filter(OrderOperation.external_order_ref == "512056").one()
    assert operation.payment_state == "pending"
    assert operation.is_actionable is False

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
