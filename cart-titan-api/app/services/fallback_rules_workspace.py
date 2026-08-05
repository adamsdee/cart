from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.operations import DeliveryFallbackRule
from app.repositories.delivery_rules import (
    create_delivery_fallback_rule,
    list_delivery_fallback_rules,
    retire_delivery_fallback_rule_with_successor,
)
from app.services.reference_geography import ensure_seeded_reference_states
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.storefront_scope import UBY_STORE_CODE
from app.services.token_auth import AuthContext

SERVICE_LEVEL_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "same_day", "label": "Same-day"},
    {"value": "standard", "label": "Standard"},
    {"value": "extended", "label": "Extended"},
)
CURRENCY_OPTIONS: tuple[dict[str, str], ...] = ({"value": "NGN", "label": "NGN"},)

SEEDED_FALLBACK_RULES: tuple[dict[str, object], ...] = (
    {
        "store_code": UBY_STORE_CODE,
        "state_code": "LA",
        "geopolitical_zone_code": None,
        "fulfillment_method_code": "delivery",
        "service_level_code": "same_day",
        "customer_charge_amount": Decimal("3500.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded from legacy Lagos unresolved-area fallback.",
    },
    {
        "store_code": UBY_STORE_CODE,
        "state_code": "LA",
        "geopolitical_zone_code": None,
        "fulfillment_method_code": "delivery",
        "service_level_code": "standard",
        "customer_charge_amount": Decimal("3000.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded from legacy Lagos unresolved-area fallback.",
    },
    {
        "store_code": UBY_STORE_CODE,
        "state_code": "LA",
        "geopolitical_zone_code": None,
        "fulfillment_method_code": "delivery",
        "service_level_code": "extended",
        "customer_charge_amount": Decimal("4500.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded from legacy Lagos unresolved-area fallback.",
    },
    {
        "store_code": UBY_STORE_CODE,
        "state_code": None,
        "geopolitical_zone_code": "south_west",
        "fulfillment_method_code": "delivery",
        "service_level_code": "same_day",
        "customer_charge_amount": Decimal("3500.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded South-West regional fallback.",
    },
    {
        "store_code": UBY_STORE_CODE,
        "state_code": None,
        "geopolitical_zone_code": "south_west",
        "fulfillment_method_code": "delivery",
        "service_level_code": "standard",
        "customer_charge_amount": Decimal("3000.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded South-West regional fallback.",
    },
    {
        "store_code": UBY_STORE_CODE,
        "state_code": None,
        "geopolitical_zone_code": "south_west",
        "fulfillment_method_code": "delivery",
        "service_level_code": "extended",
        "customer_charge_amount": Decimal("4500.00"),
        "currency_code": "NGN",
        "requires_unresolved_area": True,
        "source_note": "Seeded South-West regional fallback.",
    },
)


def ensure_seeded_fallback_rules_workspace(db: Session) -> int:
    ensure_seeded_reference_states(db)
    if list_delivery_fallback_rules(db):
        return 0
    for spec in SEEDED_FALLBACK_RULES:
        create_delivery_fallback_rule(db, DeliveryFallbackRule(is_active=True, **spec))
    db.commit()
    return len(SEEDED_FALLBACK_RULES)


def get_fallback_rule_meta() -> dict:
    return {
        "service_level_options": list(SERVICE_LEVEL_OPTIONS),
        "currency_options": list(CURRENCY_OPTIONS),
        "scope_type_options": [
            {"value": "state", "label": "State fallback"},
            {"value": "zone", "label": "Regional zone fallback"},
        ],
    }


def list_fallback_rule_directory(db: Session) -> list[dict]:
    active_rules = list_delivery_fallback_rules(db)
    all_rules = list_delivery_fallback_rules(db, include_inactive=True)
    rules_by_id = {rule.id: rule for rule in all_rules}
    history_counts = _history_counts(all_rules)
    items = [
        _serialize_fallback_rule(
            rule,
            history_count=history_counts.get(_lineage_root_id(rule, rules_by_id), 1),
        )
        for rule in active_rules
    ]
    return sorted(items, key=lambda item: (item["scope_type"], item["state_code"] or "", item["geopolitical_zone_code"] or "", item["service_level_code"], item["store_code"]))


def get_fallback_rule_detail(db: Session, rule_id: str) -> dict:
    rule = _require_fallback_rule(db, rule_id)
    all_rules = list_delivery_fallback_rules(db, include_inactive=True)
    rules_by_id = {candidate.id: candidate for candidate in all_rules}
    lineage_root_id = _lineage_root_id(rule, rules_by_id)
    history = [candidate for candidate in all_rules if _lineage_root_id(candidate, rules_by_id) == lineage_root_id]
    history.sort(key=lambda candidate: (candidate.created_at, candidate.id.hex), reverse=True)
    return {
        **_serialize_fallback_rule(rule, history_count=len(history)),
        "history": [_serialize_history_row(candidate) for candidate in history],
    }


def update_fallback_rule(db: Session, *, auth: AuthContext, rule_id: str, payload: dict) -> dict:
    rule = _require_active_fallback_rule(db, rule_id)
    previous_store_code = rule.store_code
    previous_channel_code = rule.channel_code
    requested_unresolved_guard = payload.get("requires_unresolved_area", rule.requires_unresolved_area)
    if requested_unresolved_guard is not True:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="fallback rules must remain unresolved-area only",
        )
    updated_amount = _clean_decimal(payload.get("customer_charge_amount"), fallback=rule.customer_charge_amount)
    updated_currency = _clean_text(payload.get("currency_code"), fallback=rule.currency_code)
    updated_source_note = _clean_text(payload.get("source_note"), fallback=rule.source_note)

    if (
        updated_amount == rule.customer_charge_amount
        and updated_currency == rule.currency_code
        and updated_source_note == rule.source_note
    ):
        return get_fallback_rule_detail(db, rule_id)

    successor = retire_delivery_fallback_rule_with_successor(
        db,
        original_rule_id=rule.id,
        retired_by=auth.email,
        successor=DeliveryFallbackRule(
            store_code=rule.store_code,
            channel_code=rule.channel_code,
            state_code=rule.state_code,
            geopolitical_zone_code=rule.geopolitical_zone_code,
            fulfillment_method_code=rule.fulfillment_method_code,
            service_level_code=rule.service_level_code,
            customer_charge_amount=updated_amount,
            currency_code=updated_currency,
            requires_unresolved_area=True,
            source_note=updated_source_note,
            is_active=True,
        ),
    )
    db.commit()
    invalidate_storefront_config_cache(store_code=previous_store_code, channel_code=previous_channel_code)
    return get_fallback_rule_detail(db, str(successor.id))


def create_fallback_rule(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    store_code = _clean_required_text(payload.get("store_code"), field_name="store_code")
    scope_type = _clean_required_text(payload.get("scope_type"), field_name="scope_type")
    fulfillment_method_code = _clean_required_text(payload.get("fulfillment_method_code"), field_name="fulfillment_method_code")
    service_level_code = _clean_required_text(payload.get("service_level_code"), field_name="service_level_code")
    customer_charge_amount = _clean_decimal(payload.get("customer_charge_amount"), fallback=Decimal("0.00"))
    currency_code = _clean_required_text(payload.get("currency_code"), field_name="currency_code")
    source_note = _clean_text(payload.get("source_note"), fallback=None)
    state_code = None
    geopolitical_zone_code = None
    if scope_type == "state":
        state_code = _clean_required_text(payload.get("state_code"), field_name="state_code")
    elif scope_type == "zone":
        geopolitical_zone_code = _clean_required_text(payload.get("geopolitical_zone_code"), field_name="geopolitical_zone_code")
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="scope_type must be state or zone")

    created = create_delivery_fallback_rule(
        db,
        DeliveryFallbackRule(
            store_code=store_code,
            channel_code=None,
            state_code=state_code,
            geopolitical_zone_code=geopolitical_zone_code,
            fulfillment_method_code=fulfillment_method_code,
            service_level_code=service_level_code,
            customer_charge_amount=customer_charge_amount,
            currency_code=currency_code,
            requires_unresolved_area=True,
            source_note=source_note or f"created by {auth.email}",
            is_active=True,
        ),
    )
    db.commit()
    invalidate_storefront_config_cache(store_code=store_code, channel_code=None)
    return get_fallback_rule_detail(db, str(created.id))


def _require_fallback_rule(db: Session, rule_id: str) -> DeliveryFallbackRule:
    try:
        parsed = UUID(rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="fallback rule not found") from exc
    rule = db.get(DeliveryFallbackRule, parsed)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="fallback rule not found")
    return rule


def _require_active_fallback_rule(db: Session, rule_id: str) -> DeliveryFallbackRule:
    rule = _require_fallback_rule(db, rule_id)
    if not rule.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="fallback rule is retired")
    return rule


def _history_counts(rules: list[DeliveryFallbackRule]) -> dict[UUID, int]:
    rules_by_id = {rule.id: rule for rule in rules}
    counts: dict[UUID, int] = defaultdict(int)
    for rule in rules:
        counts[_lineage_root_id(rule, rules_by_id)] += 1
    return counts


def _lineage_root_id(rule: DeliveryFallbackRule, rules_by_id: dict[UUID, DeliveryFallbackRule]) -> UUID:
    current = rule
    while current.supersedes_rule_id is not None and current.supersedes_rule_id in rules_by_id:
        current = rules_by_id[current.supersedes_rule_id]
    return current.id


def _serialize_fallback_rule(rule: DeliveryFallbackRule, *, history_count: int) -> dict:
    return {
        "id": str(rule.id),
        "store_code": rule.store_code,
        "state_code": rule.state_code,
        "geopolitical_zone_code": rule.geopolitical_zone_code,
        "scope_type": "state" if rule.state_code else "zone",
        "fulfillment_method_code": rule.fulfillment_method_code,
        "service_level_code": rule.service_level_code,
        "customer_charge_amount": f"{rule.customer_charge_amount:.2f}",
        "currency_code": rule.currency_code,
        "requires_unresolved_area": rule.requires_unresolved_area,
        "source_note": rule.source_note,
        "history_count": history_count,
    }


def _serialize_history_row(rule: DeliveryFallbackRule) -> dict:
    return {
        "id": str(rule.id),
        "state_code": rule.state_code,
        "geopolitical_zone_code": rule.geopolitical_zone_code,
        "customer_charge_amount": f"{rule.customer_charge_amount:.2f}",
        "currency_code": rule.currency_code,
        "requires_unresolved_area": rule.requires_unresolved_area,
        "is_active": rule.is_active,
        "retired_at": rule.retired_at.isoformat() if rule.retired_at else None,
        "retired_by": rule.retired_by,
        "source_note": rule.source_note,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


def _clean_decimal(value, *, fallback: Decimal) -> Decimal:
    if value in (None, ""):
        return fallback
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="customer_charge_amount must be a decimal value",
        ) from exc


def _clean_text(value, *, fallback: str | None) -> str | None:
    if value is None:
        return fallback
    text = str(value).strip()
    return text or None


def _clean_required_text(value, *, field_name: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    return text
