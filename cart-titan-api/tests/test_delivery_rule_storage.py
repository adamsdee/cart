from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.session import build_engine, build_session_factory
from app.models import Base
from app.models.operations import (
    DeliveryArea,
    DeliveryAreaAlias,
    DeliveryFallbackRule,
    DeliveryPriceRule,
    DeliveryRouteEligibility,
    SameDayEligibilityPolicy,
)
from app.repositories.delivery_rules import (
    create_delivery_area,
    create_delivery_area_alias,
    create_delivery_fallback_rule,
    create_delivery_price_rule,
    create_delivery_route_eligibility,
    create_same_day_eligibility_policy,
    list_delivery_areas,
    list_delivery_fallback_rules,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    list_delivery_route_eligibility_rules_including_retired,
    list_same_day_eligibility_policies,
    retire_delivery_fallback_rule_with_successor,
    retire_delivery_price_rule_with_successor,
    retire_delivery_route_eligibility_with_successor,
    retire_same_day_eligibility_policy_with_successor,
)


def _build_session() -> Session:
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    return session_factory()


def test_normalized_delivery_rule_storage_round_trips_canonical_areas_and_rules() -> None:
    with _build_session() as session:
        create_delivery_area(
            session,
            DeliveryArea(
                delivery_area_code="lekki_phase_1",
                store_code="trr",
                state_code="LA",
                city_label="Lekki Phase 1",
                zone_group_code="lagos_island",
                is_active=True,
            ),
        )
        create_delivery_area_alias(
            session,
            DeliveryAreaAlias(
                delivery_area_code="lekki_phase_1",
                alias_text="lekki phase 1",
                alias_type="exact",
                is_active=True,
            ),
        )
        create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                is_allowed=True,
                source_note="TRR shipping options 2 snippet 2026-06-12",
            ),
        )
        create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                customer_charge_amount=Decimal("3000.00"),
                currency_code="NGN",
                priority=100,
                source_note="TRR shipping options 2 snippet 2026-06-12",
            ),
        )
        create_delivery_fallback_rule(
            session,
            DeliveryFallbackRule(
                store_code="trr",
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("3000.00"),
                currency_code="NGN",
                requires_unresolved_area=True,
                source_note="TRR Lagos fallback",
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
                effective_from=datetime(2026, 7, 14, 0, 0, tzinfo=UTC),
            ),
        )
        session.commit()

        areas = list_delivery_areas(session)
        eligibility_rules = list_delivery_route_eligibility_rules(session)
        price_rules = list_delivery_price_rules(session)
        fallback_rules = list_delivery_fallback_rules(session)
        same_day_policies = list_same_day_eligibility_policies(session)

        assert [area.delivery_area_code for area in areas] == ["lekki_phase_1"]
        assert [rule.delivery_area_code for rule in eligibility_rules] == ["lekki_phase_1"]
        assert [rule.delivery_area_code for rule in price_rules] == ["lekki_phase_1"]
        assert [rule.state_code for rule in fallback_rules] == ["LA"]
        assert [policy.cutoff_time_local for policy in same_day_policies] == ["11:00"]


def test_fallback_and_same_day_policy_are_not_stored_as_fake_area_price_rows() -> None:
    with _build_session() as session:
        create_delivery_fallback_rule(
            session,
            DeliveryFallbackRule(
                store_code="trr",
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="extreme",
                customer_charge_amount=Decimal("4500.00"),
                currency_code="NGN",
                requires_unresolved_area=True,
                source_note="TRR Lagos fallback extreme",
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
            ),
        )
        session.commit()

        assert list_delivery_price_rules(session) == []
        assert len(list_delivery_fallback_rules(session)) == 1
        assert len(list_same_day_eligibility_policies(session)) == 1


