from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.operations import DeliveryArea, DeliveryPriceRule, DeliveryRouteEligibility
from app.repositories.delivery_rules import (
    create_delivery_route_eligibility,
    list_delivery_areas,
    list_delivery_price_rules,
    list_delivery_route_eligibility_rules,
    retire_delivery_price_rule_with_successor,
    retire_delivery_route_eligibility_with_successor,
)
from app.services.delivery_rule_seed import import_delivery_rules_workbook
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.token_auth import AuthContext

FULFILLMENT_METHOD_OPTIONS: tuple[dict[str, str], ...] = ({"value": "delivery", "label": "Delivery"},)
SERVICE_LEVEL_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "same_day", "label": "Same-day"},
    {"value": "standard", "label": "Standard"},
    {"value": "extended", "label": "Extended"},
)
CURRENCY_OPTIONS: tuple[dict[str, str], ...] = ({"value": "NGN", "label": "NGN"},)


def ensure_seeded_delivery_rules_workspace(db: Session) -> int:
    if list_delivery_price_rules(db):
        return 0
    workbook_path = get_settings().delivery_rules_workbook_path
    if not workbook_path:
        return 0
    path = Path(workbook_path)
    if not path.exists():
        return 0
    summary = import_delivery_rules_workbook(db, workbook_path=path, imported_by="system_seed")
    db.commit()
    return sum(summary.values())


def get_delivery_rule_meta() -> dict:
    return {
        "fulfillment_method_options": list(FULFILLMENT_METHOD_OPTIONS),
        "service_level_options": list(SERVICE_LEVEL_OPTIONS),
        "currency_options": list(CURRENCY_OPTIONS),
    }


def list_delivery_rule_directory(db: Session) -> list[dict]:
    active_rules = list_delivery_price_rules(db)
    all_rules = list_delivery_price_rules(db, include_inactive=True)
    rules_by_id = {rule.id: rule for rule in all_rules}
    areas_by_key = _areas_by_key(list_delivery_areas(db))
    eligibility_by_key = _eligibility_by_key(list_delivery_route_eligibility_rules(db))
    history_counts = _price_history_counts(all_rules)
    items = [
        _serialize_delivery_rule(
            rule,
            area=areas_by_key.get((rule.store_code, rule.delivery_area_code)),
            eligibility=eligibility_by_key.get(_delivery_key(rule)),
            price_history_count=history_counts.get(_lineage_root_id(rule, rules_by_id), 1),
        )
        for rule in active_rules
    ]
    return sorted(
        items,
        key=lambda item: (
            item["store_code"],
            item["delivery_area_label"].lower(),
            item["fulfillment_method_code"],
            item["service_level_code"] or "",
        ),
    )


def get_delivery_rule_detail(db: Session, rule_id: str) -> dict:
    rule = _require_delivery_rule(db, rule_id)
    all_rules = list_delivery_price_rules(db, include_inactive=True)
    price_rules_by_id = {candidate.id: candidate for candidate in all_rules}
    lineage_root_id = _lineage_root_id(rule, price_rules_by_id)
    lineage = [
        candidate
        for candidate in all_rules
        if _lineage_root_id(candidate, price_rules_by_id) == lineage_root_id
    ]
    lineage.sort(key=lambda candidate: (candidate.created_at, candidate.id.hex), reverse=True)
    area = _areas_by_key(list_delivery_areas(db)).get((rule.store_code, rule.delivery_area_code))
    eligibility = _find_active_eligibility_for_rule(db, rule)
    return {
        **_serialize_delivery_rule(
            _active_or_requested_rule(rule, lineage),
            area=area,
            eligibility=eligibility,
            price_history_count=len(lineage),
        ),
        "price_history": [_serialize_price_history_row(candidate) for candidate in lineage],
    }


