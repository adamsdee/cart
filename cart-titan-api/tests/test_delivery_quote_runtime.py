from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.operations import DeliveryArea, DeliveryPriceRule, DeliveryQuoteAudit, DeliveryRouteEligibility, SameDayEligibilityPolicy
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_same_day_eligibility_policy,
    retire_delivery_price_rule_with_successor,
)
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


def _seed_admins(session: Session) -> None:
    bootstrap_auth(
        session,
        settings=RuntimeSettings(
            bootstrap_users_json="""
            [
              {"email":"ops1@buybetter.ng","name":"Ops One","password":"secret","role_codes":["head_ops"]}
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


def _seed_active_quote_rules(session: Session) -> None:
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="agungi",
            store_code="trr",
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
            is_active=True,
        ),
    )
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            is_allowed=True,
            source_note="seed",
        ),
    )
    original = create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            priority=100,
            source_note="seed",
        ),
    )
    retire_delivery_price_rule_with_successor(
        session,
        original_rule_id=original.id,
        retired_by="system_seed",
        successor=DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("4000.00"),
            currency_code="NGN",
            priority=100,
            source_note="current active",
        ),
    )
    create_same_day_eligibility_policy(
        session,
        SameDayEligibilityPolicy(
            store_code="trr",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="runtime seed",
            is_active=True,
        ),
    )
    session.commit()


def test_runtime_quote_resolution_uses_active_normalized_rule_rows_only() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_active_quote_rules(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/delivery-quotes/resolve",
            json={
                "store_code": "trr",
                "channel_code": "woocommerce",
                "delivery_area_code": "agungi",
                "state_code": "LA",
                "fulfillment_method_code": "delivery",
                "service_level_code": "same_day",
                "requested_at": "2026-07-13T10:00:00+01:00",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "priced"
        assert body["customer_charge_amount"] == "4000.00"
        assert body["matched_source"] == "explicit_area"


def test_runtime_quote_resolution_records_non_mismatch_audit_when_legacy_shadow_matches() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_active_quote_rules(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/delivery-quotes/resolve",
            json={
                "store_code": "trr",
                "channel_code": "woocommerce",
                "delivery_area_code": "agungi",
                "state_code": "LA",
                "fulfillment_method_code": "delivery",
                "service_level_code": "same_day",
                "requested_at": "2026-07-13T10:00:00+01:00",
                "legacy_shadow": {
                    "status": "priced",
                    "customer_charge_amount": "4000.00",
                    "matched_source": "explicit_area",
                    "reason_code": None,
                },
            },
        )

        assert response.status_code == 200
        audit_rows = list(session.scalars(select(DeliveryQuoteAudit)))
        assert len(audit_rows) == 1
        assert audit_rows[0].channel_code == "woocommerce"
        assert audit_rows[0].mismatch_detected is False
        assert audit_rows[0].normalized_customer_charge_amount == Decimal("4000.00")


def test_runtime_quote_resolution_records_mismatch_observability_when_legacy_shadow_differs() -> None:
    with _build_session() as session:
        _seed_admins(session)
        _seed_active_quote_rules(session)
        client = _client(session)
        _login(client, "ops1@buybetter.ng")

        response = client.post(
            "/delivery-quotes/resolve",
            json={
                "store_code": "trr",
                "channel_code": "woocommerce",
                "delivery_area_code": "agungi",
                "state_code": "LA",
                "fulfillment_method_code": "delivery",
                "service_level_code": "same_day",
                "requested_at": "2026-07-13T10:00:00+01:00",
                "legacy_shadow": {
                    "status": "priced",
                    "customer_charge_amount": "9999.00",
                    "matched_source": "explicit_area",
                    "reason_code": None,
                },
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["mismatch_detected"] is True
        assert body["mismatch_fields"] == ["customer_charge_amount"]
        audit_rows = list(session.scalars(select(DeliveryQuoteAudit)))
        assert len(audit_rows) == 1
        assert audit_rows[0].channel_code == "woocommerce"
        assert audit_rows[0].mismatch_detected is True
        assert audit_rows[0].mismatch_fields == ["customer_charge_amount"]
