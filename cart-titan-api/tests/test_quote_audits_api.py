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
from app.models.operations import DeliveryQuoteAudit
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