def test_delivery_price_rule_edits_retire_the_old_row_and_create_a_successor() -> None:
    with _build_session() as session:
        original = create_delivery_price_rule(
            session,
            DeliveryPriceRule(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                customer_charge_amount=Decimal("3000.00"),
                currency_code="NGN",
                priority=100,
                source_note="initial workbook import",
            ),
        )
        session.commit()

        successor = retire_delivery_price_rule_with_successor(
            session,
            original_rule_id=original.id,
            retired_by="ops1@buybetter.ng",
            successor=DeliveryPriceRule(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                customer_charge_amount=Decimal("3500.00"),
                currency_code="NGN",
                priority=100,
                source_note="fuel price update",
            ),
        )
        session.commit()

        active_rules = list_delivery_price_rules(session)
        all_rules = list_delivery_price_rules(session, include_inactive=True)

        assert [rule.customer_charge_amount for rule in active_rules] == [Decimal("3500.00")]
        assert len(all_rules) == 2
        retired_rule = next(rule for rule in all_rules if rule.id == original.id)
        assert retired_rule.is_active is False
        assert retired_rule.retired_at is not None
        assert retired_rule.retired_by == "ops1@buybetter.ng"
        assert successor.supersedes_rule_id == original.id
        assert successor.is_active is True


def test_fallback_and_same_day_policy_edits_preserve_retired_history() -> None:
    with _build_session() as session:
        fallback = create_delivery_fallback_rule(
            session,
            DeliveryFallbackRule(
                store_code="trr",
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("3000.00"),
                currency_code="NGN",
                requires_unresolved_area=True,
                source_note="initial fallback",
            ),
        )
        policy = create_same_day_eligibility_policy(
            session,
            SameDayEligibilityPolicy(
                store_code="trr",
                service_level_code="same_day",
                timezone_name="Africa/Lagos",
                weekday_numbers=[1, 2, 3, 4, 5, 6],
                cutoff_time_local="11:00",
                source_note="initial cutoff",
            ),
        )
        session.commit()

        retire_delivery_fallback_rule_with_successor(
            session,
            original_rule_id=fallback.id,
            retired_by="ops1@buybetter.ng",
            successor=DeliveryFallbackRule(
                store_code="trr",
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="standard",
                customer_charge_amount=Decimal("3250.00"),
                currency_code="NGN",
                requires_unresolved_area=True,
                source_note="fallback uplift",
            ),
        )
        retire_same_day_eligibility_policy_with_successor(
            session,
            original_policy_id=policy.id,
            retired_by="ops1@buybetter.ng",
            successor=SameDayEligibilityPolicy(
                store_code="trr",
                service_level_code="same_day",
                timezone_name="Africa/Lagos",
                weekday_numbers=[1, 2, 3, 4, 5, 6],
                cutoff_time_local="12:00",
                source_note="extended cutoff",
            ),
        )
        session.commit()

        active_fallback = list_delivery_fallback_rules(session)
        all_fallback = list_delivery_fallback_rules(session, include_inactive=True)
        active_policies = list_same_day_eligibility_policies(session)
        all_policies = list_same_day_eligibility_policies(session, include_inactive=True)

        assert [rule.customer_charge_amount for rule in active_fallback] == [Decimal("3250.00")]
        assert [policy.cutoff_time_local for policy in active_policies] == ["12:00"]
        assert len(all_fallback) == 2
        assert len(all_policies) == 2
        assert any(rule.is_active is False for rule in all_fallback)
        assert any(policy.is_active is False for policy in all_policies)


def test_delivery_route_eligibility_edits_preserve_retired_history() -> None:
    with _build_session() as session:
        original = create_delivery_route_eligibility(
            session,
            DeliveryRouteEligibility(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                is_allowed=True,
                source_note="initial workbook import",
            ),
        )
        session.commit()

        successor = retire_delivery_route_eligibility_with_successor(
            session,
            original_rule_id=original.id,
            retired_by="ops1@buybetter.ng",
            successor=DeliveryRouteEligibility(
                store_code="trr",
                delivery_area_code="lekki_phase_1",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                is_allowed=False,
                source_note="temporarily disable route",
            ),
        )
        session.commit()

        active_rules = list_delivery_route_eligibility_rules(session)
        all_rules = list_delivery_route_eligibility_rules_including_retired(session, include_inactive=True)

        assert [rule.is_allowed for rule in active_rules] == [False]
        assert len(all_rules) == 2
        retired_rule = next(rule for rule in all_rules if rule.id == original.id)
        assert retired_rule.is_active is False
        assert retired_rule.retired_at is not None
        assert retired_rule.retired_by == "ops1@buybetter.ng"
        assert successor.supersedes_rule_id == original.id
        assert successor.is_active is True
