from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base, DeliveryArea, FulfillmentRoute, OrderOperation, OrderOperationLine, Provider
from app.services.auth_bootstrap import bootstrap_auth


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client_with_seed(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _login(client: TestClient, email: str, password: str = "secret") -> None:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _seed_foundation(session: Session) -> OrderOperation:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"processor@buybetter.ng","name":"Processor","password":"secret","role_codes":["order_processor"]},
              {"email":"qc@buybetter.ng","name":"QC","password":"secret","role_codes":["qc_operator"]},
              {"email":"dispatch@buybetter.ng","name":"Dispatch","password":"secret","role_codes":["logistics_coordinator"]},
              {"email":"tracker@buybetter.ng","name":"Tracker","password":"secret","role_codes":["logistics_tracker"]},
              {"email":"lead@buybetter.ng","name":"Lead","password":"secret","role_codes":["order_processing_lead"]},
              {"email":"ops@buybetter.ng","name":"Ops","password":"secret","role_codes":["head_ops"]}
            ]
            """
        ),
    )
    route = FulfillmentRoute(route_code="standard_delivery", route_name="Standard Delivery", handover_mode="provider_dispatch")
    mainland_area = DeliveryArea(
        store_code="woocommerce",
        delivery_area_code="yaba",
        state_code="LA",
        city_label="Yaba",
        zone_group_code="lagos_mainland",
    )
    provider = Provider(
        provider_code="fez",
        provider_name="Fez",
        provider_mode="sheet_update",
        service_codes=["standard"],
        coverage_codes=["lagos_mainland"],
        fulfillment_method_codes=["provider_delivery"],
        contact_name="Fez Desk",
        contact_phone="08000000000",
        office_address="Lekki Hub",
        approval_status="approved",
        integration_enabled=True,
    )
    operation = OrderOperation(
        external_order_ref="WOO-900001",
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        service_level_code="standard",
        coverage_code="lagos_mainland",
        delivery_area_code="yaba",
        state_code="LA",
        current_status="needs_printing",
        payment_state="cleared",
        is_actionable=True,
        customer_ref="ada@example.com",
        customer_name_snapshot="Ada Customer",
        currency_code="NGN",
        order_total_amount=Decimal("45000.00"),
        checkout_delivery_charge_amount=Decimal("2500.00"),
        latest_operational_event_at=datetime.now(UTC),
    )
    session.add_all([route, mainland_area, provider, operation])
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref="line-1",
            product_ref="sku:SKU-001",
            sku="SKU-001",
            product_name_snapshot="Test Product",
            quantity_ordered=1,
            unit_price_amount=Decimal("45000.00"),
            line_total_amount=Decimal("45000.00"),
        )
    )
    session.commit()
    return operation


def test_productivity_kpis_can_be_set_and_summary_uses_real_workflow_events() -> None:
    with _build_session() as session:
        operation = _seed_foundation(session)
        processor = _client_with_seed(session)
        qc = _client_with_seed(session)
        dispatch = _client_with_seed(session)
        ops = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")
        _login(qc, "qc@buybetter.ng")
        _login(dispatch, "dispatch@buybetter.ng")
        _login(ops, "ops@buybetter.ng")

        saved = ops.put(
            "/productivity/kpis/order_processing/slips_printed",
            json={"target_value": "2", "period_code": "daily", "notes": "Daily packet target"},
        )
        assert saved.status_code == 200
        assert saved.json()["target_value"] == "2.00"

        assert processor.post("/orders/print-batches", json={"order_operation_ids": [str(operation.id)]}).status_code == 200
        assert processor.post(f"/orders/{operation.id}/mark-picked", json={"note": "packed"}).status_code == 200
        assert qc.post(f"/orders/{operation.id}/mark-ready", json={"qc_note": "passed"}).status_code == 200
        assert dispatch.post(
            f"/deliveries/{operation.id}/assign-provider",
            json={"provider_code": "fez", "provider_mode": "sheet_update", "note": "assigned"},
        ).status_code == 200

        today = datetime.now(UTC).date().isoformat()
        summary = processor.get(f"/productivity/summary?start_date={today}&end_date={today}")

        assert summary.status_code == 200
        body = summary.json()
        order_processing = next(team for team in body["teams"] if team["team_code"] == "order_processing")
        logistics = next(team for team in body["teams"] if team["team_code"] == "logistics")
        slips_printed = next(metric for metric in order_processing["metrics"] if metric["metric_code"] == "slips_printed")
        orders_picked = next(metric for metric in order_processing["metrics"] if metric["metric_code"] == "orders_picked")
        providers_assigned = next(metric for metric in logistics["metrics"] if metric["metric_code"] == "providers_assigned")

        assert slips_printed["actual_value"] == 1
        assert slips_printed["target_for_range"] == "2.00"
        assert slips_printed["attainment_percent"] == "50.00"
        assert orders_picked["actual_value"] == 1
        assert orders_picked["target_for_range"] == "100"
        assert providers_assigned["actual_value"] == 1
        assert order_processing["actors"][0]["actor_ref"] == "processor@buybetter.ng"


def test_productivity_kpis_expose_weighted_business_scorecard_definitions() -> None:
    with _build_session() as session:
        _seed_foundation(session)
        ops = _client_with_seed(session)
        _login(ops, "ops@buybetter.ng")

        response = ops.get("/productivity/kpis")

        assert response.status_code == 200
        body = response.json()
        kpis = {(row["team_code"], row["metric_code"]): row for row in body["kpis"]}

        order_accuracy = kpis[("order_processing", "order_accuracy")]
        assert order_accuracy["metric_label"] == "Order Accuracy"
        assert order_accuracy["calculation"] == "Error-free orders ÷ orders processed × 100"
        assert order_accuracy["target_label"] == "At least 99%"
        assert order_accuracy["weight_percent"] == "25"
        assert order_accuracy["target_value"] == "99"

        productivity = kpis[("order_processing", "orders_picked")]
        assert productivity["metric_label"] == "Productivity"
        assert productivity["target_label"] == "100 orders per day"
        assert productivity["measurement_mode"] == "automatic"

        failed_delivery = kpis[("logistics", "failed_delivery_rate")]
        assert failed_delivery["metric_label"] == "Failed Delivery Rate"
        assert failed_delivery["target_label"] == "At most 5%"
        assert failed_delivery["weight_percent"] == "20"


def test_productivity_kpi_management_is_restricted_to_leads() -> None:
    with _build_session() as session:
        _seed_foundation(session)
        processor = _client_with_seed(session)
        _login(processor, "processor@buybetter.ng")

        response = processor.put(
            "/productivity/kpis/order_processing/slips_printed",
            json={"target_value": "20", "period_code": "daily"},
        )

        assert response.status_code == 403
