from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import re
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import DeliveryArea, DeliveryAreaAlias, FreeDeliveryPolicy
from app.config import get_settings
from app.schemas.storefront import WooQuoteRequest
from app.services.delivery_quote_parity import QuoteRequest, resolve_normalized_delivery_quote
from app.services.fallback_rules_workspace import ensure_seeded_fallback_rules_workspace
from app.services.reference_geography import NIGERIA_REFERENCE_STATES
from app.services.same_day_policy_workspace import ensure_seeded_same_day_policy_workspace
from app.services.service_levels import canonical_service_level_code, compatible_service_level_codes
from app.services.settings_workspace import ensure_seeded_settings_workspace
from app.services.storefront_config_cache import get_storefront_config_snapshot


DEFAULT_FREE_DELIVERY_THRESHOLD_AMOUNT = Decimal("120000.00")
INTERSTATE_ABC_PREFERRED_STATES = frozenset({"KW", "OG", "ON"})
INTERSTATE_ABC_STANDARD_CHARGE_AMOUNT = Decimal("6500.00")
INTERSTATE_ABC_PREFERRED_CHARGE_AMOUNT = Decimal("5500.00")
INTERSTATE_FEZ_ZONE_CHARGE_AMOUNTS = {
    "north_central": Decimal("7750.00"),
    "north_west": Decimal("7750.00"),
    "north_east": Decimal("7750.00"),
    "south_east": Decimal("6500.00"),
    "south_south": Decimal("6500.00"),
    "south_west": Decimal("5500.00"),
}
REFERENCE_STATE_ZONE_CODES = {
    "AB": "south_east",
    "AD": "north_east",
    "AK": "south_south",
    "AN": "south_east",
    "BA": "north_east",
    "BE": "north_central",
    "BO": "north_east",
    "BY": "south_south",
    "CR": "south_south",
    "DE": "south_south",
    "EB": "south_east",
    "ED": "south_south",
    "EK": "south_west",
    "EN": "south_east",
    "FC": "north_central",
    "GO": "north_east",
    "IM": "south_east",
    "JI": "north_west",
    "KD": "north_west",
    "KE": "north_west",
    "KN": "north_west",
    "KO": "north_central",
    "KT": "north_west",
    "KW": "north_central",
    "LA": "south_west",
    "NA": "north_central",
    "NI": "north_central",
    "OG": "south_west",
    "ON": "south_west",
    "OS": "south_west",
    "OY": "south_west",
    "PL": "north_central",
    "RI": "south_south",
    "SO": "north_west",
    "TA": "north_east",
    "YO": "north_east",
    "ZA": "north_west",
}
REFERENCE_STATE_NAME_CODES = {
    re.sub(r"[^a-z0-9]+", " ", row["state_name"].strip().lower()).strip(): row["state_code"]
    for row in NIGERIA_REFERENCE_STATES
}
REFERENCE_STATE_NAME_CODES.update(
    {
        "abuja": "FC",
        "fct": "FC",
        "federal capital territory": "FC",
    }
)
ABUJA_CITY_ALIASES = frozenset(
    {
        "abaji",
        "abuja municipal",
        "abuja municipal area council",
        "amac",
        "apo",
        "asokoro",
        "bwari",
        "dawaki",
        "dei-dei",
        "durumi",
        "federal capital territory",
        "galadimawa",
        "garki",
        "gudu",
        "guzape",
        "gwagwalada",
        "gwarinpa",
        "gwarimpa",
        "jabi",
        "jahi",
        "jikwoyi",
        "kado",
        "karu",
        "karsana",
        "katampe",
        "kuje",
        "kubwa",
        "kwali",
        "life camp",
        "lokogoma",
        "lugbe",
        "maitama",
        "mpape",
        "nyanya",
        "utako",
        "wuse",
        "wuye",
    }
)


@dataclass(frozen=True)
class ResolvedArea:
    delivery_area_code: str | None
    delivery_area_label: str | None
    state_code: str | None
    zone_group_code: str | None
    resolution_source: str


