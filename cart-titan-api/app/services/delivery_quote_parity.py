from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.operations import DeliveryArea, DeliveryFallbackRule, DeliveryPriceRule, DeliveryRouteEligibility, SameDayEligibilityPolicy
from app.repositories.delivery_rules import (
    list_delivery_areas,
    list_delivery_fallback_rules,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    list_same_day_eligibility_policies,
)
from app.services.delivery_rule_seed import _read_delivery_rule_workbook
from app.services.reference_geography import resolve_zone_for_state
from app.services.service_levels import canonical_service_level_code, compatible_service_level_codes
from app.services.storefront_scope import UBY_STORE_CODE


@dataclass(frozen=True)
class QuoteRequest:
    store_code: str
    delivery_area_code: str | None
    state_code: str | None
    fulfillment_method_code: str
    service_level_code: str | None
    requested_at: datetime
    channel_code: str | None = None


@dataclass(frozen=True)
class QuoteOutcome:
    status: str
    customer_charge_amount: Decimal | None
    matched_source: str | None
    reason_code: str | None


@dataclass(frozen=True)
class QuoteResolution:
    outcome: QuoteOutcome
    rule_refs: dict[str, str | None]


@dataclass(frozen=True)
class QuoteParityFixture:
    label: str
    request: QuoteRequest
    expected: QuoteOutcome


def build_workbook_active_price_fixtures(workbook_path: str | Path) -> list[QuoteParityFixture]:
    requested_at = datetime.fromisoformat("2026-07-13T10:00:00+01:00")
    fixtures: list[QuoteParityFixture] = []
    for row in _read_delivery_rule_workbook(Path(workbook_path)):
        active_amount = row.new_price_update or row.customer_charge_amount
        fixtures.append(
            QuoteParityFixture(
                label=f"workbook::{row.delivery_area_code}::{row.service_level_code or row.fulfillment_method_code}",
                request=QuoteRequest(
                    store_code=row.store_code,
                    delivery_area_code=row.delivery_area_code,
                    state_code="LA",
                    fulfillment_method_code=row.fulfillment_method_code,
                    service_level_code=row.service_level_code,
                    requested_at=requested_at,
                ),
                expected=QuoteOutcome(
                    status="priced",
                    customer_charge_amount=active_amount,
                    matched_source="explicit_area",
                    reason_code=None,
                ),
            )
        )
    return fixtures


def build_operational_truth_fixtures() -> list[QuoteParityFixture]:
    return [
        QuoteParityFixture(
            label="operational::fallback_same_day_before_cutoff",
            request=QuoteRequest(
                store_code=UBY_STORE_CODE,
                delivery_area_code=None,
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                requested_at=datetime.fromisoformat("2026-07-13T10:30:00+01:00"),
            ),
            expected=QuoteOutcome(
                status="priced",
                customer_charge_amount=Decimal("3500.00"),
                matched_source="fallback",
                reason_code=None,
            ),
        ),
        QuoteParityFixture(
            label="operational::same_day_after_cutoff",
            request=QuoteRequest(
                store_code=UBY_STORE_CODE,
                delivery_area_code="agungi",
                state_code="LA",
                fulfillment_method_code="delivery",
                service_level_code="same_day",
                requested_at=datetime.fromisoformat("2026-07-13T11:30:00+01:00"),
            ),
            expected=QuoteOutcome(
                status="unavailable",
                customer_charge_amount=None,
                matched_source=None,
                reason_code="same_day_cutoff_passed",
            ),
        ),
    ]


def run_quote_parity_check(db: Session, *, fixtures: list[QuoteParityFixture]) -> dict:
    mismatches: list[dict] = []
    for fixture in fixtures:
        actual = resolve_normalized_delivery_quote(db, fixture.request)
        if actual != fixture.expected:
            mismatches.append(
                {
                    "label": fixture.label,
                    "request": _serialize_request(fixture.request),
                    "expected": _serialize_outcome(fixture.expected),
                    "actual": _serialize_outcome(actual),
                }
            )
    return {
        "total": len(fixtures),
        "matched": len(fixtures) - len(mismatches),
        "mismatches": mismatches,
    }


def resolve_normalized_delivery_quote(db: Session, request: QuoteRequest) -> QuoteOutcome:
    return resolve_delivery_quote_with_rules(db, request).outcome


def resolve_delivery_quote_with_rules(db: Session, request: QuoteRequest) -> QuoteResolution:
    request = QuoteRequest(
        store_code=request.store_code,
        delivery_area_code=request.delivery_area_code,
        state_code=request.state_code,
        fulfillment_method_code=request.fulfillment_method_code,
        service_level_code=canonical_service_level_code(request.service_level_code),
        requested_at=request.requested_at,
        channel_code=request.channel_code,
    )
    areas = {(area.store_code, area.delivery_area_code): area for area in list_delivery_areas(db)}
    explicit_area = areas.get((request.store_code, request.delivery_area_code)) if request.delivery_area_code else None
    rule_refs: dict[str, str | None] = {
        "price_rule_id": None,
        "eligibility_rule_id": None,
        "fallback_rule_id": None,
        "same_day_policy_id": None,
    }

    if request.service_level_code == "same_day":
        policy = _find_same_day_policy(db, request)
        rule_refs["same_day_policy_id"] = str(policy.id) if policy else None
        same_day_gate = _evaluate_same_day_gate(request, policy)
        if same_day_gate is not None:
            return QuoteResolution(same_day_gate, rule_refs)

    if explicit_area is not None:
        eligibility = _find_eligibility(db, request)
        rule_refs["eligibility_rule_id"] = str(eligibility.id) if eligibility else None
        if eligibility is None:
            return QuoteResolution(QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="eligibility_missing"), rule_refs)
        if not eligibility.is_allowed:
            return QuoteResolution(QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="delivery_option_blocked"), rule_refs)
        price = _find_explicit_price(db, request)
        rule_refs["price_rule_id"] = str(price.id) if price else None
        if price is None:
            return QuoteResolution(QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="price_missing"), rule_refs)
        return QuoteResolution(QuoteOutcome(
            status="priced",
            customer_charge_amount=price.customer_charge_amount,
            matched_source="explicit_area",
            reason_code=None,
        ), rule_refs)

    fallback = _find_fallback_rule(db, request)
    if fallback is not None:
        rule_refs["fallback_rule_id"] = str(fallback.id)
        return QuoteResolution(QuoteOutcome(
            status="priced",
            customer_charge_amount=fallback.customer_charge_amount,
            matched_source="state_fallback" if fallback.state_code else "zone_fallback",
            reason_code=None,
        ), rule_refs)

    return QuoteResolution(QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="no_matching_rule"), rule_refs)


