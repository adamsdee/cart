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
from app.models.operations import (
    DeliveryArea,
    DeliveryAreaCoverage,
    DeliveryFallbackRule,
    DeliveryPriceRule,
    DeliveryPricingRule,
    DeliveryRouteEligibility,
    FreeDeliveryPolicy,
    FulfillmentLogicRule,
    ReferenceLga,
    ReferenceState,
    SameDayEligibilityPolicy,
)
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_area_coverage,
    create_delivery_fallback_rule,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_reference_lga,
    create_reference_state,
    create_same_day_eligibility_policy,
)
from app.repositories.settings import create_fulfillment_rule, create_pricing_rule
from app.services.settings_workspace import ensure_seeded_settings_workspace
from app.services.storefront_config_cache import clear_in_process_storefront_config_cache


def _build_session() -> Session:
    app.dependency_overrides.clear()
    clear_in_process_storefront_config_cache()
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _client(session: Session) -> TestClient:
    def override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def _seed_trr_pickup_options(session: Session) -> None:
    create_fulfillment_rule(
        session,
        FulfillmentLogicRule(
            rule_name="TRR store pickup",
            store_code="trr",
            scope_type="pickup_point",
            area_code="trr_store_pickup",
            area_label="TRR store pickup",
            alias_texts=[],
            fulfillment_method_code="store_pickup",
            service_level_codes=[],
            available_day_codes=["mon", "tue", "wed", "thu", "fri", "sat"],
            pickup_location_code="trr_store",
            pickup_location_label="TRR store",
            approval_status="approved",
            approved_by="system_seed",
            is_active=True,
        ),
    )
    create_pricing_rule(
        session,
        DeliveryPricingRule(
            rule_name="TRR store pickup",
            store_code="trr",
            scope_type="pickup_point",
            area_code="trr_store_pickup",
            area_label="TRR store pickup",
            fulfillment_method_code="store_pickup",
            service_level_code=None,
            customer_charge_amount=Decimal("0.00"),
            currency_code="NGN",
            priority=100,
            approval_status="approved",
            approved_by="system_seed",
            is_active=True,
        ),
    )
    create_fulfillment_rule(
        session,
        FulfillmentLogicRule(
            rule_name="TRR locker pickup",
            store_code="trr",
            scope_type="pickup_point",
            area_code="trr_smart_locker",
            area_label="TRR Smart Locker",
            alias_texts=[],
            fulfillment_method_code="locker_pickup",
            service_level_codes=[],
            available_day_codes=["mon", "tue", "wed", "thu", "fri", "sat"],
            pickup_location_code="trr_smart_locker",
            pickup_location_label="TRR Smart Locker",
            approval_status="approved",
            approved_by="system_seed",
            is_active=True,
        ),
    )
    create_pricing_rule(
        session,
        DeliveryPricingRule(
            rule_name="TRR locker pickup",
            store_code="trr",
            scope_type="pickup_point",
            area_code="trr_smart_locker",
            area_label="TRR Smart Locker",
            fulfillment_method_code="locker_pickup",
            service_level_code=None,
            customer_charge_amount=Decimal("0.00"),
            currency_code="NGN",
            priority=100,
            approval_status="approved",
            approved_by="system_seed",
            is_active=True,
        ),
    )


def _seed_trr_state_fallback(session: Session, *, amount: str = "3500.00") -> None:
    create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="trr",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal(amount),
            currency_code="NGN",
            requires_unresolved_area=True,
            source_note="lagos fallback",
        ),
    )


def _seed_quote_foundation(session: Session) -> None:
    ensure_seeded_settings_workspace(session)
    _seed_lagos_agungi_quote_rules(session, store_code="trr")
    session.commit()


def _seed_lagos_agungi_quote_rules(session: Session, *, store_code: str) -> None:
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="agungi",
            store_code=store_code,
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
            is_active=True,
        ),
    )
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code=store_code,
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
            store_code=store_code,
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
            store_code=store_code,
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
            store_code=store_code,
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
            store_code=store_code,
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="seed",
            is_active=True,
        ),
    )


def _seed_free_delivery_policy(
    session: Session,
    *,
    is_enabled: bool = True,
    threshold_amount: str = "120000.00",
    policy_name: str = "TRR free delivery threshold",
    effective_from: str | None = None,
    effective_to: str | None = None,
) -> FreeDeliveryPolicy:
    policy = FreeDeliveryPolicy(
        store_code="trr",
        channel_code="woocommerce",
        policy_name=policy_name,
        is_enabled=is_enabled,
        threshold_amount=Decimal(threshold_amount),
        currency_code="NGN",
        effective_from=datetime.fromisoformat(effective_from) if effective_from else None,
        effective_to=datetime.fromisoformat(effective_to) if effective_to else None,
        updated_by="test",
    )
    session.add(policy)
    session.commit()
    return policy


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
        _seed_trr_pickup_options(session)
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