@dataclass(frozen=True)
class FreeDeliveryDecision:
    is_enabled: bool
    threshold_amount: Decimal
    currency_code: str
    source: str
    policy_id: str | None
    inactive_reason: str | None


def build_woo_quote(db: Session, payload: WooQuoteRequest) -> dict:
    if payload.channel not in {"woocommerce", "shopify"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="channel must be one of: woocommerce, shopify")

    ensure_seeded_settings_workspace(db)
    ensure_seeded_fallback_rules_workspace(db)
    ensure_seeded_same_day_policy_workspace(db)
    snapshot = get_storefront_config_snapshot(db, store_code=payload.store_code, channel_code=payload.channel)
    quote_id = f"qt_{uuid4().hex[:18]}"
    expires_at = datetime.now(UTC) + timedelta(minutes=15)
    area = _resolve_area(snapshot, payload.customer_context.delivery_area_code, payload.customer_context.city_name)
    requested_at = _requested_at(payload.requested_at)
    all_options = []
    all_options.extend(_build_delivery_options(db, snapshot, payload, area, requested_at))
    all_options.extend(_build_pickup_options(snapshot, "store_pickup", payload=payload, area=area))
    all_options.extend(_build_pickup_options(snapshot, "locker_pickup", payload=payload, area=area))
    options = _apply_fulfillment_intent_filter(
        all_options, payload.fulfillment_intent.mode, payload.fulfillment_intent.pickup_location_code, payload.fulfillment_intent.locker_location_code
    )

    allowed_modes = []
    for mode in ("delivery", "store_pickup", "locker_pickup"):
        if any(option["mode"] == mode for option in all_options):
            allowed_modes.append(mode)
    if not options:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "serviceability_unavailable", "message": "No supported fulfillment options are available for this destination.", "retryable": False},
        )
    return {
        "quote_id": quote_id,
        "expires_at": expires_at.isoformat(),
        "allowed_modes": allowed_modes,
        "options": options,
        "messages": [],
        "debug": None,
    }


def _build_delivery_options(
    db: Session,
    snapshot,
    payload: WooQuoteRequest,
    area: ResolvedArea,
    requested_at: datetime,
) -> list[dict]:
    resolved_state_code = _resolve_customer_state_code(payload, area)
    is_interstate = _is_interstate_state(resolved_state_code)
    if is_interstate:
        if get_settings().interstate_provider_rate_card_enabled:
            return _build_interstate_delivery_options(snapshot, payload, area, requested_at)
        return [_build_generic_interstate_delivery_option(snapshot, payload, area, requested_at)]

    delivery_options: list[dict] = []
    price_rules = snapshot.delivery_price_rules
    eligibility_rules = snapshot.delivery_route_eligibility_rules
    fallback_rules = snapshot.delivery_fallback_rules
    same_day_policies = snapshot.same_day_eligibility_policies
    for service_level_code in _delivery_service_level_codes(is_interstate=is_interstate):
        outcome = resolve_normalized_delivery_quote(
            db,
            QuoteRequest(
                store_code=payload.store_code,
                delivery_area_code=area.delivery_area_code,
                state_code=resolved_state_code,
                fulfillment_method_code="delivery",
                service_level_code=service_level_code,
                requested_at=requested_at,
                channel_code=payload.channel,
            ),
        )
        if outcome.status != "priced" or outcome.customer_charge_amount is None:
            continue
        resolved_area_code = area.delivery_area_code or (
            "zone_fallback" if outcome.matched_source == "zone_fallback" else "state_fallback"
        )
        option_code = f"delivery.{service_level_code}.{resolved_area_code}"
        pricing_service_level_code = _pricing_service_level_code(service_level_code, is_interstate=is_interstate)
        price_rule = _find_price_rule(price_rules, payload.store_code, area.delivery_area_code, "delivery", pricing_service_level_code)
        eligibility_rule = _find_eligibility_rule(
            eligibility_rules, payload.store_code, area.delivery_area_code, "delivery", pricing_service_level_code
        )
        fallback_rule = _find_fallback_rule(
            fallback_rules, payload.store_code, resolved_state_code, "delivery", pricing_service_level_code
        )
        same_day_policy = _find_same_day_policy(same_day_policies, payload.store_code, pricing_service_level_code)
        charge_amount, free_delivery_metadata = _apply_free_delivery_threshold(
            payload=payload,
            customer_charge_amount=outcome.customer_charge_amount,
            snapshot=snapshot,
            requested_at=requested_at,
            destination_state_code=resolved_state_code,
        )
        delivery_options.append(
            {
                "option_code": option_code,
                "mode": "delivery",
                "label": _delivery_option_label(service_level_code, is_interstate=is_interstate),
                "checkout_delivery_charge_amount": int(charge_amount),
                "currency": payload.currency,
                "pickup_location_code": None,
                "locker_location_code": None,
                "service_level_code": service_level_code,
                "provider_hint": None,
                "metadata": {
                    "area_code": area.delivery_area_code,
                    "area_label": area.delivery_area_label,
                    "state_code": resolved_state_code,
                    "coverage_code": _coverage_code_for_delivery_area(area),
                    "zone_group_code": area.zone_group_code,
                    "decision_status": outcome.status,
                    "reason_code": outcome.reason_code,
                    "resolution_source": outcome.matched_source or area.resolution_source,
                    **free_delivery_metadata,
                    "rule_refs": {
                        "price_rule_id": str(price_rule.id) if price_rule else None,
                        "eligibility_rule_id": str(eligibility_rule.id) if eligibility_rule else None,
                        "fallback_rule_id": str(fallback_rule.id) if outcome.matched_source in {"state_fallback", "zone_fallback"} and fallback_rule else None,
                        "same_day_policy_id": str(same_day_policy.id) if same_day_policy else None,
                    },
                },
            }
        )
    return delivery_options


