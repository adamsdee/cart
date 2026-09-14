from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.operations import DeliveryQuoteAudit, OrderOperation, OrderOperationLine
from app.services.auth_bootstrap import bootstrap_auth


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _seed_users(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"tech@buybetter.ng","name":"Tech Admin","password":"secret","role_codes":["head_ops"]},
              {"email":"finance@buybetter.ng","name":"Finance Lead","password":"secret","role_codes":["finance_lead"]}
            ]
            """
        ),
    )
    session.commit()


def _login(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": "secret"})
    assert response.status_code == 200
    csrf_token = client.cookies.get("cart_titan_csrf")
    assert csrf_token
    client.headers.update({"X-CSRF-Token": csrf_token})


def _seed_quote_audits(session: Session) -> tuple[str, str]:
    first = DeliveryQuoteAudit(
        store_code="trr",
        channel_code="woocommerce",
        delivery_area_code="agungi",
        state_code="LA",
        fulfillment_method_code="delivery",
        service_level_code="same_day",
        requested_at=datetime.fromisoformat("2026-07-14T10:05:00+01:00"),
        normalized_status="priced",
        normalized_customer_charge_amount=Decimal("4000.00"),
        normalized_matched_source="explicit_area",
        normalized_reason_code=None,
        legacy_status="priced",
        legacy_customer_charge_amount=Decimal("3500.00"),
        legacy_matched_source="explicit_area",
        legacy_reason_code=None,
        mismatch_detected=True,
        mismatch_fields=["customer_charge_amount"],
    )
    second = DeliveryQuoteAudit(
        store_code="uby",
        channel_code="shopify",
        delivery_area_code=None,
        state_code="LA",
        fulfillment_method_code="delivery",
        service_level_code="standard",
        requested_at=datetime.fromisoformat("2026-07-14T09:30:00+01:00"),
        normalized_status="priced",
        normalized_customer_charge_amount=Decimal("3000.00"),
        normalized_matched_source="fallback",
        normalized_reason_code=None,
        legacy_status=None,
        legacy_customer_charge_amount=None,
        legacy_matched_source=None,
        legacy_reason_code=None,
        mismatch_detected=False,
        mismatch_fields=[],
    )
    session.add_all([first, second])
    session.commit()
    return str(first.id), str(second.id)


def test_quote_audits_api_requires_dedicated_diagnostics_permission() -> None:
    with _build_session() as session:
        _seed_users(session)
        _seed_quote_audits(session)
        client = _client(session)
        _login(client, "finance@buybetter.ng")

        response = client.get("/diagnostics/quote-audits")

        assert response.status_code == 403


def test_quote_audits_list_returns_paginated_filtered_rows_for_tech_users() -> None:
    with _build_session() as session:
        _seed_users(session)
        first_id, _ = _seed_quote_audits(session)
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/quote-audits?limit=1&offset=0&mismatch_only=true")

        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["limit"] == 1
        assert body["offset"] == 0
        assert body["summary"]["explicit_area"] == 1
        assert len(body["items"]) == 1
        assert body["items"][0]["id"] == first_id
        assert body["items"][0]["store_code"] == "trr"
        assert body["items"][0]["channel_code"] == "woocommerce"
        assert body["items"][0]["result_status"] == "priced"
        assert body["items"][0]["mismatch_detected"] is True


def test_quote_audit_detail_returns_drawer_fields_for_selected_row() -> None:
    with _build_session() as session:
        _seed_users(session)
        first_id, _ = _seed_quote_audits(session)
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get(f"/diagnostics/quote-audits/{first_id}")

        assert response.status_code == 200
        body = response.json()
        assert body["id"] == first_id
        assert body["store_code"] == "trr"
        assert body["channel_code"] == "woocommerce"
        assert body["delivery_area_code"] == "agungi"
        assert body["service_level_code"] == "same_day"
        assert body["normalized"]["customer_charge_amount"] == "4000.00"
        assert body["legacy_shadow"]["customer_charge_amount"] == "3500.00"
        assert body["mismatch_fields"] == ["customer_charge_amount"]


def test_woo_cart_titan_parity_requires_diagnostics_permission(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        client = _client(session)
        _login(client, "finance@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity")

        assert response.status_code == 403


def test_woo_cart_titan_parity_classifies_missing_valid_held_and_invalid(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        valid = _seed_operation(session, "6001", order_total=Decimal("4500.00"), line_total=Decimal("4500.00"))
        held = _seed_operation(
            session,
            "6002",
            order_total=Decimal("0.00"),
            line_total=Decimal("0.00"),
            current_status="needs_reconciliation",
            block_reasons=["zero_order_total"],
        )
        invalid = _seed_operation(session, "6003", order_total=Decimal("0.00"), line_total=Decimal("0.00"))
        session.commit()
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._fetch_ymir_woo_parity_snapshot",
            lambda *, lookback_hours, limit: {
                "status": "available",
                "source_system": "woocommerce",
                "generated_at": "2026-08-22T10:00:00+00:00",
                "lookback_started_at": "2026-08-21T10:00:00+00:00",
                "items": [
                    _source_item("6001", relay_status="success"),
                    _source_item("6002", relay_status="success"),
                    _source_item("6003", relay_status="success"),
                    _source_item("6004", relay_status="failed_terminal"),
                ],
            },
        )
        replayed_sources = []
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._replay_woo_order",
            lambda source_ref, *, refresh_source: replayed_sources.append((source_ref, refresh_source))
            or {"status": "queued", "action": "created_relay_job"},
        )
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity?lookback_hours=24&limit=50")

        assert response.status_code == 200
        body = response.json()
        assert body["summary"] == {"scanned": 4, "valid": 1, "held": 1, "invalid": 1, "missing": 1, "status_drift": 0}
        findings_by_order = {finding["external_order_ref"]: finding for finding in body["findings"]}
        assert findings_by_order["6001"]["cart_titan_operation_id"] == str(valid.id)
        assert findings_by_order["6001"]["classification"] == "valid"
        assert findings_by_order["6002"]["cart_titan_operation_id"] == str(held.id)
        assert findings_by_order["6002"]["classification"] == "held"
        assert findings_by_order["6002"]["reconciliation_block_reasons"] == ["zero_order_total"]
        assert findings_by_order["6003"]["cart_titan_operation_id"] == str(invalid.id)
        assert findings_by_order["6003"]["classification"] == "invalid"
        assert findings_by_order["6003"]["reason"] == "missing_positive_line_total, zero_order_total"
        assert findings_by_order["6004"]["cart_titan_operation_id"] is None
        assert findings_by_order["6004"]["classification"] == "missing_in_cart_titan"
        assert findings_by_order["6004"]["last_relay_job_state"]["status"] == "failed_terminal"
        assert findings_by_order["6004"]["replay_result"] == {"status": "queued", "action": "created_relay_job"}
        assert replayed_sources == [("woo_order:6004", True)]


def test_woo_cart_titan_parity_accepts_approved_zero_value_exception(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        approved = _seed_operation(
            session,
            "6005",
            order_total=Decimal("0.00"),
            line_total=Decimal("0.00"),
            approved_zero_value_exception=True,
        )
        session.commit()
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._fetch_ymir_woo_parity_snapshot",
            lambda *, lookback_hours, limit: {
                "status": "available",
                "source_system": "woocommerce",
                "generated_at": "2026-08-22T10:00:00+00:00",
                "items": [_source_item("6005")],
            },
        )
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity")

        assert response.status_code == 200
        body = response.json()
        assert body["summary"] == {"scanned": 1, "valid": 1, "held": 0, "invalid": 0, "missing": 0, "status_drift": 0}
        assert body["findings"][0]["cart_titan_operation_id"] == str(approved.id)
        assert body["findings"][0]["classification"] == "valid"


def test_woo_cart_titan_parity_can_run_report_only_without_replay(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._fetch_ymir_woo_parity_snapshot",
            lambda *, lookback_hours, limit: {
                "status": "available",
                "source_system": "woocommerce",
                "generated_at": "2026-08-22T10:00:00+00:00",
                "items": [_source_item("6006")],
            },
        )
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._replay_woo_order",
            lambda source_ref, *, refresh_source: (_ for _ in ()).throw(AssertionError("replay should not be called")),
        )
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity?auto_replay_missing=false")

        assert response.status_code == 200
        body = response.json()
        assert body["auto_replay_missing"] is False
        assert body["findings"][0]["classification"] == "missing_in_cart_titan"
        assert body["findings"][0]["replay_result"] is None


def test_woo_cart_titan_parity_replays_source_status_drift_with_live_refresh(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        drifted = _seed_operation(
            session,
            "6007",
            order_total=Decimal("4500.00"),
            line_total=Decimal("4500.00"),
            current_status="cancelled_complete",
        )
        session.commit()
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._fetch_ymir_woo_parity_snapshot",
            lambda *, lookback_hours, limit: {
                "status": "available",
                "source_system": "woocommerce",
                "generated_at": "2026-08-22T10:00:00+00:00",
                "items": [_source_item("6007", woo_status="processing")],
            },
        )
        replayed_sources = []
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._replay_woo_order",
            lambda source_ref, *, refresh_source: replayed_sources.append((source_ref, refresh_source))
            or {"status": "queued", "action": "created_refreshed_relay_job"},
        )
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity?auto_replay_missing=false")

        assert response.status_code == 200
        body = response.json()
        assert body["summary"]["status_drift"] == 1
        finding = body["findings"][0]
        assert finding["cart_titan_operation_id"] == str(drifted.id)
        assert finding["classification"] == "status_drift"
        assert finding["source_status"] == "processing"
        assert finding["expected_status"] == "needs_printing"
        assert finding["current_status"] == "cancelled_complete"
        assert finding["replay_result"] == {"status": "queued", "action": "created_refreshed_relay_job"}
        assert replayed_sources == [("woo_order:6007", True)]


def test_woo_cart_titan_parity_does_not_rewind_orders_already_advanced_by_ops(monkeypatch) -> None:
    with _build_session() as session:
        _seed_users(session)
        _seed_operation(
            session,
            "6008",
            order_total=Decimal("4500.00"),
            line_total=Decimal("4500.00"),
            current_status="ready_to_pack",
        )
        session.commit()
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._fetch_ymir_woo_parity_snapshot",
            lambda *, lookback_hours, limit: {
                "status": "available",
                "source_system": "woocommerce",
                "generated_at": "2026-08-22T10:00:00+00:00",
                "items": [_source_item("6008", woo_status="processing")],
            },
        )
        monkeypatch.setattr(
            "app.services.woo_cart_titan_parity._replay_woo_order",
            lambda source_ref, *, refresh_source: (_ for _ in ()).throw(AssertionError("advanced orders must not replay")),
        )
        client = _client(session)
        _login(client, "tech@buybetter.ng")

        response = client.get("/diagnostics/woo-cart-titan-parity")

        assert response.status_code == 200
        body = response.json()
        assert body["summary"]["status_drift"] == 0
        assert body["findings"][0]["classification"] == "valid"


def _seed_operation(
    session: Session,
    external_order_ref: str,
    *,
    order_total: Decimal,
    line_total: Decimal,
    current_status: str = "needs_printing",
    block_reasons: list[str] | None = None,
    approved_zero_value_exception: bool = False,
) -> OrderOperation:
    operation = OrderOperation(
        external_order_ref=external_order_ref,
        storefront_code="woocommerce",
        channel_code="ECOM",
        route_code="standard_delivery",
        service_level_code="standard",
        coverage_code="lagos_mainland",
        current_status=current_status,
        payment_state="cleared",
        is_actionable=current_status != "needs_reconciliation",
        customer_name_snapshot=f"Customer {external_order_ref}",
        currency_code="NGN",
        order_total_amount=order_total,
        checkout_delivery_charge_amount=Decimal("0.00"),
        reconciliation_block_reasons=block_reasons or [],
        approved_zero_value_exception=approved_zero_value_exception,
    )
    session.add(operation)
    session.flush()
    session.add(
        OrderOperationLine(
            order_operation_id=operation.id,
            external_line_ref=f"{external_order_ref}-1",
            product_ref=f"sku:SKU-{external_order_ref}",
            sku=f"SKU-{external_order_ref}",
            product_name_snapshot="Parity Test Product",
            quantity_ordered=1,
            unit_price_amount=line_total,
            line_total_amount=line_total,
        )
    )
    session.flush()
    return operation


def _source_item(external_order_ref: str, *, relay_status: str = "success", woo_status: str = "processing") -> dict:
    return {
        "source_ref": f"woo_order:{external_order_ref}",
        "external_order_ref": external_order_ref,
        "woo_status": woo_status,
        "order_total_amount": "4500.00",
        "line_item_count": 1,
        "positive_quantity_line_count": 1,
        "source_snapshot_state": "valid",
        "last_relay_job_state": {"status": relay_status, "attempt_count": 1},
    }