def _find_same_day_policy(db: Session, request: QuoteRequest) -> SameDayEligibilityPolicy | None:
    matching_codes = compatible_service_level_codes(request.service_level_code)
    return _select_storefront_candidate(
        [
            candidate
            for candidate in list_same_day_eligibility_policies(db)
            if candidate.store_code == request.store_code and candidate.service_level_code in matching_codes
        ],
    )


def _evaluate_same_day_gate(request: QuoteRequest, policy: SameDayEligibilityPolicy | None) -> QuoteOutcome | None:
    if policy is None:
        return QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="same_day_policy_missing")
    local_dt = request.requested_at.astimezone(ZoneInfo(policy.timezone_name))
    if local_dt.isoweekday() not in policy.weekday_numbers:
        return QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="same_day_weekday_blocked")
    cutoff_hour, cutoff_minute = [int(part) for part in policy.cutoff_time_local.split(":", maxsplit=1)]
    if (local_dt.hour, local_dt.minute) > (cutoff_hour, cutoff_minute):
        return QuoteOutcome(status="unavailable", customer_charge_amount=None, matched_source=None, reason_code="same_day_cutoff_passed")
    return None


def _find_eligibility(db: Session, request: QuoteRequest) -> DeliveryRouteEligibility | None:
    matching_codes = compatible_service_level_codes(request.service_level_code)
    return _select_storefront_candidate(
        [
            candidate
            for candidate in list_delivery_route_eligibility_rules(db)
            if (
                candidate.store_code == request.store_code
                and candidate.delivery_area_code == request.delivery_area_code
                and candidate.fulfillment_method_code == request.fulfillment_method_code
                and candidate.service_level_code in matching_codes
            )
        ],
    )


def _find_explicit_price(db: Session, request: QuoteRequest) -> DeliveryPriceRule | None:
    matching_codes = compatible_service_level_codes(request.service_level_code)
    return _select_storefront_candidate(
        [
            candidate
            for candidate in list_delivery_price_rules(db)
            if (
                candidate.store_code == request.store_code
                and candidate.delivery_area_code == request.delivery_area_code
                and candidate.fulfillment_method_code == request.fulfillment_method_code
                and candidate.service_level_code in matching_codes
            )
        ],
        tie_breaker=lambda candidate: candidate.priority,
    )


def _find_fallback_rule(db: Session, request: QuoteRequest) -> DeliveryFallbackRule | None:
    matching_codes = compatible_service_level_codes(request.service_level_code)
    resolved_zone_code = resolve_zone_for_state(db, request.state_code)
    return _select_storefront_candidate(
        [
            candidate
            for candidate in list_delivery_fallback_rules(db)
            if (
                candidate.store_code == request.store_code
                and candidate.fulfillment_method_code == request.fulfillment_method_code
                and candidate.service_level_code in matching_codes
                and candidate.requires_unresolved_area
                and (
                    (candidate.state_code is not None and candidate.state_code == request.state_code)
                    or (
                        candidate.state_code is None
                        and candidate.geopolitical_zone_code is not None
                        and candidate.geopolitical_zone_code == resolved_zone_code
                    )
                )
            )
        ],
        tie_breaker=lambda candidate: 0 if candidate.state_code is not None else 1,
    )


def _select_storefront_candidate(candidates: list, tie_breaker=None):
    ranked = []
    for candidate in candidates:
        tie_value = tie_breaker(candidate) if tie_breaker else 0
        ranked.append((_legacy_channel_rank(getattr(candidate, "channel_code", None)), tie_value, candidate))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1]))
    return ranked[0][2]


def _legacy_channel_rank(candidate_channel_code: str | None) -> int:
    normalized_candidate = (candidate_channel_code or "").strip() or None
    return 0 if normalized_candidate is None else 1


def _serialize_request(request: QuoteRequest) -> dict:
    return {
        "store_code": request.store_code,
        "channel_code": request.channel_code,
        "delivery_area_code": request.delivery_area_code,
        "state_code": request.state_code,
        "fulfillment_method_code": request.fulfillment_method_code,
        "service_level_code": request.service_level_code,
        "requested_at": request.requested_at.isoformat(),
    }


def _serialize_outcome(outcome: QuoteOutcome) -> dict:
    return {
        "status": outcome.status,
        "customer_charge_amount": f"{outcome.customer_charge_amount:.2f}" if outcome.customer_charge_amount is not None else None,
        "matched_source": outcome.matched_source,
        "reason_code": outcome.reason_code,
    }