def _build_interstate_delivery_options(snapshot, payload: WooQuoteRequest, area: ResolvedArea, requested_at: datetime) -> list[dict]:
    state_code = _resolve_customer_state_code(payload, area)
    if state_code is None:
        return []

    area_code = area.delivery_area_code or "interstate"
    zone_code = _resolve_zone_code(snapshot, state_code)
    abc_charge_amount = _interstate_abc_charge_amount(state_code)
    fez_charge_amount = _interstate_fez_charge_amount(zone_code)
    options: list[dict] = []
    for provider_code, provider_name, customer_charge_amount, terminal_pickup in (
        ("abc", "ABC Logistics Terminal Pickup", abc_charge_amount, True),
        ("fez_interstate", "FEZ Delivery", fez_charge_amount, False),
    ):
        charge_amount, free_delivery_metadata = _apply_free_delivery_threshold(
            payload=payload,
            customer_charge_amount=customer_charge_amount,
            snapshot=snapshot,
            requested_at=requested_at,
            destination_state_code=state_code,
        )
        options.append(
            {
                "option_code": f"delivery.extended.{area_code}.{provider_code}",
                "mode": "delivery",
                "label": f"{provider_name} (5-7 working days)",
                "checkout_delivery_charge_amount": int(charge_amount),
                "currency": payload.currency,
                "pickup_location_code": None,
                "locker_location_code": None,
                "service_level_code": "extended",
                "provider_hint": provider_code,
                "metadata": {
                    "area_code": area.delivery_area_code,
                    "area_label": area.delivery_area_label,
                    "state_code": state_code,
                    "coverage_code": _coverage_code_for_delivery_area(area),
                    "zone_group_code": area.zone_group_code,
                    "decision_status": "priced",
                    "reason_code": None,
                    "resolution_source": "interstate_rate_card",
                    "delivery_window_days": "5-7",
                    "terminal_pickup": terminal_pickup,
                    **free_delivery_metadata,
                    "rule_refs": {
                        "price_rule_id": None,
                        "eligibility_rule_id": None,
                        "fallback_rule_id": None,
                        "same_day_policy_id": None,
                    },
                },
            }
        )
    return options


