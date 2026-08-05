from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import DeliveryArea, DeliveryFallbackRule, DeliveryPriceRule, DeliveryRouteEligibility, SameDayEligibilityPolicy
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_fallback_rule,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_same_day_eligibility_policy,
)
from app.services.storefront_rule_verification import build_storefront_rule_verification_report


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def _seed_uby_rules(session: Session) -> None:
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="agungi",
            store_code="uby",
            state_code="LA",
            city_label="Agungi",
            zone_group_code="dual_option",
            is_active=True,
        ),
    )
    create_delivery_area(
        session,
        DeliveryArea(
            delivery_area_code="lekki_phase_1",
            store_code="uby",
            state_code="LA",
            city_label="Lekki Phase 1",
            zone_group_code="dual_option",
            is_active=True,
        ),
    )
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="uby",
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
            store_code="uby",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            is_allowed=True,
            source_note="seed",
        ),
    )
    create_delivery_route_eligibility(
        session,
        DeliveryRouteEligibility(
            store_code="uby",
            delivery_area_code="lekki_phase_1",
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
            store_code="uby",
            delivery_area_code="agungi",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            priority=20,
            source_note="seed",
        ),
    )
    create_delivery_price_rule(
        session,
        DeliveryPriceRule(
            store_code="uby",
            delivery_area_code="lekki_phase_1",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("2500.00"),
            currency_code="NGN",
            priority=20,
            source_note="seed",
        ),
    )
    create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="uby",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="same_day",
            customer_charge_amount=Decimal("3500.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            is_active=True,
            source_note="seed",
        ),
    )
    create_delivery_fallback_rule(
        session,
        DeliveryFallbackRule(
            store_code="uby",
            state_code="LA",
            fulfillment_method_code="delivery",
            service_level_code="standard",
            customer_charge_amount=Decimal("3000.00"),
            currency_code="NGN",
            requires_unresolved_area=True,
            is_active=True,
            source_note="seed",
        ),
    )
    create_same_day_eligibility_policy(
        session,
        SameDayEligibilityPolicy(
            store_code="uby",
            service_level_code="same_day",
            timezone_name="Africa/Lagos",
            weekday_numbers=[1, 2, 3, 4, 5, 6],
            cutoff_time_local="11:00",
            source_note="seed",
            is_active=True,
        ),
    )
    session.commit()


def test_build_storefront_rule_verification_report_summarizes_counts_and_quotes() -> None:
    with _build_session() as session:
        _seed_uby_rules(session)

        report = build_storefront_rule_verification_report(
            session,
            store_code="uby",
            requested_at=datetime.fromisoformat("2026-07-17T10:00:00+01:00"),
            sample_area_codes=["agungi", "lekki_phase_1"],
        )

        assert report["store_code"] == "uby"
        assert report["counts"] == {
            "delivery_areas": 2,
            "delivery_route_eligibility_rules": 3,
            "delivery_price_rules": 3,
            "delivery_fallback_rules": 2,
            "same_day_eligibility_policies": 1,
        }
        assert report["sample_area_codes"] == ["agungi", "lekki_phase_1"]

        agungi = next(item for item in report["sample_quotes"] if item["delivery_area_code"] == "agungi")
        same_day = next(item for item in agungi["quotes"] if item["service_level_code"] == "same_day")
        standard = next(item for item in agungi["quotes"] if item["service_level_code"] == "standard")
        assert same_day["status"] == "priced"
        assert same_day["customer_charge_amount"] == "4000.00"
        assert standard["customer_charge_amount"] == "3000.00"

        fallback_standard = next(item for item in report["fallback_quotes"] if item["service_level_code"] == "standard")
        assert fallback_standard["status"] == "priced"
        assert fallback_standard["matched_source"] == "state_fallback"
        assert fallback_standard["customer_charge_amount"] == "3000.00"


def test_build_storefront_rule_verification_report_defaults_to_first_three_areas() -> None:
    with _build_session() as session:
        _seed_uby_rules(session)
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="ajah",
                store_code="uby",
                state_code="LA",
                city_label="Ajah",
                zone_group_code="dual_option",
                is_active=True,
            ),
        )
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="uby",
                delivery_area_code="ajah",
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
                delivery_area_code="ajah",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("3200.00"),
                currency_code="NGN",
                priority=20,
                source_note="seed",
            ),
        )
        session.commit()

        report = build_storefront_rule_verification_report(
            session,
            store_code="uby",
            requested_at=datetime.fromisoformat("2026-07-17T10:00:00+01:00"),
        )

        assert report["sample_area_codes"] == ["agungi", "ajah", "lekki_phase_1"]
