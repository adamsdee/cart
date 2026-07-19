from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config import RuntimeSettings
from app.db.session import build_engine, build_session_factory
from app.main import app
from app.models import Base
from app.models.operations import DeliveryArea, DeliveryPriceRule, DeliveryRouteEligibility, SameDayEligibilityPolicy
from app.repositories.delivery_rules import create_delivery_area, create_delivery_price_rule, create_delivery_route_eligibility, create_same_day_eligibility_policy
from app.services.settings_workspace import ensure_seeded_settings_workspace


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


def _seed_quote_foundation(session: Session) -> None:
    ensure_seeded_settings_workspace(session)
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
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            is_allowed=True,
            source_note="seed",
        ),
    )
    create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("4000.00"),
            currency_code="NGN",
            priority=10,
            source_note="seed",
        ),
    )
    create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="trr",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            priority=20,
            source_note="seed",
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
            source_note="seed",
            is_active=True,
        ),
    )
    session.commit()


def test_storefront_woo_quotes_requires_storefront_secret() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        client = _client(session)

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 401


def test_storefront_woo_quotes_returns_delivery_and_pickup_options() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["allowed_modes"] == ["delivery", "store_pickup", "locker_pickup"]
        delivery_codes = {option["option_code"] for option in body["options"] if option["mode"] == "delivery"}
        assert "delivery.same_day.agungi" in delivery_codes
        assert "delivery.standard.agungi" in delivery_codes
        same_day = next(option for option in body["options"] if option["option_code"] == "delivery.same_day.agungi")
        standard = next(option for option in body["options"] if option["option_code"] == "delivery.standard.agungi")
        assert same_day["metadata"]["decision_status"] == "priced"
        assert same_day["metadata"]["resolution_source"] == "explicit_area"
        assert same_day["metadata"]["rule_refs"]["price_rule_id"]
        assert same_day["metadata"]["rule_refs"]["eligibility_rule_id"]
        assert standard["label"] == "Standard Delivery (2-3 business days)"
        assert all(option["mode"] == "delivery" for option in body["options"])


def test_storefront_woo_quotes_emits_extended_option_code_for_legacy_extreme_rows() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="trr",
                delivery_area_code="agungi",
                fulfillment_method_code="delivery",
                service_level_code="extreme",
                is_allowed=True,
                source_note="seed",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="trr",
                delivery_area_code="agungi",
                fulfillment_method_code="delivery",
                service_level_code="extreme",
                customer_charge_amount=Decimal("5000.00"),
                currency_code="NGN",
                priority=30,
                source_note="seed",
            ),
        )
        session.commit()

        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        extended = next(option for option in response.json()["options"] if option["option_code"] == "delivery.extended.agungi")
        assert extended["label"] == "Extended Delivery (3-5 business days)"
        assert extended["service_level_code"] == "extended"


def test_storefront_woo_quotes_falls_back_when_area_is_unresolved() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Unknown Area"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        fallback = [option for option in body["options"] if option["mode"] == "delivery" and option["metadata"]["resolution_source"] == "lagos_fallback"]
        assert fallback
        assert fallback[0]["checkout_delivery_charge_amount"] == 3500
        assert fallback[0]["metadata"]["decision_status"] == "priced"
        assert fallback[0]["metadata"]["rule_refs"]["fallback_rule_id"]


def test_storefront_woo_quotes_returns_only_requested_mode_options() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "store_pickup"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["allowed_modes"] == ["delivery", "store_pickup", "locker_pickup"]
        assert body["options"]
        assert all(option["mode"] == "store_pickup" for option in body["options"])


def test_storefront_quotes_scope_rules_by_store_code_not_channel_code() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="agungi",
                store_code="buybetter_shopify",
                state_code="LA",
                city_label="Agungi",
                zone_group_code="dual_option",
                is_active=True,
            ),
        )
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="buybetter_shopify",
                delivery_area_code="agungi",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                is_allowed=True,
                source_note="shopify storefront rule",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="buybetter_shopify",
                delivery_area_code="agungi",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("2800.00"),
                currency_code="NGN",
                priority=5,
                source_note="shopify storefront rule",
            ),
        )
        session.commit()

        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/quotes",
            json={
                "channel": "shopify",
                "store_code": "buybetter_shopify",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        standard = next(option for option in body["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 2800