def test_storefront_woo_quotes_includes_delivery_mapping_metadata_for_woo_order_meta() -> None:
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
        same_day = next(option for option in response.json()["options"] if option["option_code"] == "delivery.same_day.agungi")
        assert same_day["metadata"]["area_code"] == "agungi"
        assert same_day["metadata"]["state_code"] == "LA"
        assert same_day["metadata"]["coverage_code"] == "lagos_island"
        assert same_day["metadata"]["zone_group_code"] == "dual_option"


def test_storefront_woo_quotes_does_not_apply_free_delivery_without_settings_policy() -> None:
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
                "cart": {"subtotal_amount": 215000, "discounted_subtotal_amount": 200000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 3000
        assert standard["metadata"]["free_delivery_applied"] is False
        assert standard["metadata"]["free_delivery_threshold_amount"] == "120000.00"
        assert standard["metadata"]["free_delivery_basis"] == "cart_discounted_subtotal_amount"
        assert standard["metadata"]["cart_subtotal_amount"] == "215000.00"
        assert standard["metadata"]["cart_discounted_subtotal_amount"] == "200000.00"
        assert standard["metadata"]["delivery_discount_reason"] is None
        assert standard["metadata"]["free_delivery_policy_source"] == "settings"
        assert standard["metadata"]["free_delivery_policy_id"] is None
        assert standard["metadata"]["free_delivery_policy_enabled"] is False
        assert standard["metadata"]["free_delivery_inactive_reason"] == "settings_policy_missing"


def test_storefront_woo_quotes_applies_free_delivery_at_settings_threshold() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_free_delivery_policy(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 140000, "discounted_subtotal_amount": 120000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 0
        assert standard["metadata"]["free_delivery_applied"] is True
        assert standard["metadata"]["free_delivery_threshold_amount"] == "120000.00"
        assert standard["metadata"]["free_delivery_basis"] == "cart_discounted_subtotal_amount"
        assert standard["metadata"]["cart_subtotal_amount"] == "140000.00"
        assert standard["metadata"]["cart_discounted_subtotal_amount"] == "120000.00"
        assert standard["metadata"]["original_customer_charge_amount"] == "3000.00"
        assert standard["metadata"]["delivery_discount_reason"] == "order_subtotal_threshold"
        assert standard["metadata"]["free_delivery_policy_source"] == "settings"
        assert standard["metadata"]["free_delivery_policy_enabled"] is True
        assert standard["metadata"]["free_delivery_inactive_reason"] is None


def test_storefront_woo_quotes_prefers_active_campaign_over_done_free_delivery_policy() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_free_delivery_policy(
            session,
            is_enabled=False,
            threshold_amount="120000.00",
            policy_name="Done 120k threshold",
            effective_to="2026-10-05T00:00:00+01:00",
        )
        active_policy = _seed_free_delivery_policy(
            session,
            is_enabled=True,
            threshold_amount="100000.00",
            policy_name="Lagos free delivery campaign",
            effective_from="2026-10-05T00:00:00+01:00",
            effective_to="2026-10-10T23:59:59+01:00",
        )
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-10-06T10:00:00+01:00",
                "cart": {"subtotal_amount": 100000, "discounted_subtotal_amount": 100000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 0
        assert standard["metadata"]["free_delivery_applied"] is True
        assert standard["metadata"]["free_delivery_threshold_amount"] == "100000.00"
        assert standard["metadata"]["free_delivery_policy_id"] == str(active_policy.id)
        assert standard["metadata"]["free_delivery_inactive_reason"] is None


def test_storefront_woo_quotes_applies_october_campaign_for_live_uby_store() -> None:
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        _seed_lagos_agungi_quote_rules(session, store_code="uby")
        active_policy = _seed_free_delivery_policy(
            session,
            is_enabled=True,
            threshold_amount="100000.00",
            policy_name="Lagos free delivery campaign",
            effective_from="2026-10-05T00:00:00+01:00",
            effective_to="2026-10-10T23:59:59+01:00",
        )
        active_policy.store_code = "uby"
        session.commit()
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-10-06T10:00:00+01:00",
                "cart": {"subtotal_amount": 100000, "discounted_subtotal_amount": 100000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 0
        assert standard["metadata"]["free_delivery_applied"] is True
        assert standard["metadata"]["free_delivery_threshold_amount"] == "100000.00"
        assert standard["metadata"]["free_delivery_policy_id"] == str(active_policy.id)
        assert standard["metadata"]["free_delivery_inactive_reason"] is None


def test_storefront_woo_quotes_disabled_policy_is_authoritative() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_free_delivery_policy(session, is_enabled=False)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 250000, "discounted_subtotal_amount": 250000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 3000
        assert standard["metadata"]["free_delivery_applied"] is False
        assert standard["metadata"]["free_delivery_policy_source"] == "settings"
        assert standard["metadata"]["free_delivery_policy_enabled"] is False
        assert standard["metadata"]["free_delivery_inactive_reason"] == "settings_disabled"


def test_storefront_woo_quotes_does_not_apply_free_delivery_when_discounted_subtotal_is_below_threshold() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_free_delivery_policy(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.post(
            "/api/v1/storefront/woo/quotes",
            json={
                "channel": "woocommerce",
                "store_code": "trr",
                "currency": "NGN",
                "requested_at": "2026-07-14T10:00:00+01:00",
                "cart": {"subtotal_amount": 215000, "discounted_subtotal_amount": 119999.99, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Agungi"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["option_code"] == "delivery.standard.agungi")
        assert standard["checkout_delivery_charge_amount"] == 3000
        assert standard["metadata"]["free_delivery_applied"] is False
        assert standard["metadata"]["free_delivery_threshold_amount"] == "120000.00"
        assert standard["metadata"]["delivery_discount_reason"] is None


def test_storefront_woo_quotes_does_not_apply_free_delivery_to_non_lagos_state_fallback_quotes() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_free_delivery_policy(session)
        create_reference_state(
            session,
            ReferenceState(
                country_code="NG",
                state_code="FC",
                state_name="FCT",
                geopolitical_zone_code="north_central",
                is_active=True,
            ),
        )
        create_delivery_fallback_rule(
            session,
            DeliveryFallbackRule(
                store_code="trr",
                state_code="FC",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("6000.00"),
                currency_code="NGN",
                source_note="abuja fallback",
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
                "cart": {"subtotal_amount": 250000, "discounted_subtotal_amount": 250000, "lines": []},
                "customer_context": {"country_code": "NG", "state_code": "FC", "city_name": "Garki"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        delivery_options = [option for option in response.json()["options"] if option["mode"] == "delivery"]

    assert [option["option_code"] for option in delivery_options] == [
        "delivery.extended.interstate.abc",
        "delivery.extended.interstate.fez_interstate",
    ]

    abc_delivery = next(option for option in delivery_options if option["provider_hint"] == "abc")
    fez_delivery = next(option for option in delivery_options if option["provider_hint"] == "fez_interstate")

    assert abc_delivery["checkout_delivery_charge_amount"] == 6500
    assert abc_delivery["metadata"]["resolution_source"] == "interstate_rate_card"
    assert abc_delivery["metadata"]["terminal_pickup"] is True
    assert abc_delivery["metadata"]["free_delivery_applied"] is False
    assert abc_delivery["metadata"]["free_delivery_scope"] == "lagos_only"
    assert abc_delivery["metadata"]["free_delivery_inactive_reason"] == "non_lagos_destination"
    assert abc_delivery["metadata"]["original_customer_charge_amount"] == "6500.00"

    assert fez_delivery["checkout_delivery_charge_amount"] == 7750
    assert fez_delivery["metadata"]["resolution_source"] == "interstate_rate_card"
    assert fez_delivery["metadata"]["terminal_pickup"] is False
    assert fez_delivery["metadata"]["free_delivery_applied"] is False
    assert fez_delivery["metadata"]["free_delivery_scope"] == "lagos_only"
    assert fez_delivery["metadata"]["free_delivery_inactive_reason"] == "non_lagos_destination"
    assert fez_delivery["metadata"]["original_customer_charge_amount"] == "7750.00"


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
        _seed_trr_state_fallback(session)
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
                "customer_context": {"country_code": "NG", "state_code": "LA", "city_name": "Unknown Area"},
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        body = response.json()
        fallback = [option for option in body["options"] if option["mode"] == "delivery" and option["metadata"]["resolution_source"] == "state_fallback"]
        assert fallback
        assert fallback[0]["checkout_delivery_charge_amount"] == 3500
        assert fallback[0]["metadata"]["decision_status"] == "priced"
        assert fallback[0]["metadata"]["rule_refs"]["fallback_rule_id"]


def test_storefront_woo_quotes_returns_only_requested_mode_options() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        _seed_trr_pickup_options(session)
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


def test_storefront_areas_returns_delivery_area_defaults_when_no_reference_geography_exists() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.get("/api/v1/storefront/areas?store_code=trr&channel_code=woocommerce&state_code=LA")

        assert response.status_code == 200
        body = response.json()
        assert body["store_code"] == "trr"
        assert body["items"] == [
            {
                "option_code": "agungi",
                "delivery_area_code": "agungi",
                "city_name": "Agungi",
                "state_code": "LA",
                "state_name": None,
                "alias_texts": [],
                "visible": True,
                "serviceable": True,
                "resolution_posture": "explicit_area",
                "source": "delivery_area_default",
                "reference_lga_code": None,
            }
        ]


def test_storefront_areas_returns_reference_lga_rows_when_coverage_mapping_exists() -> None:
    with _build_session() as session:
        _seed_quote_foundation(session)
        create_reference_state(
            session,
            ReferenceState(
                country_code="NG",
                state_code="LA",
                state_name="Lagos",
                geopolitical_zone_code="south_west",
                is_active=True,
            ),
        )
        create_reference_lga(
            session,
            ReferenceLga(
                country_code="NG",
                state_code="LA",
                lga_code="eti_osa",
                lga_name="Eti-Osa",
                is_active=True,
            ),
        )
        create_delivery_area_coverage(
            session,
            DeliveryAreaCoverage(
                store_code="trr",
                delivery_area_code="agungi",
                reference_lga_code="eti_osa",
                visible=True,
                serviceable=True,
            ),
        )
        session.commit()

        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.get("/api/v1/storefront/areas?store_code=trr&channel_code=woocommerce&state_code=LA")

        assert response.status_code == 200
        item = response.json()["items"][0]
        assert item["city_name"] == "Eti-Osa"
        assert item["delivery_area_code"] == "agungi"
        assert item["reference_lga_code"] == "eti_osa"
        assert item["resolution_posture"] == "explicit_area"
        assert item["source"] == "coverage_mapping"


def test_storefront_areas_excludes_visible_rows_that_do_not_resolve_to_any_rate() -> None:
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="orphan_area",
                store_code="trr",
                state_code="LA",
                city_label="Orphan Area",
                zone_group_code="standard_only",
                is_active=True,
            ),
        )
        create_delivery_area_coverage(
            session,
            DeliveryAreaCoverage(
                store_code="trr",
                delivery_area_code="orphan_area",
                reference_lga_code=None,
                visible=True,
                serviceable=True,
            ),
        )
        session.commit()

        client = _client(session)
        client.headers.update({"Authorization": "Bearer storefront-secret"})

        response = client.get("/api/v1/storefront/areas?store_code=trr&channel_code=woocommerce&state_code=LA")

        assert response.status_code == 200
        assert response.json()["items"] == []


def test_storefront_woo_quotes_normalizes_punctuation_variants_to_explicit_area() -> None:
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="oshodi_isolo",
                store_code="uby",
                state_code="LA",
                city_label="oshodi isolo",
                zone_group_code="standard_only",
                is_active=True,
            ),
        )
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="uby",
                delivery_area_code="oshodi_isolo",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                is_allowed=True,
                source_note="seed",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="uby",
                delivery_area_code="oshodi_isolo",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("4500.00"),
                currency_code="NGN",
                priority=20,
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
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-08-05T14:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "LA",
                    "city_name": "Oshodi-Isolo",
                    "delivery_area_code": None,
                },
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["mode"] == "delivery")
        assert standard["option_code"] == "delivery.standard.oshodi_isolo"
        assert standard["checkout_delivery_charge_amount"] == 4500
        assert standard["metadata"]["resolution_source"] == "explicit_area"
        assert standard["metadata"]["area_code"] == "oshodi_isolo"


def test_storefront_woo_quotes_accepts_delivery_area_code_like_city_text() -> None:
    with _build_session() as session:
        ensure_seeded_settings_workspace(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="oworonshoki",
                store_code="uby",
                state_code="LA",
                city_label="oworonshoki",
                zone_group_code="standard_only",
                is_active=True,
            ),
        )
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="uby",
                delivery_area_code="oworonshoki",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                is_allowed=True,
                source_note="seed",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="uby",
                delivery_area_code="oworonshoki",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("3500.00"),
                currency_code="NGN",
                priority=20,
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
                "store_code": "uby",
                "currency": "NGN",
                "requested_at": "2026-08-05T14:00:00+01:00",
                "cart": {"subtotal_amount": 11850, "lines": []},
                "customer_context": {
                    "country_code": "NG",
                    "state_code": "LA",
                    "city_name": "Oworonshoki",
                    "delivery_area_code": "oworonshoki",
                },
                "fulfillment_intent": {"mode": "delivery"},
            },
        )

        assert response.status_code == 200
        standard = next(option for option in response.json()["options"] if option["mode"] == "delivery")
        assert standard["option_code"] == "delivery.standard.oworonshoki"
        assert standard["checkout_delivery_charge_amount"] == 3500
        assert standard["metadata"]["resolution_source"] == "explicit_area"
