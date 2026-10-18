from datetime import datetime
from decimal import Decimal

import pytest

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import (
    DeliveryArea, DeliveryFallbackRule, DeliveryPriceRule,
    DeliveryRouteEligibility, ReferenceState, SameDayEligibilityPolicy,
)
from app.schemas.storefront import WooQuoteRequest
from app.services.delivery_quote_parity import QuoteRequest, resolve_normalized_delivery_quote
from app.services.storefront_woo_quotes import build_woo_quote


@pytest.fixture
def db():
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as session:
        yield session
    engine.dispose()


def quote(db, *, area=None):
    return build_woo_quote(db, WooQuoteRequest(
        store_code="provenance-test", channel="woocommerce", currency="NGN",
        requested_at="2026-07-13T10:00:00+01:00",
        cart={"subtotal_amount": 10000, "lines": []},
        customer_context={"country_code": "NG", "state_code": "LA", "delivery_area_code": area},
        fulfillment_intent={"mode": "delivery"},
    ))["options"]


def test_zone_fallback_explanation_names_the_zone_that_supplied_the_amount(db):
    db.add(ReferenceState(country_code="NG", state_code="LA", state_name="Lagos", geopolitical_zone_code="south_west"))
    wrong = DeliveryFallbackRule(store_code="provenance-test", geopolitical_zone_code="north_east", fulfillment_method_code="delivery", service_level_code="standard", customer_charge_amount=Decimal("9000"))
    chosen = DeliveryFallbackRule(store_code="provenance-test", geopolitical_zone_code="south_west", fulfillment_method_code="delivery", service_level_code="standard", customer_charge_amount=Decimal("3500"))
    db.add_all([wrong, chosen]); db.commit()
    options = quote(db)
    assert len(options) == 1
    assert options[0]["checkout_delivery_charge_amount"] == 3500
    assert options[0]["metadata"]["rule_refs"] == {
        "price_rule_id": None, "eligibility_rule_id": None,
        "fallback_rule_id": str(chosen.id), "same_day_policy_id": None,
    }


def test_explanation_preserves_existing_cross_channel_price_selection(db):
    db.add(DeliveryArea(store_code="provenance-test", delivery_area_code="test-area", state_code="LA", city_label="Test area"))
    eligibility = DeliveryRouteEligibility(store_code="provenance-test", delivery_area_code="test-area", fulfillment_method_code="delivery", service_level_code="standard", channel_code="shopify", is_allowed=True)
    price = DeliveryPriceRule(store_code="provenance-test", delivery_area_code="test-area", fulfillment_method_code="delivery", service_level_code="standard", channel_code="shopify", customer_charge_amount=Decimal("2750"))
    db.add_all([eligibility, price]); db.commit()
    options = quote(db, area="test-area")
    assert len(options) == 1
    assert options[0]["checkout_delivery_charge_amount"] == 2750
    assert options[0]["metadata"]["rule_refs"]["price_rule_id"] == str(price.id)
    assert options[0]["metadata"]["rule_refs"]["eligibility_rule_id"] == str(eligibility.id)


def test_same_day_explanation_uses_the_policy_that_passed_the_cutoff(db):
    policy = SameDayEligibilityPolicy(store_code="provenance-test", service_level_code="same_day", channel_code="shopify", timezone_name="Africa/Lagos", weekday_numbers=[1], cutoff_time_local="11:00")
    fallback = DeliveryFallbackRule(store_code="provenance-test", state_code="LA", fulfillment_method_code="delivery", service_level_code="same_day", customer_charge_amount=Decimal("4000"))
    db.add_all([policy, fallback]); db.commit()
    options = quote(db)
    assert len(options) == 1
    assert options[0]["checkout_delivery_charge_amount"] == 4000
    assert options[0]["metadata"]["rule_refs"]["same_day_policy_id"] == str(policy.id)
    after_cutoff = resolve_normalized_delivery_quote(db, QuoteRequest(
        store_code="provenance-test", delivery_area_code=None, state_code="LA",
        fulfillment_method_code="delivery", service_level_code="same_day",
        requested_at=datetime.fromisoformat("2026-07-13T12:00:00+01:00"),
    ))
    assert after_cutoff.customer_charge_amount is None
    assert after_cutoff.reason_code == "same_day_cutoff_passed"