def _build_generic_interstate_delivery_option(snapshot, payload: WooQuoteRequest, area: ResolvedArea, requested_at: datetime) -> dict:
    state_code = _resolve_customer_state_code(payload, area)
    if state_code is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "serviceability_unavailable", "message": "No supported fulfillment options are available for this destination.", "retryable": False},
        )
    area_code = area.delivery_area_code or "interstate"
    zone_code = _resolve_zone_code(snapshot, state_code)
    abc_charge_amount = _interstate_abc_charge_amount(state_code)
    fez_charge_amount = _interstate_fez_charge_amount(zone_code)
    customer_charge_amount = max(abc_charge_amount, fez_charge_amount)
    charge_amount, free_delivery_metadata = _apply_free_delivery_threshold(
        payload=payload,
        customer_charge_amount=customer_charge_amount,
        snapshot=snapshot,
        requested_at=requested_at,
        destination_state_code=state_code,
    )
    return {
        "option_code": f"delivery.extended.{area_code}",
        "mode": "delivery",
        "label": "Interstate Delivery (5-7 working days)",
        "checkout_delivery_charge_amount": int(charge_amount),
        "currency": payload.currency,
        "pickup_location_code": None,
        "locker_location_code": None,
        "service_level_code": "extended",
        "provider_hint": None,
        "metadata": {
            "area_code": area.delivery_area_code,
            "area_label": area.delivery_area_label,
            "state_code": state_code,
            "coverage_code": _coverage_code_for_delivery_area(area),
            "zone_group_code": area.zone_group_code,
            "decision_status": "priced",
            "reason_code": None,
            "resolution_source": "interstate_generic_revert",
            "delivery_window_days": "5-7",
            "terminal_pickup": False,
            **free_delivery_metadata,
            "rule_refs": {
                "price_rule_id": None,
                "eligibility_rule_id": None,
                "fallback_rule_id": None,
                "same_day_policy_id": None,
            },
        },
    }


def _apply_free_delivery_threshold(
    *,
    payload: WooQuoteRequest,
    customer_charge_amount: Decimal,
    snapshot,
    requested_at: datetime,
    destination_state_code: str | None,
) -> tuple[Decimal, dict]:
    subtotal_basis = _cart_free_delivery_basis_amount(payload)
    decision = _resolve_free_delivery_decision(snapshot, requested_at=requested_at)
    threshold = decision.threshold_amount
    is_lagos_destination = _normalized_state_code(destination_state_code) == "LA"
    inactive_reason = decision.inactive_reason
    if decision.is_enabled and not is_lagos_destination:
        inactive_reason = "non_lagos_destination"
    free_delivery_applied = (
        decision.is_enabled
        and is_lagos_destination
        and payload.currency.upper() == decision.currency_code
        and subtotal_basis >= threshold
        and customer_charge_amount > Decimal("0")
    )
    metadata = {
        "free_delivery_applied": free_delivery_applied,
        "free_delivery_threshold_amount": f"{threshold:.2f}",
        "free_delivery_basis": _cart_free_delivery_basis_name(payload),
        "cart_subtotal_amount": f"{_decimal_amount(payload.cart.subtotal_amount):.2f}",
        "cart_discounted_subtotal_amount": f"{_decimal_amount(payload.cart.discounted_subtotal_amount):.2f}"
        if payload.cart.discounted_subtotal_amount is not None
        else None,
        "original_customer_charge_amount": f"{customer_charge_amount:.2f}",
        "delivery_discount_reason": "order_subtotal_threshold" if free_delivery_applied else None,
        "free_delivery_policy_source": decision.source,
        "free_delivery_policy_id": decision.policy_id,
        "free_delivery_policy_enabled": decision.is_enabled,
        "free_delivery_scope": "lagos_only",
        "free_delivery_inactive_reason": inactive_reason,
    }
    if free_delivery_applied:
        return Decimal("0.00"), metadata
    return customer_charge_amount, metadata


