from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import (
    DeliveryFallbackRule,
    DeliveryPricingRule,
    DeliveryPriceRule,
    DeliveryRouteEligibility,
    FulfillmentLogicRule,
    SameDayEligibilityPolicy,
)
from app.repositories.delivery_rules import (
    create_delivery_fallback_rule,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_same_day_eligibility_policy,
)
from app.repositories.settings import create_fulfillment_rule, create_pricing_rule
from app.services.delivery_rules_workspace import update_delivery_rule
from app.services.fallback_rules_workspace import update_fallback_rule
from app.services.same_day_policy_workspace import update_same_day_policy
from app.services.settings_workspace import approve_pricing_rule, submit_pricing_rule, update_pricing_rule_draft
from app.services.storefront_config_cache import (
    clear_in_process_storefront_config_cache,
    clear_storefront_config_cache,
    get_storefront_config_snapshot,
)
from app.services.token_auth import AuthContext


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _auth(email: str = "ops1@buybetter.ng") -> AuthContext:
    return AuthContext(
        user_id=1,
        email=email,
        name="Ops",
        provider_code=None,
        role_codes=("head_ops",),
        permissions=frozenset(),
    )


def _approved_fulfillment_rule(*, store_code: str, channel_code: str | None, area_code: str) -> FulfillmentLogicRule:
    return FulfillmentLogicRule(
        rule_name=f"{area_code} pickup",
        store_code=store_code,
        channel_code=channel_code,
        scope_type="pickup_point",
        area_code=area_code,
        area_label=area_code.replace("_", " ").title(),
        alias_texts=[],
        fulfillment_method_code="store_pickup",
        service_level_codes=[],
        available_day_codes=["mon"],
        pickup_location_code=area_code,
        pickup_location_label=area_code.replace("_", " ").title(),
        approval_status="approved",
        approved_by="system_seed",
        is_active=True,
    )


def _pricing_rule(*, store_code: str, channel_code: str | None, area_code: str, amount: str, approval_status: str = "approved") -> DeliveryPricingRule:
    return DeliveryPricingRule(
        rule_name=f"{area_code} price",
        store_code=store_code,
        channel_code=channel_code,
        scope_type="pickup_point",
        area_code=area_code,
        area_label=area_code.replace("_", " ").title(),
        fulfillment_method_code="store_pickup",
        service_level_code=None,
        customer_charge_amount=Decimal(amount),
        currency_code="NGN",
        priority=100,
        approval_status=approval_status,
        approved_by="system_seed" if approval_status == "approved" else None,
        is_active=True,
    )


def _seed_delivery_quote_rows(session: Session) -> tuple[DeliveryPriceRule, DeliveryFallbackRule, SameDayEligibilityPolicy]:
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="uby",
            channel_code="woocommerce",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            is_allowed=True,
            source_note="seed",
        ),
    )
    delivery_rule = create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="uby",
            channel_code="woocommerce",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            priority=20,
            source_note="seed",
        ),
    )
    fallback_rule = create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="uby",
            channel_code="woocommerce",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("3500.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            is_active=True,
            source_note="seed",
        ),
    )
    same_day_policy = create_same_day_eligibility_policy(
        session,
        SameDayEligibilityPolicy(
            store_code="uby",
            channel_code="woocommerce",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="seed",
            is_active=True,
        ),
    )
    session.commit()
    return delivery_rule, fallback_rule, same_day_policy


def test_storefront_config_snapshot_only_includes_rules_for_requested_store_code() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        create_fulfillment_rule(session, _approved_fulfillment_rule(store_code="uby", channel_code=None, area_code="shared_pickup"))
        create_fulfillment_rule(session, _approved_fulfillment_rule(store_code="buybetter_shopify", channel_code="shopify", area_code="shopify_pickup"))
        create_pricing_rule(session, _pricing_rule(store_code="uby", channel_code=None, area_code="shared_pickup", amount="0.00"))
        create_pricing_rule(session, _pricing_rule(store_code="buybetter_shopify", channel_code="shopify", area_code="shopify_pickup", amount="500.00"))
        session.commit()

        woo_snapshot = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        shopify_snapshot = get_storefront_config_snapshot(session, store_code="buybetter_shopify", channel_code="shopify")

        assert {rule.area_code for rule in woo_snapshot.fulfillment_rules} == {"shared_pickup"}
        assert {rule.area_code for rule in woo_snapshot.pricing_rules} == {"shared_pickup"}
        assert {rule.area_code for rule in shopify_snapshot.fulfillment_rules} == {"shopify_pickup"}
        assert {rule.area_code for rule in shopify_snapshot.pricing_rules} == {"shopify_pickup"}


def test_storefront_config_snapshot_reuses_cached_snapshot_for_repeat_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        create_fulfillment_rule(session, _approved_fulfillment_rule(store_code="uby", channel_code=None, area_code="shared_pickup"))
        create_pricing_rule(session, _pricing_rule(store_code="uby", channel_code=None, area_code="shared_pickup", amount="0.00"))
        session.commit()

        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")

        def fail(*args, **kwargs):
            raise AssertionError("cache miss")

        monkeypatch.setattr("app.services.storefront_config_cache.list_fulfillment_rules", fail)
        monkeypatch.setattr("app.services.storefront_config_cache.list_pricing_rules", fail)

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")

        assert second is first