def update_delivery_rule(db: Session, *, auth: AuthContext, rule_id: str, payload: dict) -> dict:
    rule = _require_active_delivery_rule(db, rule_id)
    previous_store_code = rule.store_code
    previous_channel_code = rule.channel_code
    eligibility = _find_active_eligibility_for_rule(db, rule)

    updated_amount = _clean_decimal(payload.get("customer_charge_amount"), fallback=rule.customer_charge_amount)
    updated_priority = _clean_int(payload.get("priority"), fallback=rule.priority)
    updated_currency_code = _clean_text(payload.get("currency_code"), fallback=rule.currency_code)
    updated_source_note = _clean_text(payload.get("source_note"), fallback=rule.source_note)
    updated_is_allowed = _clean_bool(payload.get("is_allowed"), fallback=eligibility.is_allowed if eligibility else True)

    active_rule = rule
    if (
        updated_amount != rule.customer_charge_amount
        or updated_priority != rule.priority
        or updated_currency_code != rule.currency_code
        or updated_source_note != rule.source_note
    ):
        active_rule = retire_delivery_price_rule_with_successor(
            db,
            original_rule_id=rule.id,
            retired_by=auth.email,
            successor=DeliveryPriceRule(
                store_code=rule.store_code,
                channel_code=rule.channel_code,
                delivery_area_code=rule.delivery_area_code,
                fulfillment_method_code=rule.fulfillment_method_code,
                service_level_code=rule.service_level_code,
                customer_charge_amount=updated_amount,
                currency_code=updated_currency_code,
                priority=updated_priority,
                effective_from=rule.effective_from,
                effective_to=rule.effective_to,
                source_note=updated_source_note,
                is_active=True,
            ),
        )

    if eligibility is None:
        if updated_is_allowed:
            create_delivery_route_eligibility(
                db,
                DeliveryRouteEligibility(
                    store_code=active_rule.store_code,
                    channel_code=active_rule.channel_code,
                    delivery_area_code=active_rule.delivery_area_code,
                    fulfillment_method_code=active_rule.fulfillment_method_code,
                    service_level_code=active_rule.service_level_code,
                    is_allowed=True,
                    is_active=True,
                    source_note=updated_source_note,
                ),
            )
        else:
            create_delivery_route_eligibility(
                db,
                DeliveryRouteEligibility(
                    store_code=active_rule.store_code,
                    channel_code=active_rule.channel_code,
                    delivery_area_code=active_rule.delivery_area_code,
                    fulfillment_method_code=active_rule.fulfillment_method_code,
                    service_level_code=active_rule.service_level_code,
                    is_allowed=False,
                    is_active=True,
                    source_note=updated_source_note,
                ),
            )
    elif updated_is_allowed != eligibility.is_allowed or updated_source_note != eligibility.source_note:
        retire_delivery_route_eligibility_with_successor(
            db,
            original_rule_id=eligibility.id,
            retired_by=auth.email,
            successor=DeliveryRouteEligibility(
                store_code=eligibility.store_code,
                channel_code=eligibility.channel_code,
                delivery_area_code=eligibility.delivery_area_code,
                fulfillment_method_code=eligibility.fulfillment_method_code,
                service_level_code=eligibility.service_level_code,
                is_allowed=updated_is_allowed,
                is_active=True,
                source_note=updated_source_note,
            ),
        )

    db.commit()
    invalidate_storefront_config_cache(store_code=previous_store_code, channel_code=previous_channel_code)
    return get_delivery_rule_detail(db, str(active_rule.id))


def _areas_by_key(areas: list[DeliveryArea]) -> dict[tuple[str, str], DeliveryArea]:
    return {(area.store_code, area.delivery_area_code): area for area in areas}


def _eligibility_by_key(rules: list[DeliveryRouteEligibility]) -> dict[tuple[str, str, str, str | None], DeliveryRouteEligibility]:
    return {_delivery_key(rule): rule for rule in rules}


def _delivery_key(rule: DeliveryPriceRule | DeliveryRouteEligibility) -> tuple[str, str, str, str | None]:
    return (
        rule.store_code,
        rule.delivery_area_code,
        rule.fulfillment_method_code,
        rule.service_level_code,
    )