def _resolve_free_delivery_decision(snapshot, *, requested_at: datetime) -> FreeDeliveryDecision:
    policy = _preferred_free_delivery_policy(snapshot.free_delivery_policies, channel_code=snapshot.channel_code, requested_at=requested_at)
    if policy is not None:
        inactive_reason = _free_delivery_policy_inactive_reason(policy, requested_at)
        return FreeDeliveryDecision(
            is_enabled=policy.is_enabled and inactive_reason is None,
            threshold_amount=Decimal(policy.threshold_amount),
            currency_code=policy.currency_code.upper(),
            source="settings",
            policy_id=str(policy.id),
            inactive_reason=inactive_reason,
        )

    return FreeDeliveryDecision(
        is_enabled=False,
        threshold_amount=DEFAULT_FREE_DELIVERY_THRESHOLD_AMOUNT,
        currency_code="NGN",
        source="settings",
        policy_id=None,
        inactive_reason="settings_policy_missing",
    )


def _preferred_free_delivery_policy(
    policies: tuple[FreeDeliveryPolicy, ...],
    *,
    channel_code: str | None,
    requested_at: datetime,
) -> FreeDeliveryPolicy | None:
    if not policies:
        return None
    normalized_channel = str(channel_code or "").strip().lower() or None
    scoped_policies = [
        policy
        for policy in policies
        if policy.channel_code is None or (normalized_channel is not None and policy.channel_code == normalized_channel)
    ]
    if not scoped_policies:
        return None
    sorted_policies = sorted(
        scoped_policies,
        key=lambda policy: (
            0 if normalized_channel and policy.channel_code == normalized_channel else 1,
            0 if _free_delivery_policy_inactive_reason(policy, requested_at) is None else 1,
            -_datetime_timestamp(policy.effective_from),
            -_datetime_timestamp(policy.updated_at),
            -_datetime_timestamp(policy.created_at),
        ),
    )
    return sorted_policies[0]


def _datetime_timestamp(value: datetime | None) -> float:
    if value is None:
        return 0
    return _aware_datetime(value).timestamp()


def _free_delivery_policy_inactive_reason(policy: FreeDeliveryPolicy, requested_at: datetime) -> str | None:
    if not policy.is_enabled:
        return "settings_disabled"
    if policy.effective_from and requested_at < _aware_datetime(policy.effective_from):
        return "before_effective_from"
    if policy.effective_to and requested_at > _aware_datetime(policy.effective_to):
        return "after_effective_to"
    return None


def _aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _cart_free_delivery_basis_amount(payload: WooQuoteRequest) -> Decimal:
    if payload.cart.discounted_subtotal_amount is not None:
        return _decimal_amount(payload.cart.discounted_subtotal_amount)
    return _decimal_amount(payload.cart.subtotal_amount)


def _cart_free_delivery_basis_name(payload: WooQuoteRequest) -> str:
    if payload.cart.discounted_subtotal_amount is not None:
        return "cart_discounted_subtotal_amount"
    return "cart_subtotal_amount"


def _decimal_amount(value) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value))


def _delivery_service_level_codes(*, is_interstate: bool) -> tuple[str, ...]:
    if is_interstate:
        return ("extended",)
    return ("same_day", "standard", "extended")


def _pricing_service_level_code(service_level_code: str, *, is_interstate: bool) -> str:
    if is_interstate and service_level_code == "extended":
        return "standard"
    return service_level_code


def _is_interstate_state(state_code: str | None) -> bool:
    normalized_state = _normalized_state_code(state_code) or ""
    return bool(normalized_state and normalized_state != "LA")


def _normalized_state_code(state_code: str | None) -> str | None:
    normalized_state = str(state_code or "").strip().upper()
    if normalized_state in REFERENCE_STATE_ZONE_CODES:
        return normalized_state
    normalized_name = _normalize(state_code)
    if normalized_name in REFERENCE_STATE_NAME_CODES:
        return REFERENCE_STATE_NAME_CODES[normalized_name]
    if normalized_name.endswith(" state") and normalized_name[:-6] in REFERENCE_STATE_NAME_CODES:
        return REFERENCE_STATE_NAME_CODES[normalized_name[:-6]]
    return normalized_state or None