def test_storefront_config_snapshot_can_be_reloaded_from_shared_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeRedis:
        def __init__(self) -> None:
            self.values: dict[str, bytes] = {}

        def get(self, key: str):
            return self.values.get(key)

        def set(self, key: str, value: bytes, ex: int | None = None):
            self.values[key] = value
            return True

        def delete(self, *keys: str):
            for key in keys:
                self.values.pop(key, None)
            return True

        def keys(self, pattern: str):
            if pattern.endswith("*"):
                prefix = pattern[:-1]
                return [key for key in self.values if key.startswith(prefix)]
            return [key for key in self.values if key == pattern]

    with _build_session() as session:
        clear_storefront_config_cache()
        get_settings.cache_clear()
        create_fulfillment_rule(session, _approved_fulfillment_rule(store_code="uby", channel_code=None, area_code="shared_pickup"))
        create_pricing_rule(session, _pricing_rule(store_code="uby", channel_code=None, area_code="shared_pickup", amount="0.00"))
        session.commit()

        fake_redis = FakeRedis()
        monkeypatch.setenv("CART_TITAN_CACHE_REDIS_URL", "redis://cache.internal:6379/0")
        monkeypatch.setattr("app.services.storefront_config_cache._build_redis_client", lambda settings: fake_redis)

        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        clear_in_process_storefront_config_cache()

        def fail(*args, **kwargs):
            raise AssertionError("shared cache miss")

        monkeypatch.setattr("app.services.storefront_config_cache.list_fulfillment_rules", fail)
        monkeypatch.setattr("app.services.storefront_config_cache.list_pricing_rules", fail)

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")

        assert second.store_code == first.store_code
        assert {rule.area_code for rule in second.fulfillment_rules} == {"shared_pickup"}


def test_storefront_config_cache_refreshes_directly_saved_live_price() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        rule = create_pricing_rule(session, _pricing_rule(store_code="uby", channel_code="woocommerce", area_code="lekki_pickup", amount="0.00"))
        session.commit()

        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert {candidate.area_code for candidate in first.pricing_rules} == {"lekki_pickup"}

        updated = update_pricing_rule_draft(
            session,
            auth=_auth(),
            rule_id=str(rule.id),
            payload={
                "rule_name": rule.rule_name,
                "store_code": rule.store_code,
                "scope_type": rule.scope_type,
                "area_code": rule.area_code,
                "area_label": rule.area_label,
                "fulfillment_method_code": rule.fulfillment_method_code,
                "service_level_code": rule.service_level_code,
                "customer_charge_amount": "2500.00",
                "currency_code": rule.currency_code,
                "priority": rule.priority,
                "notes": "edited",
            },
        )
        assert updated["approval_status"] == "approved"

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert [(r.area_code, r.customer_charge_amount) for r in second.pricing_rules] == [("lekki_pickup", Decimal("2500.00"))]


def test_storefront_config_cache_invalidates_when_rule_is_approved_into_live_set() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        rule = create_pricing_rule(session, _pricing_rule(store_code="uby", channel_code="woocommerce", area_code="ikeja_pickup", amount="1000.00", approval_status="draft"))
        session.commit()

        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert first.pricing_rules == ()

        submit_pricing_rule(session, auth=_auth(), rule_id=str(rule.id))
        approve_pricing_rule(session, auth=_auth("ops2@buybetter.ng"), rule_id=str(rule.id))

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert {candidate.area_code for candidate in second.pricing_rules} == {"ikeja_pickup"}


def test_storefront_config_cache_includes_quote_runtime_rule_families_for_requested_store_code() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="buybetter_shopify",
                channel_code="shopify",
                delivery_area_code="shopify_zone",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                is_allowed=True,
                source_note="seed",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="buybetter_shopify",
                channel_code="shopify",
                delivery_area_code="shopify_zone",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("5000.00"),
                currency_code="NGN",
                priority=10,
                source_note="seed",
            ),
        )
        delivery_rule, fallback_rule, same_day_policy = _seed_delivery_quote_rows(session)

        snapshot = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")

        assert {rule.delivery_area_code for rule in snapshot.delivery_price_rules} == {delivery_rule.delivery_area_code}
        assert {rule.state_code for rule in snapshot.delivery_fallback_rules} == {fallback_rule.state_code}
        assert {rule.service_level_code for rule in snapshot.same_day_eligibility_policies} == {same_day_policy.service_level_code}
        assert {rule.delivery_area_code for rule in snapshot.delivery_route_eligibility_rules} == {"agungi"}


def test_storefront_config_cache_invalidates_when_live_delivery_rule_changes() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        delivery_rule, _, _ = _seed_delivery_quote_rows(session)
        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert first.delivery_price_rules[0].customer_charge_amount == Decimal("3000.00")

        update_delivery_rule(
            session,
            auth=_auth(),
            rule_id=str(delivery_rule.id),
            payload={"customer_charge_amount": "4200.00"},
        )

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert second.delivery_price_rules[0].customer_charge_amount == Decimal("4200.00")


def test_storefront_config_cache_invalidates_when_live_fallback_rule_changes() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        _, fallback_rule, _ = _seed_delivery_quote_rows(session)
        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert first.delivery_fallback_rules[0].customer_charge_amount == Decimal("3500.00")

        update_fallback_rule(
            session,
            auth=_auth(),
            rule_id=str(fallback_rule.id),
            payload={"customer_charge_amount": "3900.00"},
        )

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert second.delivery_fallback_rules[0].customer_charge_amount == Decimal("3900.00")


def test_storefront_config_cache_invalidates_when_same_day_policy_changes() -> None:
    with _build_session() as session:
        clear_storefront_config_cache()
        _, _, same_day_policy = _seed_delivery_quote_rows(session)
        first = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert first.same_day_eligibility_policies[0].cutoff_time_local == "11:00"

        update_same_day_policy(
            session,
            auth=_auth(),
            policy_id=str(same_day_policy.id),
            payload={"cutoff_time_local": "12:30"},
        )

        second = get_storefront_config_snapshot(session, store_code="uby", channel_code="woocommerce")
        assert second.same_day_eligibility_policies[0].cutoff_time_local == "12:30"
