from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.repositories.delivery_rules import (
    list_delivery_areas,
    list_delivery_fallback_rules,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    list_same_day_eligibility_policies,
)
from app.services.delivery_quote_parity import QuoteRequest, resolve_normalized_delivery_quote


def build_storefront_rule_verification_report(
    db: Session,
    *,
    store_code: str,
    requested_at: datetime,
    sample_area_codes: list[str] | None = None,
    state_code: str = "LA",
) -> dict:
    areas = [area for area in list_delivery_areas(db) if area.store_code == store_code and area.is_active]
    price_rules = [rule for rule in list_delivery_price_rules(db) if rule.store_code == store_code]
    eligibility_rules = [rule for rule in list_delivery_route_eligibility_rules(db) if rule.store_code == store_code]
    fallback_rules = [rule for rule in list_delivery_fallback_rules(db) if rule.store_code == store_code]
    same_day_policies = [policy for policy in list_same_day_eligibility_policies(db) if policy.store_code == store_code]

    selected_area_codes = _resolve_sample_area_codes(areas, sample_area_codes)
    sample_quotes = [
        _build_area_quote_sample(
            db,
            store_code=store_code,
            delivery_area_code=area_code,
            requested_at=requested_at,
            state_code=state_code,
            price_rules=price_rules,
            eligibility_rules=eligibility_rules,
        )
        for area_code in selected_area_codes
    ]

    fallback_quotes = [
        _build_quote_result(
            db,
            store_code=store_code,
            delivery_area_code=None,
            state_code=state_code,
            service_level_code=service_level_code,
            requested_at=requested_at,
        )
        for service_level_code in _available_fallback_levels(fallback_rules)
    ]

    return {
        "store_code": store_code,
        "requested_at": requested_at.isoformat(),
        "counts": {
            "delivery_areas": len(areas),
            "delivery_route_eligibility_rules": len(eligibility_rules),
            "delivery_price_rules": len(price_rules),
            "delivery_fallback_rules": len(fallback_rules),
            "same_day_eligibility_policies": len(same_day_policies),
        },
        "sample_area_codes": selected_area_codes,
        "sample_quotes": sample_quotes,
        "fallback_quotes": fallback_quotes,
    }


def _resolve_sample_area_codes(areas, requested_area_codes: list[str] | None) -> list[str]:
    if requested_area_codes:
        requested = {code.strip() for code in requested_area_codes if code and code.strip()}
        return [area.delivery_area_code for area in areas if area.delivery_area_code in requested]
    return [area.delivery_area_code for area in sorted(areas, key=lambda area: area.city_label.lower())[:3]]


def _build_area_quote_sample(
    db: Session,
    *,
    store_code: str,
    delivery_area_code: str,
    requested_at: datetime,
    state_code: str,
    price_rules: list,
    eligibility_rules: list,
) -> dict:
    service_levels = _available_area_levels(
        delivery_area_code=delivery_area_code,
        price_rules=price_rules,
        eligibility_rules=eligibility_rules,
    )
    return {
        "delivery_area_code": delivery_area_code,
        "quotes": [
            _build_quote_result(
                db,
                store_code=store_code,
                delivery_area_code=delivery_area_code,
                state_code=state_code,
                service_level_code=service_level_code,
                requested_at=requested_at,
            )
            for service_level_code in service_levels
        ],
    }


def _available_area_levels(*, delivery_area_code: str, price_rules: list, eligibility_rules: list) -> list[str]:
    allowed = {
        rule.service_level_code
        for rule in eligibility_rules
        if rule.delivery_area_code == delivery_area_code and rule.fulfillment_method_code == "delivery" and rule.is_allowed
    }
    priced = {
        rule.service_level_code
        for rule in price_rules
        if rule.delivery_area_code == delivery_area_code and rule.fulfillment_method_code == "delivery"
    }
    levels = [level for level in ("same_day", "standard", "extended") if level in allowed and level in priced]
    return levels


def _available_fallback_levels(fallback_rules: list) -> list[str]:
    available = {
        rule.service_level_code
        for rule in fallback_rules
        if rule.fulfillment_method_code == "delivery" and rule.requires_unresolved_area
    }
    return [level for level in ("same_day", "standard", "extended") if level in available]


def _build_quote_result(
    db: Session,
    *,
    store_code: str,
    delivery_area_code: str | None,
    state_code: str,
    service_level_code: str,
    requested_at: datetime,
) -> dict:
    outcome = resolve_normalized_delivery_quote(
        db,
        QuoteRequest(
            store_code=store_code,
            delivery_area_code=delivery_area_code,
            state_code=state_code,
            fulfillment_method_code="delivery",
            service_level_code=service_level_code,
            requested_at=requested_at,
        ),
    )
    return {
        "delivery_area_code": delivery_area_code,
        "service_level_code": service_level_code,
        "status": outcome.status,
        "customer_charge_amount": f"{outcome.customer_charge_amount:.2f}" if outcome.customer_charge_amount is not None else None,
        "matched_source": outcome.matched_source,
        "reason_code": outcome.reason_code,
    }
