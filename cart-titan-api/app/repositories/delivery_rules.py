from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.operations import (
    DeliveryAreaCoverage,
    DeliveryArea,
    DeliveryAreaAlias,
    DeliveryFallbackRule,
    DeliveryPriceRule,
    DeliveryRouteEligibility,
    ReferenceLga,
    ReferenceState,
    SameDayEligibilityPolicy,
)


def create_delivery_area(db: Session, area: DeliveryArea) -> DeliveryArea:
    db.add(area)
    db.flush()
    return area


def list_delivery_areas(db: Session) -> list[DeliveryArea]:
    stmt: Select[tuple[DeliveryArea]] = select(DeliveryArea).order_by(DeliveryArea.city_label.asc())
    return list(db.scalars(stmt))


def create_delivery_area_alias(db: Session, alias: DeliveryAreaAlias) -> DeliveryAreaAlias:
    if not alias.store_code:
        area = db.scalar(
            select(DeliveryArea).where(DeliveryArea.delivery_area_code == alias.delivery_area_code).limit(1)
        )
        if area is not None:
            alias.store_code = area.store_code
    db.add(alias)
    db.flush()
    return alias


def list_delivery_area_aliases(db: Session) -> list[DeliveryAreaAlias]:
    stmt: Select[tuple[DeliveryAreaAlias]] = select(DeliveryAreaAlias).where(DeliveryAreaAlias.is_active.is_(True)).order_by(DeliveryAreaAlias.alias_text.asc())
    return list(db.scalars(stmt))


def create_reference_state(db: Session, state: ReferenceState) -> ReferenceState:
    db.add(state)
    db.flush()
    return state


def list_reference_states(db: Session, *, include_inactive: bool = False) -> list[ReferenceState]:
    stmt: Select[tuple[ReferenceState]] = select(ReferenceState)
    if not include_inactive:
        stmt = stmt.where(ReferenceState.is_active.is_(True))
    stmt = stmt.order_by(ReferenceState.country_code.asc(), ReferenceState.state_name.asc())
    return list(db.scalars(stmt))


def create_reference_lga(db: Session, lga: ReferenceLga) -> ReferenceLga:
    db.add(lga)
    db.flush()
    return lga


def list_reference_lgas(db: Session, *, include_inactive: bool = False) -> list[ReferenceLga]:
    stmt: Select[tuple[ReferenceLga]] = select(ReferenceLga)
    if not include_inactive:
        stmt = stmt.where(ReferenceLga.is_active.is_(True))
    stmt = stmt.order_by(ReferenceLga.state_code.asc(), ReferenceLga.lga_name.asc())
    return list(db.scalars(stmt))


def create_delivery_area_coverage(db: Session, coverage: DeliveryAreaCoverage) -> DeliveryAreaCoverage:
    db.add(coverage)
    db.flush()
    return coverage


def list_delivery_area_coverage_rows(db: Session) -> list[DeliveryAreaCoverage]:
    stmt: Select[tuple[DeliveryAreaCoverage]] = select(DeliveryAreaCoverage).order_by(
        DeliveryAreaCoverage.store_code.asc(),
        DeliveryAreaCoverage.delivery_area_code.asc(),
        DeliveryAreaCoverage.reference_lga_code.asc(),
    )
    return list(db.scalars(stmt))


def create_delivery_route_eligibility(db: Session, rule: DeliveryRouteEligibility) -> DeliveryRouteEligibility:
    db.add(rule)
    db.flush()
    return rule


def list_delivery_route_eligibility_rules(db: Session) -> list[DeliveryRouteEligibility]:
    return list_delivery_route_eligibility_rules_including_retired(db, include_inactive=False)


def list_delivery_route_eligibility_rules_including_retired(
    db: Session, *, include_inactive: bool
) -> list[DeliveryRouteEligibility]:
    stmt: Select[tuple[DeliveryRouteEligibility]] = select(DeliveryRouteEligibility)
    if not include_inactive:
        stmt = stmt.where(DeliveryRouteEligibility.is_active.is_(True))
    stmt = stmt.order_by(
        DeliveryRouteEligibility.delivery_area_code.asc(),
        DeliveryRouteEligibility.fulfillment_method_code.asc(),
        DeliveryRouteEligibility.service_level_code.asc(),
    )
    return list(db.scalars(stmt))


def create_delivery_price_rule(db: Session, rule: DeliveryPriceRule) -> DeliveryPriceRule:
    db.add(rule)
    db.flush()
    return rule