def _resolve_customer_state_code(payload: WooQuoteRequest, area: ResolvedArea) -> str | None:
    return _normalized_state_code(payload.customer_context.state_code or area.state_code or payload.customer_context.state_name)


def _delivery_option_label(service_level_code: str, *, is_interstate: bool = False) -> str:
    if is_interstate and service_level_code == "extended":
        return "Interstate Delivery (5-7 working days)"
    labels = {
        "same_day": "Same-day Delivery",
        "standard": "Standard Delivery (2-3 business days)",
        "extended": "Extended Delivery (3-5 business days)",
    }
    return labels.get(service_level_code, f"{service_level_code.replace('_', ' ').title()} Delivery")


def _build_pickup_options(snapshot, mode: str, *, payload: WooQuoteRequest, area: ResolvedArea) -> list[dict]:
    rules = _select_preferred_rules(
        (
            rule
            for rule in snapshot.fulfillment_rules
            if rule.fulfillment_method_code == mode and _pickup_rule_matches_customer_context(rule, mode=mode, payload=payload, area=area)
        ),
        key_builder=lambda rule: (rule.fulfillment_method_code, rule.pickup_location_code or rule.area_code or rule.rule_name),
    )
    pricing = _select_preferred_rules(
        (
            rule
            for rule in snapshot.pricing_rules
            if rule.fulfillment_method_code == mode
        ),
        key_builder=lambda rule: (rule.fulfillment_method_code, rule.area_code, rule.service_level_code),
    )
    pricing_map = {
        (rule.store_code, rule.area_code, rule.fulfillment_method_code, rule.service_level_code): rule
        for rule in pricing
    }
    options: list[dict] = []
    for rule in rules:
        price = pricing_map.get((rule.store_code, rule.area_code, rule.fulfillment_method_code, None))
        location_code = rule.pickup_location_code or rule.area_code
        option_code = f"{mode}.{location_code}"
        options.append(
            {
                "option_code": option_code,
                "mode": mode,
                "label": rule.area_label,
                "checkout_delivery_charge_amount": int(price.customer_charge_amount) if price else 0,
                "currency": price.currency_code if price else "NGN",
                "pickup_location_code": location_code if mode == "store_pickup" else None,
                "locker_location_code": location_code if mode == "locker_pickup" else None,
                "service_level_code": "pickup" if mode == "store_pickup" else "locker",
                "provider_hint": rule.provider_code,
                "metadata": {
                    "area_code": rule.area_code,
                    "area_label": rule.area_label,
                    "decision_status": "priced",
                    "reason_code": None,
                    "resolution_source": "pickup_point",
                    "provider_location_id": rule.provider_location_id,
                    "provider_location_label": rule.provider_location_label,
                    "provider_location_address": rule.provider_location_address,
                    "rule_refs": {
                        "fulfillment_rule_id": str(rule.id),
                        "pricing_rule_id": str(price.id) if price else None,
                    },
                },
            }
        )
    return options


def _pickup_rule_matches_customer_context(rule, *, mode: str, payload: WooQuoteRequest, area: ResolvedArea) -> bool:
    if mode != "locker_pickup":
        return True

    location_code = str(rule.pickup_location_code or rule.area_code or "").strip().lower()
    is_abuja_locker = location_code.startswith("abuja_")
    wants_abuja_locker = _customer_context_is_abuja(payload, area)
    if wants_abuja_locker:
        return is_abuja_locker
    return not is_abuja_locker