def _price_history_counts(rules: list[DeliveryPriceRule]) -> dict[UUID, int]:
    rules_by_id = {rule.id: rule for rule in rules}
    counts: dict[UUID, int] = defaultdict(int)
    for rule in rules:
        counts[_lineage_root_id(rule, rules_by_id)] += 1
    return counts


def _lineage_root_id(rule: DeliveryPriceRule, rules_by_id: dict[UUID, DeliveryPriceRule]) -> UUID:
    current = rule
    while current.supersedes_rule_id is not None and current.supersedes_rule_id in rules_by_id:
        current = rules_by_id[current.supersedes_rule_id]
    return current.id


def _active_or_requested_rule(rule: DeliveryPriceRule, lineage: list[DeliveryPriceRule]) -> DeliveryPriceRule:
    for candidate in lineage:
        if candidate.is_active:
            return candidate
    return rule


def _find_active_eligibility_for_rule(db: Session, rule: DeliveryPriceRule) -> DeliveryRouteEligibility | None:
    for candidate in list_delivery_route_eligibility_rules(db):
        if _delivery_key(candidate) == _delivery_key(rule):
            return candidate
    return None


def _require_delivery_rule(db: Session, rule_id: str) -> DeliveryPriceRule:
    try:
        parsed = UUID(rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="delivery rule not found") from exc
    rule = db.get(DeliveryPriceRule, parsed)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="delivery rule not found")
    return rule


def _require_active_delivery_rule(db: Session, rule_id: str) -> DeliveryPriceRule:
    rule = _require_delivery_rule(db, rule_id)
    if not rule.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="delivery rule is retired")
    return rule


def _serialize_delivery_rule(
    rule: DeliveryPriceRule,
    *,
    area: DeliveryArea | None,
    eligibility: DeliveryRouteEligibility | None,
    price_history_count: int,
) -> dict:
    return {
        "id": str(rule.id),
        "store_code": rule.store_code,
        "delivery_area_code": rule.delivery_area_code,
        "delivery_area_label": area.city_label if area else rule.delivery_area_code,
        "area_group": area.zone_group_code if area else None,
        "state_code": area.state_code if area else None,
        "fulfillment_method_code": rule.fulfillment_method_code,
        "service_level_code": rule.service_level_code,
        "customer_charge_amount": _format_decimal(rule.customer_charge_amount),
        "currency_code": rule.currency_code,
        "priority": rule.priority,
        "effective_from": _serialize_datetime(rule.effective_from),
        "effective_to": _serialize_datetime(rule.effective_to),
        "is_allowed": eligibility.is_allowed if eligibility else True,
        "source_note": rule.source_note,
        "price_history_count": price_history_count,
    }


def _serialize_price_history_row(rule: DeliveryPriceRule) -> dict:
    return {
        "id": str(rule.id),
        "customer_charge_amount": _format_decimal(rule.customer_charge_amount),
        "currency_code": rule.currency_code,
        "priority": rule.priority,
        "is_active": rule.is_active,
        "retired_at": _serialize_datetime(rule.retired_at),
        "retired_by": rule.retired_by,
        "source_note": rule.source_note,
        "created_at": _serialize_datetime(rule.created_at),
        "supersedes_rule_id": str(rule.supersedes_rule_id) if rule.supersedes_rule_id else None,
    }


def _format_decimal(value: Decimal) -> str:
    return f"{value:.2f}"


def _serialize_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _clean_decimal(value, *, fallback: Decimal) -> Decimal:
    if value in (None, ""):
        return fallback
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="customer_charge_amount must be a decimal value") from exc


def _clean_int(value, *, fallback: int) -> int:
    if value in (None, ""):
        return fallback
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="priority must be an integer") from exc


def _clean_text(value, *, fallback: str | None) -> str | None:
    if value is None:
        return fallback
    text = str(value).strip()
    return text or None


def _clean_bool(value, *, fallback: bool) -> bool:
    if value is None:
        return fallback
    if isinstance(value, bool):
        return value
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="is_allowed must be a boolean")