def list_delivery_price_rules(db: Session, *, include_inactive: bool = False) -> list[DeliveryPriceRule]:
    stmt: Select[tuple[DeliveryPriceRule]] = select(DeliveryPriceRule)
    if not include_inactive:
        stmt = stmt.where(DeliveryPriceRule.is_active.is_(True))
    stmt = stmt.order_by(
        DeliveryPriceRule.delivery_area_code.asc(),
        DeliveryPriceRule.fulfillment_method_code.asc(),
        DeliveryPriceRule.service_level_code.asc(),
        DeliveryPriceRule.priority.asc(),
    )
    return list(db.scalars(stmt))


def create_delivery_fallback_rule(db: Session, rule: DeliveryFallbackRule) -> DeliveryFallbackRule:
    db.add(rule)
    db.flush()
    return rule


def list_delivery_fallback_rules(db: Session, *, include_inactive: bool = False) -> list[DeliveryFallbackRule]:
    stmt: Select[tuple[DeliveryFallbackRule]] = select(DeliveryFallbackRule)
    if not include_inactive:
        stmt = stmt.where(DeliveryFallbackRule.is_active.is_(True))
    stmt = stmt.order_by(
        DeliveryFallbackRule.state_code.asc().nulls_last(),
        DeliveryFallbackRule.geopolitical_zone_code.asc().nulls_last(),
        DeliveryFallbackRule.fulfillment_method_code.asc(),
        DeliveryFallbackRule.service_level_code.asc(),
    )
    return list(db.scalars(stmt))


def create_same_day_eligibility_policy(db: Session, policy: SameDayEligibilityPolicy) -> SameDayEligibilityPolicy:
    db.add(policy)
    db.flush()
    return policy


def list_same_day_eligibility_policies(
    db: Session, *, include_inactive: bool = False
) -> list[SameDayEligibilityPolicy]:
    stmt: Select[tuple[SameDayEligibilityPolicy]] = select(SameDayEligibilityPolicy)
    if not include_inactive:
        stmt = stmt.where(SameDayEligibilityPolicy.is_active.is_(True))
    stmt = stmt.order_by(
        SameDayEligibilityPolicy.store_code.asc(),
        SameDayEligibilityPolicy.service_level_code.asc(),
    )
    return list(db.scalars(stmt))


def retire_delivery_price_rule_with_successor(
    db: Session, *, original_rule_id, retired_by: str, successor: DeliveryPriceRule
) -> DeliveryPriceRule:
    original = db.get(DeliveryPriceRule, original_rule_id)
    if original is None:
        raise ValueError("Original delivery price rule not found")
    _retire_row(original, retired_by=retired_by)
    successor.supersedes_rule_id = original.id
    successor.is_active = True
    db.add(successor)
    db.flush()
    return successor


def retire_delivery_route_eligibility_with_successor(
    db: Session, *, original_rule_id, retired_by: str, successor: DeliveryRouteEligibility
) -> DeliveryRouteEligibility:
    original = db.get(DeliveryRouteEligibility, original_rule_id)
    if original is None:
        raise ValueError("Original delivery route eligibility rule not found")
    _retire_row(original, retired_by=retired_by)
    successor.supersedes_rule_id = original.id
    successor.is_active = True
    db.add(successor)
    db.flush()
    return successor


def retire_delivery_fallback_rule_with_successor(
    db: Session, *, original_rule_id, retired_by: str, successor: DeliveryFallbackRule
) -> DeliveryFallbackRule:
    original = db.get(DeliveryFallbackRule, original_rule_id)
    if original is None:
        raise ValueError("Original delivery fallback rule not found")
    _retire_row(original, retired_by=retired_by)
    successor.supersedes_rule_id = original.id
    successor.is_active = True
    db.add(successor)
    db.flush()
    return successor


def retire_same_day_eligibility_policy_with_successor(
    db: Session, *, original_policy_id, retired_by: str, successor: SameDayEligibilityPolicy
) -> SameDayEligibilityPolicy:
    original = db.get(SameDayEligibilityPolicy, original_policy_id)
    if original is None:
        raise ValueError("Original same-day eligibility policy not found")
    _retire_row(original, retired_by=retired_by)
    successor.supersedes_rule_id = original.id
    successor.is_active = True
    db.add(successor)
    db.flush()
    return successor


def _retire_row(row, *, retired_by: str) -> None:
    row.is_active = False
    row.retired_at = datetime.now(UTC)
    row.retired_by = retired_by