def _customer_context_is_abuja(payload: WooQuoteRequest, area: ResolvedArea) -> bool:
    state_code = _normalized_state_code(payload.customer_context.state_code or area.state_code)
    if state_code in {"FC", "FCT", "ABJ"}:
        return True
    state_name = _normalize(payload.customer_context.state_name)
    city_name = _normalize(payload.customer_context.city_name)
    area_label = _normalize(area.delivery_area_label)
    return (
        "fct" in state_name
        or "abuja" in state_name
        or "federal capital territory" in state_name
        or "abuja" in city_name
        or "fct" in city_name
        or city_name in ABUJA_CITY_ALIASES
        or "abuja" in area_label
        or "fct" in area_label
        or area_label in ABUJA_CITY_ALIASES
    )


def _resolve_area(snapshot, delivery_area_code: str | None, city_name: str | None) -> ResolvedArea:
    areas = list(snapshot.delivery_areas)
    aliases = list(snapshot.delivery_area_aliases)
    by_code = {area.delivery_area_code: area for area in areas}
    if delivery_area_code and delivery_area_code in by_code:
        area = by_code[delivery_area_code]
        return ResolvedArea(
            delivery_area_code=area.delivery_area_code,
            delivery_area_label=area.city_label,
            state_code=area.state_code,
            zone_group_code=area.zone_group_code,
            resolution_source="explicit_area",
        )
    normalized_area_code = _normalize(delivery_area_code)
    if normalized_area_code:
        for area in areas:
            if _normalize(area.delivery_area_code) == normalized_area_code:
                return ResolvedArea(
                    delivery_area_code=area.delivery_area_code,
                    delivery_area_label=area.city_label,
                    state_code=area.state_code,
                    zone_group_code=area.zone_group_code,
                    resolution_source="explicit_area",
                )
    normalized_city = _normalize(city_name)
    if normalized_city:
        for area in areas:
            if _normalize(area.city_label) == normalized_city or _normalize(area.delivery_area_code) == normalized_city:
                return ResolvedArea(
                    delivery_area_code=area.delivery_area_code,
                    delivery_area_label=area.city_label,
                    state_code=area.state_code,
                    zone_group_code=area.zone_group_code,
                    resolution_source="explicit_area",
                )
        for alias in aliases:
            if _normalize(alias.alias_text) == normalized_city and alias.delivery_area_code in by_code:
                area = by_code[alias.delivery_area_code]
                return ResolvedArea(
                    delivery_area_code=area.delivery_area_code,
                    delivery_area_label=area.city_label,
                    state_code=area.state_code,
                    zone_group_code=area.zone_group_code,
                    resolution_source="alias",
                )
    return ResolvedArea(
        delivery_area_code=None,
        delivery_area_label=None,
        state_code=None,
        zone_group_code=None,
        resolution_source="lagos_fallback",
    )


def _coverage_code_for_delivery_area(area: ResolvedArea) -> str | None:
    if not area.delivery_area_code:
        return None
    if area.zone_group_code in {"lagos_mainland", "lagos_island", "interstate", "international"}:
        return area.zone_group_code
    return "interstate"


def _resolve_zone_code(snapshot, state_code: str) -> str:
    normalized_state = _normalized_state_code(state_code) or ""
    for row in snapshot.reference_states:
        if row.state_code == normalized_state and row.is_active and row.geopolitical_zone_code:
            return row.geopolitical_zone_code
    return REFERENCE_STATE_ZONE_CODES.get(normalized_state, "north_central")


def _interstate_abc_charge_amount(state_code: str) -> Decimal:
    if state_code in INTERSTATE_ABC_PREFERRED_STATES:
        return INTERSTATE_ABC_PREFERRED_CHARGE_AMOUNT
    return INTERSTATE_ABC_STANDARD_CHARGE_AMOUNT


def _interstate_fez_charge_amount(zone_code: str) -> Decimal:
    return INTERSTATE_FEZ_ZONE_CHARGE_AMOUNTS.get(zone_code, Decimal("7750.00"))


def _normalize(value: str | None) -> str:
    lowered = str(value or "").strip().lower()
    lowered = re.sub(r"[^a-z0-9]+", " ", lowered)
    return " ".join(lowered.split())


def _requested_at(raw_value: str | None) -> datetime:
    if not raw_value:
        return datetime.now(UTC)
    parsed = datetime.fromisoformat(str(raw_value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _apply_fulfillment_intent_filter(
    options: list[dict], mode: str | None, pickup_location_code: str | None, locker_location_code: str | None
) -> list[dict]:
    normalized_mode = str(mode or "").strip()
    if normalized_mode not in {"delivery", "store_pickup", "locker_pickup"}:
        return options
    filtered = [option for option in options if option.get("mode") == normalized_mode]
    if normalized_mode == "store_pickup" and pickup_location_code:
        narrowed = [option for option in filtered if option.get("pickup_location_code") == pickup_location_code]
        return narrowed or filtered
    if normalized_mode == "locker_pickup" and locker_location_code:
        narrowed = [option for option in filtered if option.get("locker_location_code") == locker_location_code]
        return narrowed or filtered
    return filtered


def _find_price_rule(rules, store_code: str, area_code: str | None, fulfillment_method_code: str, service_level_code: str | None):
    matching_codes = compatible_service_level_codes(service_level_code)
    return _select_storefront_rule(
        [
            rule
            for rule in rules
            if (
                rule.store_code == store_code
                and rule.delivery_area_code == area_code
                and rule.fulfillment_method_code == fulfillment_method_code
                and canonical_service_level_code(rule.service_level_code) in matching_codes
            )
        ],
        tie_breaker=lambda rule: rule.priority,
    )


def _find_eligibility_rule(rules, store_code: str, area_code: str | None, fulfillment_method_code: str, service_level_code: str | None):
    matching_codes = compatible_service_level_codes(service_level_code)
    return _select_storefront_rule(
        [
            rule
            for rule in rules
            if (
                rule.store_code == store_code
                and rule.delivery_area_code == area_code
                and rule.fulfillment_method_code == fulfillment_method_code
                and canonical_service_level_code(rule.service_level_code) in matching_codes
            )
        ],
    )


def _find_fallback_rule(rules, store_code: str, state_code: str | None, fulfillment_method_code: str, service_level_code: str | None):
    matching_codes = compatible_service_level_codes(service_level_code)
    return _select_storefront_rule(
        [
            rule
            for rule in rules
            if (
                rule.store_code == store_code
                and rule.fulfillment_method_code == fulfillment_method_code
                and canonical_service_level_code(rule.service_level_code) in matching_codes
                and (
                    (rule.state_code is not None and rule.state_code == state_code)
                    or (rule.state_code is None and rule.geopolitical_zone_code is not None)
                )
            )
        ],
        tie_breaker=lambda rule: 0 if rule.state_code is not None else 1,
    )


def _find_same_day_policy(rules, store_code: str, service_level_code: str | None):
    if service_level_code != "same_day":
        return None
    return _select_storefront_rule(
        [rule for rule in rules if rule.store_code == store_code and rule.service_level_code == service_level_code],
    )


def _select_preferred_rules(rules, *, key_builder) -> list:
    selected = {}
    for rule in rules:
        key = key_builder(rule)
        current = selected.get(key)
        if current is None:
            selected[key] = rule
            continue
        selected[key] = _prefer_rule(current, rule)
    return list(selected.values())


def _prefer_rule(current, candidate):
    current_score = _legacy_channel_rank(getattr(current, "channel_code", None))
    candidate_score = _legacy_channel_rank(getattr(candidate, "channel_code", None))
    return candidate if candidate_score < current_score else current


def _select_storefront_rule(rules: list, tie_breaker=None):
    ranked = []
    for rule in rules:
        score = _legacy_channel_rank(getattr(rule, "channel_code", None))
        ranked.append((score, tie_breaker(rule) if tie_breaker else 0, rule))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1]))
    return ranked[0][2]


def _legacy_channel_rank(rule_channel_code: str | None) -> int:
    normalized_rule = (rule_channel_code or "").strip() or None
    return 0 if normalized_rule is None else 1
