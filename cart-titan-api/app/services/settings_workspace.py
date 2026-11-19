from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operations import DeliveryPricingChange, DeliveryPricingRule, FulfillmentLogicRule, IntegrationSetting
from app.services.interstate_rates import INTERSTATE_PROVIDER_PREFIX, interstate_rate_seeds
from app.repositories.providers import get_provider, list_providers
from app.services.provider_directory import provider_supports_assignment
from app.repositories.settings import (
    create_fulfillment_rule,
    create_integration_setting,
    create_pricing_rule,
    get_fulfillment_rule,
    get_integration_setting,
    get_integration_setting_by_code,
    get_pricing_rule,
    list_fulfillment_rules,
    list_integration_settings,
    list_pricing_rules,
)
from app.services.service_levels import (
    SERVICE_LEVEL_VALUES,
    canonical_service_level_code,
    canonical_service_level_codes_list,
)
from app.services.storefront_config_cache import invalidate_storefront_config_cache
from app.services.storefront_scope import STORE_OPTIONS, STORE_VALUES, TRR_STORE_CODE, UBY_STORE_CODE
from app.services.token_auth import AuthContext

SCOPE_TYPE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "delivery_area", "label": "Delivery area"},
    {"value": "pickup_point", "label": "Pickup point"},
    {"value": "lagos_fallback", "label": "Lagos fallback"},
)

FULFILLMENT_METHOD_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "delivery", "label": "Delivery"},
    {"value": "store_pickup", "label": "Store pickup"},
    {"value": "provider_pickup", "label": "Provider pickup"},
    {"value": "locker_pickup", "label": "Locker pickup"},
)

SERVICE_LEVEL_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "same_day", "label": "Same-day"},
    {"value": "standard", "label": "Standard"},
    {"value": "extended", "label": "Extended"},
)

WEEKDAY_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "mon", "label": "Monday"},
    {"value": "tue", "label": "Tuesday"},
    {"value": "wed", "label": "Wednesday"},
    {"value": "thu", "label": "Thursday"},
    {"value": "fri", "label": "Friday"},
    {"value": "sat", "label": "Saturday"},
    {"value": "sun", "label": "Sunday"},
)

CURRENCY_OPTIONS: tuple[dict[str, str], ...] = ({"value": "NGN", "label": "NGN"},)

INTEGRATION_PURPOSE_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "checkout_quote", "label": "Checkout quote and option sync"},
    {"value": "payment_relay", "label": "Payment evidence relay"},
    {"value": "provider_pickup", "label": "Provider pickup handover"},
    {"value": "provider_delivery", "label": "Provider delivery updates"},
    {"value": "ymir_bridge", "label": "Ymir order and fulfillment bridge"},
)

INTEGRATION_METHOD_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "plugin_api", "label": "Plugin API"},
    {"value": "plugin_webhook", "label": "Plugin webhook"},
    {"value": "backend_api", "label": "Backend API"},
    {"value": "internal_api", "label": "Internal API"},
    {"value": "manual", "label": "Manual"},
)

INTEGRATION_STATUS_OPTIONS: tuple[dict[str, str], ...] = (
    {"value": "draft", "label": "Draft"},
    {"value": "configured", "label": "Configured"},
    {"value": "review_required", "label": "Review required"},
    {"value": "disabled", "label": "Disabled"},
)

SCOPE_TYPE_VALUES = {item["value"] for item in SCOPE_TYPE_OPTIONS}
FULFILLMENT_METHOD_VALUES = {item["value"] for item in FULFILLMENT_METHOD_OPTIONS}
SERVICE_LEVEL_VALUES_SET = {item["value"] for item in SERVICE_LEVEL_OPTIONS}
WEEKDAY_VALUES = {item["value"] for item in WEEKDAY_OPTIONS}
CURRENCY_VALUES = {item["value"] for item in CURRENCY_OPTIONS}
INTEGRATION_PURPOSE_VALUES = {item["value"] for item in INTEGRATION_PURPOSE_OPTIONS}
INTEGRATION_METHOD_VALUES = {item["value"] for item in INTEGRATION_METHOD_OPTIONS}
INTEGRATION_STATUS_VALUES = {item["value"] for item in INTEGRATION_STATUS_OPTIONS}

SEEDED_FULFILLMENT_RULES: tuple[dict, ...] = (
    {
        "rule_name": "Lekki store pickup",
        "store_code": UBY_STORE_CODE,
        "scope_type": "pickup_point",
        "area_code": "lekki_store_pickup",
        "area_label": "Lekki store pickup",
        "alias_texts": ["lekki pick up"],
        "fulfillment_method_code": "store_pickup",
        "service_level_codes": [],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat"],
        "pickup_location_code": "lekki_store",
        "pickup_location_label": "Lekki store",
        "notes": "Seeded from live Woo pickup wording.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Surulere store pickup",
        "store_code": UBY_STORE_CODE,
        "scope_type": "pickup_point",
        "area_code": "surulere_store_pickup",
        "area_label": "Surulere store pickup",
        "alias_texts": ["surulere lagos pickup"],
        "fulfillment_method_code": "store_pickup",
        "service_level_codes": [],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat"],
        "pickup_location_code": "surulere_store",
        "pickup_location_label": "Surulere store",
        "notes": "Seeded from live Woo pickup wording.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lekki smart locker",
        "store_code": UBY_STORE_CODE,
        "scope_type": "pickup_point",
        "area_code": "lekki_smart_locker",
        "area_label": "Lekki Smart Locker",
        "alias_texts": ["lekki smart locker pickup"],
        "fulfillment_method_code": "locker_pickup",
        "service_level_codes": [],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
        "pickup_location_code": "lekki_smart_locker",
        "pickup_location_label": "Lekki Smart Locker",
        "notes": "Internally owned locker flow with access-code handover.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lagos dual-option delivery areas",
        "store_code": UBY_STORE_CODE,
        "scope_type": "delivery_area",
        "area_code": "lagos_dual_option",
        "area_label": "Dual-option delivery areas",
        "alias_texts": [],
        "fulfillment_method_code": "delivery",
        "service_level_codes": ["same_day", "standard"],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat"],
        "same_day_cutoff_time": "11:00",
        "notes": "Represents canonical areas that allow same-day and standard delivery.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lagos unresolved-area fallback",
        "store_code": UBY_STORE_CODE,
        "scope_type": "lagos_fallback",
        "area_code": "lagos_fallback",
        "area_label": "Lagos unresolved-area fallback",
        "alias_texts": ["lagos mainland", "eti osa", "maroko"],
        "fulfillment_method_code": "delivery",
        "service_level_codes": ["same_day", "standard", "extended"],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat"],
        "same_day_cutoff_time": "11:00",
        "use_lagos_fallback": True,
        "review_required": True,
        "notes": "Preserved for parity while broad area naming is reviewed.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
)

ABUJA_FEZ_LOCKER_FULFILLMENT_RULES: tuple[dict, ...] = tuple(
    {
        "rule_name": spec["rule_name"],
        "store_code": store_code,
        "scope_type": "pickup_point",
        "area_code": spec["location_code"],
        "area_label": spec["area_label"],
        "alias_texts": spec["alias_texts"],
        "fulfillment_method_code": "locker_pickup",
        "service_level_codes": [],
        "available_day_codes": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
        "pickup_location_code": spec["location_code"],
        "pickup_location_label": spec["area_label"],
        "provider_code": "fez",
        "provider_location_id": spec["provider_location_id"],
        "provider_location_label": spec["provider_location_label"],
        "provider_location_address": spec["provider_location_address"],
        "notes": "Approved Abuja Fez locker pickup launch location.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    }
    for store_code in (TRR_STORE_CODE, UBY_STORE_CODE)
    for spec in (
        {
            "rule_name": "Abuja Fez locker - AP Filling Station, Apo",
            "location_code": "abuja_apo_ap_locker",
            "area_label": "AP Filling Station, Apo",
            "alias_texts": ["ap apo", "apo ap filling station", "fez apo locker"],
            "provider_location_id": "2100016566",
            "provider_location_label": "AP Apo",
            "provider_location_address": "AP Apo - Opp GTBank, Along GUDU ROAD, Abuja.",
        },
        {
            "rule_name": "Abuja Fez locker - AP Filling Station, Maitama",
            "location_code": "abuja_maitama_ap_locker",
            "area_label": "AP Filling Station, Maitama",
            "alias_texts": ["ap maitama", "maitama ap filling station", "fez maitama locker"],
            "provider_location_id": "2100016567",
            "provider_location_label": "AP Maitama",
            "provider_location_address": "AP Maitama - Aguiyi Ironsi Street, Opp Transcorp Hilton, Maitama, Abuja.",
        },
    )
)

SEEDED_PRICING_RULES: tuple[dict, ...] = (
    {
        "rule_name": "Lekki store pickup",
        "store_code": UBY_STORE_CODE,
        "scope_type": "pickup_point",
        "area_code": "lekki_store_pickup",
        "area_label": "Lekki store pickup",
        "fulfillment_method_code": "store_pickup",
        "service_level_code": None,
        "customer_charge_amount": Decimal("0.00"),
        "currency_code": "NGN",
        "priority": 100,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Surulere store pickup",
        "store_code": UBY_STORE_CODE,
        "scope_type": "pickup_point",
        "area_code": "surulere_store_pickup",
        "area_label": "Surulere store pickup",
        "fulfillment_method_code": "store_pickup",
        "service_level_code": None,
        "customer_charge_amount": Decimal("0.00"),
        "currency_code": "NGN",
        "priority": 100,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lagos fallback same-day",
        "store_code": UBY_STORE_CODE,
        "scope_type": "lagos_fallback",
        "area_code": "lagos_fallback",
        "area_label": "Lagos unresolved-area fallback",
        "fulfillment_method_code": "delivery",
        "service_level_code": "same_day",
        "customer_charge_amount": Decimal("3500.00"),
        "currency_code": "NGN",
        "priority": 10,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lagos fallback standard",
        "store_code": UBY_STORE_CODE,
        "scope_type": "lagos_fallback",
        "area_code": "lagos_fallback",
        "area_label": "Lagos unresolved-area fallback",
        "fulfillment_method_code": "delivery",
        "service_level_code": "standard",
        "customer_charge_amount": Decimal("3000.00"),
        "currency_code": "NGN",
        "priority": 20,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "rule_name": "Lagos fallback extended",
        "store_code": UBY_STORE_CODE,
        "scope_type": "lagos_fallback",
        "area_code": "lagos_fallback",
        "area_label": "Lagos unresolved-area fallback",
        "fulfillment_method_code": "delivery",
        "service_level_code": "extended",
        "customer_charge_amount": Decimal("4500.00"),
        "currency_code": "NGN",
        "priority": 30,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
)

ABUJA_FEZ_LOCKER_PRICING_RULES: tuple[dict, ...] = tuple(
    {
        "rule_name": spec["rule_name"],
        "store_code": store_code,
        "scope_type": "pickup_point",
        "area_code": spec["location_code"],
        "area_label": spec["area_label"],
        "fulfillment_method_code": "locker_pickup",
        "service_level_code": None,
        "customer_charge_amount": Decimal("3500.00"),
        "currency_code": "NGN",
        "priority": 100,
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    }
    for store_code in (TRR_STORE_CODE, UBY_STORE_CODE)
    for spec in (
        {
            "rule_name": "Abuja Fez locker - AP Filling Station, Apo",
            "location_code": "abuja_apo_ap_locker",
            "area_label": "AP Filling Station, Apo",
        },
        {
            "rule_name": "Abuja Fez locker - AP Filling Station, Maitama",
            "location_code": "abuja_maitama_ap_locker",
            "area_label": "AP Filling Station, Maitama",
        },
    )
)

SEEDED_INTEGRATIONS: tuple[dict, ...] = (
    {
        "connection_code": "uby_woo_checkout",
        "connection_name": "UBY Woo checkout",
        "store_code": UBY_STORE_CODE,
        "purpose_code": "checkout_quote",
        "purpose_label": "Checkout quote and option sync",
        "update_method": "plugin_api",
        "status_code": "review_required",
        "backend_secret_configured": True,
        "integration_enabled": False,
        "notes": "Will be used by the Woo plugin when checkout pricing fully exits snippets.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "connection_code": "uby_woo_payment_relay",
        "connection_name": "UBY Woo payment relay",
        "store_code": UBY_STORE_CODE,
        "purpose_code": "payment_relay",
        "purpose_label": "Payment evidence relay",
        "update_method": "plugin_webhook",
        "status_code": "configured",
        "backend_secret_configured": True,
        "integration_enabled": True,
        "notes": "Relays Paystack-backed payment evidence into Ymir.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
    {
        "connection_code": "ymir_cart_titan_bridge",
        "connection_name": "Ymir and Cart Titan bridge",
        "store_code": UBY_STORE_CODE,
        "purpose_code": "ymir_bridge",
        "purpose_label": "Ymir order and fulfillment bridge",
        "update_method": "internal_api",
        "status_code": "configured",
        "backend_secret_configured": True,
        "integration_enabled": True,
        "notes": "Internal bridge for order ingest and fulfillment updates.",
        "approval_status": "approved",
        "approved_by": "system_seed",
        "approved_at": datetime.now(UTC),
    },
)


@dataclass(frozen=True)
class RecordAvailability:
    can_submit: bool
    can_approve: bool
    can_edit: bool


def ensure_seeded_settings_workspace(db: Session) -> int:
    from app.services.provider_directory import ensure_seeded_provider_directory

    created = 0
    created += ensure_seeded_provider_directory(db)
    if not list_fulfillment_rules(db):
        for spec in SEEDED_FULFILLMENT_RULES:
            create_fulfillment_rule(db, FulfillmentLogicRule(**deepcopy(spec)))
            created += 1
    for spec in ABUJA_FEZ_LOCKER_FULFILLMENT_RULES:
        if _find_fulfillment_seed(db, spec) is not None:
            continue
        create_fulfillment_rule(db, FulfillmentLogicRule(**deepcopy(spec)))
        created += 1
    if not list_pricing_rules(db):
        for spec in SEEDED_PRICING_RULES:
            create_pricing_rule(db, DeliveryPricingRule(**deepcopy(spec)))
            created += 1
    for spec in ABUJA_FEZ_LOCKER_PRICING_RULES:
        if _find_pricing_seed(db, spec) is not None:
            # Seeds fill missing configuration; operator prices are authoritative.
            continue
        create_pricing_rule(db, DeliveryPricingRule(**deepcopy(spec)))
        created += 1
    existing_rates = {(row.store_code, row.area_code) for row in list_pricing_rules(db) if row.scope_type == "interstate_rate"}
    for spec in interstate_rate_seeds():
        if (spec["store_code"], spec["area_code"]) not in existing_rates:
            create_pricing_rule(db, DeliveryPricingRule(**spec))
            created += 1
    if not list_integration_settings(db):
        for spec in SEEDED_INTEGRATIONS:
            create_integration_setting(db, IntegrationSetting(**deepcopy(spec)))
            created += 1
    return created


def _find_fulfillment_seed(db: Session, spec: dict) -> FulfillmentLogicRule | None:
    for rule in list_fulfillment_rules(db):
        if (
            rule.store_code == spec["store_code"]
            and rule.area_code == spec["area_code"]
            and rule.fulfillment_method_code == spec["fulfillment_method_code"]
        ):
            return rule
    return None


def _find_pricing_seed(db: Session, spec: dict) -> DeliveryPricingRule | None:
    for rule in list_pricing_rules(db):
        if (
            rule.store_code == spec["store_code"]
            and rule.area_code == spec["area_code"]
            and rule.fulfillment_method_code == spec["fulfillment_method_code"]
            and rule.service_level_code == spec["service_level_code"]
        ):
            return rule
    return None


def get_fulfillment_rule_meta(db: Session) -> dict:
    return {
        "store_options": list(STORE_OPTIONS),
        "scope_type_options": list(SCOPE_TYPE_OPTIONS),
        "fulfillment_method_options": list(FULFILLMENT_METHOD_OPTIONS),
        "service_level_options": list(SERVICE_LEVEL_OPTIONS),
        "weekday_options": list(WEEKDAY_OPTIONS),
        "provider_options": _provider_options(db),
    }


def get_pricing_rule_meta() -> dict:
    return {
        "store_options": list(STORE_OPTIONS),
        "scope_type_options": list(SCOPE_TYPE_OPTIONS),
        "fulfillment_method_options": list(FULFILLMENT_METHOD_OPTIONS),
        "service_level_options": list(SERVICE_LEVEL_OPTIONS),
        "currency_options": list(CURRENCY_OPTIONS),
    }


def get_integration_meta(db: Session) -> dict:
    return {
        "store_options": list(STORE_OPTIONS),
        "purpose_options": list(INTEGRATION_PURPOSE_OPTIONS),
        "update_method_options": list(INTEGRATION_METHOD_OPTIONS),
        "status_options": list(INTEGRATION_STATUS_OPTIONS),
        "provider_options": _provider_options(db),
    }


def list_fulfillment_rule_directory(db: Session) -> list[dict]:
    return [_serialize_fulfillment_rule(rule) for rule in list_fulfillment_rules(db)]


def get_fulfillment_rule_detail(db: Session, rule_id: str) -> dict:
    return _serialize_fulfillment_rule(_require_fulfillment_rule(db, rule_id))


def create_fulfillment_rule_draft(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    provider_code = _clean_provider_code(db, payload.get("provider_code"))
    rule = create_fulfillment_rule(
        db,
        FulfillmentLogicRule(
            rule_name=_required_text(payload.get("rule_name"), "rule_name"),
            store_code=_required_choice(payload.get("store_code"), STORE_VALUES, "store_code"),
            scope_type=_required_choice(payload.get("scope_type"), SCOPE_TYPE_VALUES, "scope_type"),
            area_code=_optional_text(payload.get("area_code")),
            area_label=_required_text(payload.get("area_label"), "area_label"),
            alias_texts=_clean_text_list(payload.get("alias_texts")),
            fulfillment_method_code=_required_choice(
                payload.get("fulfillment_method_code"), FULFILLMENT_METHOD_VALUES, "fulfillment_method_code"
            ),
            service_level_codes=_clean_service_level_codes(payload.get("service_level_codes")),
            available_day_codes=_clean_choice_list(payload.get("available_day_codes"), WEEKDAY_VALUES, "available_day_codes"),
            same_day_cutoff_time=_optional_time(payload.get("same_day_cutoff_time")),
            use_lagos_fallback=bool(payload.get("use_lagos_fallback", False)),
            pickup_location_code=_optional_text(payload.get("pickup_location_code")),
            pickup_location_label=_optional_text(payload.get("pickup_location_label")),
            provider_code=provider_code,
            provider_location_id=_optional_text(payload.get("provider_location_id")),
            provider_location_label=_optional_text(payload.get("provider_location_label")),
            provider_location_address=_optional_text(payload.get("provider_location_address")),
            review_required=bool(payload.get("review_required", False)),
            approval_status="draft",
            last_updated_by=auth.email,
            is_active=bool(payload.get("is_active", True)),
            notes=_optional_text(payload.get("notes")),
        ),
    )
    db.commit()
    return _serialize_fulfillment_rule(rule)


def update_fulfillment_rule_draft(db: Session, *, auth: AuthContext, rule_id: str, payload: dict) -> dict:
    rule = _require_fulfillment_rule(db, rule_id)
    previous_store_code = rule.store_code
    previous_channel_code = rule.channel_code
    was_live = _is_live_storefront_record(rule)
    rule.rule_name = _required_text(payload.get("rule_name", rule.rule_name), "rule_name")
    rule.store_code = _required_choice(payload.get("store_code", rule.store_code), STORE_VALUES, "store_code")
    rule.channel_code = None
    rule.scope_type = _required_choice(payload.get("scope_type", rule.scope_type), SCOPE_TYPE_VALUES, "scope_type")
    rule.area_code = _optional_text(payload.get("area_code"), fallback=rule.area_code)
    rule.area_label = _required_text(payload.get("area_label", rule.area_label), "area_label")
    rule.alias_texts = _clean_text_list(payload.get("alias_texts"), fallback=rule.alias_texts)
    rule.fulfillment_method_code = _required_choice(
        payload.get("fulfillment_method_code", rule.fulfillment_method_code), FULFILLMENT_METHOD_VALUES, "fulfillment_method_code"
    )
    rule.service_level_codes = _clean_service_level_codes(payload.get("service_level_codes"), fallback=rule.service_level_codes)
    rule.available_day_codes = _clean_choice_list(
        payload.get("available_day_codes"), WEEKDAY_VALUES, "available_day_codes", fallback=rule.available_day_codes
    )
    rule.same_day_cutoff_time = _optional_time(payload.get("same_day_cutoff_time"), fallback=rule.same_day_cutoff_time)
    rule.use_lagos_fallback = bool(payload.get("use_lagos_fallback", rule.use_lagos_fallback))
    rule.pickup_location_code = _optional_text(payload.get("pickup_location_code"), fallback=rule.pickup_location_code)
    rule.pickup_location_label = _optional_text(payload.get("pickup_location_label"), fallback=rule.pickup_location_label)
    rule.provider_code = _clean_provider_code(db, payload.get("provider_code"), fallback=rule.provider_code)
    rule.provider_location_id = _optional_text(payload.get("provider_location_id"), fallback=rule.provider_location_id)
    rule.provider_location_label = _optional_text(payload.get("provider_location_label"), fallback=rule.provider_location_label)
    rule.provider_location_address = _optional_text(payload.get("provider_location_address"), fallback=rule.provider_location_address)
    rule.review_required = bool(payload.get("review_required", rule.review_required))
    rule.is_active = bool(payload.get("is_active", rule.is_active))
    rule.notes = _optional_text(payload.get("notes"), fallback=rule.notes)
    rule.last_updated_by = auth.email
    _reset_approval(rule)
    db.commit()
    if was_live:
        invalidate_storefront_config_cache(store_code=previous_store_code, channel_code=previous_channel_code)
    return _serialize_fulfillment_rule(rule)


def submit_fulfillment_rule(db: Session, *, auth: AuthContext, rule_id: str) -> dict:
    rule = _require_fulfillment_rule(db, rule_id)
    _submit_for_approval(rule, auth)
    db.commit()
    return _serialize_fulfillment_rule(rule)


def approve_fulfillment_rule(db: Session, *, auth: AuthContext, rule_id: str) -> dict:
    rule = _require_fulfillment_rule(db, rule_id)
    _approve_record(rule, auth)
    db.commit()
    invalidate_storefront_config_cache(store_code=rule.store_code, channel_code=rule.channel_code)
    return _serialize_fulfillment_rule(rule)


def reject_fulfillment_rule(db: Session, *, auth: AuthContext, rule_id: str, reason: str | None) -> dict:
    rule = _require_fulfillment_rule(db, rule_id)
    _reject_record(rule, auth, reason)
    db.commit()
    return _serialize_fulfillment_rule(rule)


def list_pricing_rule_directory(db: Session) -> list[dict]:
    return [_serialize_pricing_rule(rule) for rule in list_pricing_rules(db)]


def get_pricing_rule_detail(db: Session, rule_id: str) -> dict:
    rule = _require_pricing_rule(db, rule_id)
    changes = db.scalars(select(DeliveryPricingChange).where(DeliveryPricingChange.rule_id == rule.id).order_by(DeliveryPricingChange.changed_at.desc()))
    return {**_serialize_pricing_rule(rule), "price_history": [
        {"previous_amount": f"{row.previous_amount:.2f}", "new_amount": f"{row.new_amount:.2f}",
         "currency_code": row.currency_code, "changed_by": row.changed_by, "changed_at": row.changed_at}
        for row in changes
    ]}


def _supports_interstate_option(provider) -> bool:
    return provider_supports_assignment(
        provider, required_fulfillment_method_code="provider_delivery",
        required_service_code="extended", required_coverage_code="interstate", matching_only=True,
    )[0]


def get_interstate_option_meta(db: Session) -> dict:
    return {
        "store_options": list(STORE_OPTIONS),
        "base_rate_keys": [{"store_code": row["store_code"], "area_code": row["area_code"]} for row in interstate_rate_seeds()],
        "carrier_rate_prefix": INTERSTATE_PROVIDER_PREFIX,
        "provider_options": [{"value": row.provider_code, "label": row.provider_name}
                             for row in list_providers(db)
                             if row.provider_code not in {"abc", "fez", "fez_interstate"} and _supports_interstate_option(row)],
    }


def create_interstate_option(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    if set(payload) - {"store_code", "provider_code", "checkout_label", "customer_charge_amount"}:
        raise HTTPException(status_code=422, detail="Only store, partner, checkout name and flat charge can be set.")
    store = _required_choice(payload.get("store_code"), STORE_VALUES, "store_code")
    code = _required_text(payload.get("provider_code"), "provider_code")
    if code in {"abc", "fez", "fez_interstate"}:
        raise HTTPException(status_code=409, detail="This partner already has a regional rate card. Edit its existing prices.")
    provider = get_provider(db, code)
    if provider is None:
        raise HTTPException(status_code=422, detail="Choose an existing delivery partner.")
    # Serialize creates for this partner so concurrent saves cannot duplicate it.
    db.refresh(provider, with_for_update=True)
    if not _supports_interstate_option(provider):
        raise HTTPException(status_code=422, detail="Choose an approved, ready partner supporting interstate extended delivery.")
    key = INTERSTATE_PROVIDER_PREFIX + code
    if any(row.store_code == store and row.scope_type == "interstate_rate" and row.area_code == key
           for row in list_pricing_rules(db)):
        raise HTTPException(status_code=409, detail="This partner already has an interstate option for this store. Open its existing price.")
    label = _required_text(payload.get("checkout_label"), "checkout_label")
    if len(label) > 120 or len(key) > 120:
        raise HTTPException(status_code=422, detail="Checkout name and partner code must be at most 120 characters.")
    amount = _pricing_charge(payload.get("customer_charge_amount"))
    if amount != amount.to_integral_value():
        raise HTTPException(status_code=422, detail="Interstate customer charges must be whole naira.")
    rule = DeliveryPricingRule(
        rule_name=label, store_code=store, scope_type="interstate_rate", area_code=key,
        area_label=f"{label} — outside Lagos", fulfillment_method_code="delivery", service_level_code="extended",
        customer_charge_amount=amount, currency_code="NGN", priority=100, is_active=True,
    )
    _activate_pricing_rule(rule, auth)
    create_pricing_rule(db, rule)
    db.commit()
    invalidate_storefront_config_cache(store_code=store, channel_code=None)
    return get_pricing_rule_detail(db, str(rule.id))


def create_pricing_rule_draft(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    rule = create_pricing_rule(
        db,
        DeliveryPricingRule(
            rule_name=_required_text(payload.get("rule_name"), "rule_name"),
            store_code=_required_choice(payload.get("store_code"), STORE_VALUES, "store_code"),
            scope_type=_required_choice(payload.get("scope_type"), SCOPE_TYPE_VALUES, "scope_type"),
            area_code=_optional_text(payload.get("area_code")),
            area_label=_required_text(payload.get("area_label"), "area_label"),
            fulfillment_method_code=_required_choice(
                payload.get("fulfillment_method_code"), FULFILLMENT_METHOD_VALUES, "fulfillment_method_code"
            ),
            service_level_code=_optional_service_level_code(payload.get("service_level_code")),
            customer_charge_amount=_pricing_charge(payload.get("customer_charge_amount")),
            currency_code=_required_choice(payload.get("currency_code", "NGN"), CURRENCY_VALUES, "currency_code"),
            priority=_required_int(payload.get("priority", 100), "priority"),
            effective_from=_optional_datetime(payload.get("effective_from")),
            effective_to=_optional_datetime(payload.get("effective_to")),
            free_delivery_threshold_amount=_optional_decimal(payload.get("free_delivery_threshold_amount")),
            approval_status="approved",
            approved_by=auth.email,
            approved_at=datetime.now(UTC),
            last_updated_by=auth.email,
            is_active=bool(payload.get("is_active", True)),
            notes=_optional_text(payload.get("notes")),
        ),
    )
    db.commit()
    invalidate_storefront_config_cache(store_code=rule.store_code, channel_code=rule.channel_code)
    return _serialize_pricing_rule(rule)


def update_pricing_rule_draft(db: Session, *, auth: AuthContext, rule_id: str, payload: dict) -> dict:
    rule = _require_pricing_rule(db, rule_id)
    # Serialize edits so the previous amount and its audit record stay together.
    db.refresh(rule, with_for_update=True)
    previous_amount = rule.customer_charge_amount
    if rule.scope_type == "interstate_rate":
        if set(payload) - {"customer_charge_amount"}:
            raise HTTPException(status_code=422, detail="Interstate rate routes are fixed; edit the customer charge only.")
        amount = _pricing_charge(payload.get("customer_charge_amount", previous_amount))
        if amount != amount.to_integral_value():
            raise HTTPException(status_code=422, detail="Interstate customer charges must be whole naira.")
    previous_store_code = rule.store_code
    previous_channel_code = rule.channel_code
    was_live = _is_live_storefront_record(rule)
    rule.rule_name = _required_text(payload.get("rule_name", rule.rule_name), "rule_name")
    rule.store_code = _required_choice(payload.get("store_code", rule.store_code), STORE_VALUES, "store_code")
    rule.channel_code = None
    if rule.scope_type != "interstate_rate":
        rule.scope_type = _required_choice(payload.get("scope_type", rule.scope_type), SCOPE_TYPE_VALUES, "scope_type")
    rule.area_code = _optional_text(payload.get("area_code"), fallback=rule.area_code)
    rule.area_label = _required_text(payload.get("area_label", rule.area_label), "area_label")
    rule.fulfillment_method_code = _required_choice(
        payload.get("fulfillment_method_code", rule.fulfillment_method_code), FULFILLMENT_METHOD_VALUES, "fulfillment_method_code"
    )
    rule.service_level_code = _optional_service_level_code(payload.get("service_level_code"), fallback=rule.service_level_code)
    rule.customer_charge_amount = _pricing_charge(payload.get("customer_charge_amount", rule.customer_charge_amount))
    rule.currency_code = _required_choice(payload.get("currency_code", rule.currency_code), CURRENCY_VALUES, "currency_code")
    rule.priority = _required_int(payload.get("priority", rule.priority), "priority")
    rule.effective_from = _optional_datetime(payload.get("effective_from"), fallback=rule.effective_from)
    rule.effective_to = _optional_datetime(payload.get("effective_to"), fallback=rule.effective_to)
    rule.free_delivery_threshold_amount = _optional_decimal(
        payload.get("free_delivery_threshold_amount"), fallback=rule.free_delivery_threshold_amount
    )
    rule.is_active = bool(payload.get("is_active", rule.is_active))
    rule.notes = _optional_text(payload.get("notes"), fallback=rule.notes)
    rule.last_updated_by = auth.email
    _activate_pricing_rule(rule, auth)
    if previous_amount != rule.customer_charge_amount:
        db.add(DeliveryPricingChange(
            rule_id=rule.id, previous_amount=previous_amount, new_amount=rule.customer_charge_amount,
            currency_code=rule.currency_code, changed_by=auth.email, changed_at=datetime.now(UTC),
        ))
    db.commit()
    if was_live:
        invalidate_storefront_config_cache(store_code=previous_store_code, channel_code=previous_channel_code)
    invalidate_storefront_config_cache(store_code=rule.store_code, channel_code=rule.channel_code)
    return get_pricing_rule_detail(db, str(rule.id))


def _pricing_charge(value) -> Decimal:
    amount = _required_decimal(value, "customer_charge_amount")
    if not amount.is_finite() or amount < 0 or amount > Decimal("9999999999.99"):
        raise HTTPException(status_code=422, detail="customer_charge_amount must be a finite, non-negative amount")
    return amount


def _activate_pricing_rule(rule: DeliveryPricingRule, auth: AuthContext) -> None:
    # Pricing is an admin save operation, not a separate review workflow.
    _pricing_charge(rule.customer_charge_amount)
    _reset_approval(rule)
    rule.approval_status = "approved"
    rule.approved_by = auth.email
    rule.approved_at = datetime.now(UTC)
    rule.last_updated_by = auth.email


def submit_pricing_rule(db: Session, *, auth: AuthContext, rule_id: str) -> dict:
    # Keep older clients usable without reintroducing a pending checkout gap.
    return approve_pricing_rule(db, auth=auth, rule_id=rule_id)


def approve_pricing_rule(db: Session, *, auth: AuthContext, rule_id: str) -> dict:
    rule = _require_pricing_rule(db, rule_id)
    if rule.approval_status != "approved":
        _activate_pricing_rule(rule, auth)
        db.commit()
        invalidate_storefront_config_cache(store_code=rule.store_code, channel_code=rule.channel_code)
    return _serialize_pricing_rule(rule)


def reject_pricing_rule(db: Session, *, auth: AuthContext, rule_id: str, reason: str | None) -> dict:
    _require_pricing_rule(db, rule_id)
    raise HTTPException(status_code=409, detail="Pricing changes are saved directly. Edit or disable the rate instead.")


def list_integration_directory(db: Session) -> list[dict]:
    return [_serialize_integration_setting(setting) for setting in list_integration_settings(db)]


def get_integration_detail(db: Session, integration_id: str) -> dict:
    return _serialize_integration_setting(_require_integration_setting(db, integration_id))


def create_integration_draft(db: Session, *, auth: AuthContext, payload: dict) -> dict:
    connection_code = _required_slug(payload.get("connection_code"), "connection_code")
    if get_integration_setting_by_code(db, connection_code) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="integration already exists")
    setting = create_integration_setting(
        db,
        IntegrationSetting(
            connection_code=connection_code,
            connection_name=_required_text(payload.get("connection_name"), "connection_name"),
            store_code=_required_choice(payload.get("store_code"), STORE_VALUES, "store_code"),
            purpose_code=_required_choice(payload.get("purpose_code"), INTEGRATION_PURPOSE_VALUES, "purpose_code"),
            purpose_label=_required_text(payload.get("purpose_label"), "purpose_label"),
            update_method=_required_choice(payload.get("update_method"), INTEGRATION_METHOD_VALUES, "update_method"),
            status_code=_required_choice(payload.get("status_code"), INTEGRATION_STATUS_VALUES, "status_code"),
            backend_secret_configured=bool(payload.get("backend_secret_configured", False)),
            integration_enabled=bool(payload.get("integration_enabled", False)),
            provider_code=_clean_provider_code(db, payload.get("provider_code")),
            last_checked_at=_optional_datetime(payload.get("last_checked_at")),
            approval_status="draft",
            last_updated_by=auth.email,
            notes=_optional_text(payload.get("notes")),
        ),
    )
    db.commit()
    return _serialize_integration_setting(setting)


def update_integration_draft(db: Session, *, auth: AuthContext, integration_id: str, payload: dict) -> dict:
    setting = _require_integration_setting(db, integration_id)
    setting.connection_name = _required_text(payload.get("connection_name", setting.connection_name), "connection_name")
    setting.store_code = _required_choice(payload.get("store_code", setting.store_code), STORE_VALUES, "store_code")
    setting.purpose_code = _required_choice(payload.get("purpose_code", setting.purpose_code), INTEGRATION_PURPOSE_VALUES, "purpose_code")
    setting.purpose_label = _required_text(payload.get("purpose_label", setting.purpose_label), "purpose_label")
    setting.update_method = _required_choice(
        payload.get("update_method", setting.update_method), INTEGRATION_METHOD_VALUES, "update_method"
    )
    setting.status_code = _required_choice(payload.get("status_code", setting.status_code), INTEGRATION_STATUS_VALUES, "status_code")
    setting.backend_secret_configured = bool(payload.get("backend_secret_configured", setting.backend_secret_configured))
    setting.integration_enabled = bool(payload.get("integration_enabled", setting.integration_enabled))
    setting.provider_code = _clean_provider_code(db, payload.get("provider_code"), fallback=setting.provider_code)
    setting.last_checked_at = _optional_datetime(payload.get("last_checked_at"), fallback=setting.last_checked_at)
    setting.notes = _optional_text(payload.get("notes"), fallback=setting.notes)
    setting.last_updated_by = auth.email
    _reset_approval(setting)
    db.commit()
    return _serialize_integration_setting(setting)


def submit_integration_setting(db: Session, *, auth: AuthContext, integration_id: str) -> dict:
    setting = _require_integration_setting(db, integration_id)
    _submit_for_approval(setting, auth)
    db.commit()
    return _serialize_integration_setting(setting)


def approve_integration_setting(db: Session, *, auth: AuthContext, integration_id: str) -> dict:
    setting = _require_integration_setting(db, integration_id)
    _approve_record(setting, auth)
    db.commit()
    return _serialize_integration_setting(setting)


def reject_integration_setting(db: Session, *, auth: AuthContext, integration_id: str, reason: str | None) -> dict:
    setting = _require_integration_setting(db, integration_id)
    _reject_record(setting, auth, reason)
    db.commit()
    return _serialize_integration_setting(setting)


def _provider_options(db: Session) -> list[dict]:
    from app.services.provider_directory import list_provider_directory

    return [{"value": row["provider_code"], "label": row["provider_name"]} for row in list_provider_directory(db)]


def _serialize_fulfillment_rule(rule: FulfillmentLogicRule) -> dict:
    availability = _availability(rule.approval_status)
    return {
        "id": str(rule.id),
        "rule_name": rule.rule_name,
        "store_code": rule.store_code,
        "scope_type": rule.scope_type,
        "area_code": rule.area_code,
        "area_label": rule.area_label,
        "alias_texts": list(rule.alias_texts or []),
        "fulfillment_method_code": rule.fulfillment_method_code,
        "service_level_codes": list(rule.service_level_codes or []),
        "available_day_codes": list(rule.available_day_codes or []),
        "same_day_cutoff_time": rule.same_day_cutoff_time,
        "use_lagos_fallback": rule.use_lagos_fallback,
        "pickup_location_code": rule.pickup_location_code,
        "pickup_location_label": rule.pickup_location_label,
        "provider_code": rule.provider_code,
        "provider_location_id": rule.provider_location_id,
        "provider_location_label": rule.provider_location_label,
        "provider_location_address": rule.provider_location_address,
        "review_required": rule.review_required,
        "approval_status": rule.approval_status,
        "submitted_for_approval_by": rule.submitted_for_approval_by,
        "approved_by": rule.approved_by,
        "rejected_by": rule.rejected_by,
        "rejection_reason": rule.rejection_reason,
        "last_updated_by": rule.last_updated_by,
        "is_active": rule.is_active,
        "notes": rule.notes,
        "availability": availability.__dict__,
    }


def _serialize_pricing_rule(rule: DeliveryPricingRule) -> dict:
    availability = RecordAvailability(can_submit=False, can_approve=False, can_edit=True)
    return {
        "id": str(rule.id),
        "rule_name": rule.rule_name,
        "store_code": rule.store_code,
        "scope_type": rule.scope_type,
        "area_code": rule.area_code,
        "area_label": rule.area_label,
        "fulfillment_method_code": rule.fulfillment_method_code,
        "service_level_code": rule.service_level_code,
        "customer_charge_amount": f"{rule.customer_charge_amount:.2f}",
        "currency_code": rule.currency_code,
        "priority": rule.priority,
        "effective_from": rule.effective_from,
        "effective_to": rule.effective_to,
        "free_delivery_threshold_amount": f"{rule.free_delivery_threshold_amount:.2f}" if rule.free_delivery_threshold_amount is not None else None,
        "approval_status": rule.approval_status,
        "submitted_for_approval_by": rule.submitted_for_approval_by,
        "approved_by": rule.approved_by,
        "rejected_by": rule.rejected_by,
        "rejection_reason": rule.rejection_reason,
        "last_updated_by": rule.last_updated_by,
        "is_active": rule.is_active,
        "notes": rule.notes,
        "availability": availability.__dict__,
    }


def _serialize_integration_setting(setting: IntegrationSetting) -> dict:
    availability = _availability(setting.approval_status)
    return {
        "id": str(setting.id),
        "connection_code": setting.connection_code,
        "connection_name": setting.connection_name,
        "store_code": setting.store_code,
        "purpose_code": setting.purpose_code,
        "purpose_label": setting.purpose_label,
        "update_method": setting.update_method,
        "status_code": setting.status_code,
        "backend_secret_configured": setting.backend_secret_configured,
        "integration_enabled": setting.integration_enabled,
        "provider_code": setting.provider_code,
        "last_checked_at": setting.last_checked_at,
        "approval_status": setting.approval_status,
        "submitted_for_approval_by": setting.submitted_for_approval_by,
        "approved_by": setting.approved_by,
        "rejected_by": setting.rejected_by,
        "rejection_reason": setting.rejection_reason,
        "last_updated_by": setting.last_updated_by,
        "notes": setting.notes,
        "availability": availability.__dict__,
    }


def _availability(approval_status: str) -> RecordAvailability:
    return RecordAvailability(
        can_submit=approval_status in {"draft", "rejected"},
        can_approve=approval_status == "pending_approval",
        can_edit=approval_status == "draft",
    )


def _submit_for_approval(record, auth: AuthContext) -> None:
    if getattr(record, "approval_status", None) == "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="approved records must be edited before resubmission")
    record.approval_status = "pending_approval"
    record.submitted_for_approval_at = datetime.now(UTC)
    record.submitted_for_approval_by = auth.email
    record.approved_at = None
    record.approved_by = None
    record.rejected_at = None
    record.rejected_by = None
    record.rejection_reason = None
    record.last_updated_by = auth.email


def _approve_record(record, auth: AuthContext) -> None:
    if getattr(record, "approval_status", None) != "pending_approval":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="record is not pending approval")
    if getattr(record, "submitted_for_approval_by", None) == auth.email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="maker-checker requires a different approver")
    record.approval_status = "approved"
    record.approved_at = datetime.now(UTC)
    record.approved_by = auth.email
    record.rejected_at = None
    record.rejected_by = None
    record.rejection_reason = None
    record.last_updated_by = auth.email


def _reject_record(record, auth: AuthContext, reason: str | None) -> None:
    if getattr(record, "approval_status", None) != "pending_approval":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="record is not pending approval")
    if getattr(record, "submitted_for_approval_by", None) == auth.email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="maker-checker requires a different approver")
    record.approval_status = "rejected"
    record.rejected_at = datetime.now(UTC)
    record.rejected_by = auth.email
    record.rejection_reason = _optional_text(reason)
    record.last_updated_by = auth.email


def _reset_approval(record) -> None:
    record.approval_status = "draft"
    record.submitted_for_approval_at = None
    record.submitted_for_approval_by = None
    record.approved_at = None
    record.approved_by = None
    record.rejected_at = None
    record.rejected_by = None
    record.rejection_reason = None


def _is_live_storefront_record(record) -> bool:
    return getattr(record, "approval_status", None) == "approved" and bool(getattr(record, "is_active", False))


def _require_fulfillment_rule(db: Session, rule_id: str) -> FulfillmentLogicRule:
    try:
        parsed = UUID(rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="fulfillment rule not found") from exc
    rule = get_fulfillment_rule(db, parsed)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="fulfillment rule not found")
    return rule


def _require_pricing_rule(db: Session, rule_id: str) -> DeliveryPricingRule:
    try:
        parsed = UUID(rule_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pricing rule not found") from exc
    rule = get_pricing_rule(db, parsed)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pricing rule not found")
    return rule


def _require_integration_setting(db: Session, integration_id: str) -> IntegrationSetting:
    try:
        parsed = UUID(integration_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="integration setting not found") from exc
    setting = get_integration_setting(db, parsed)
    if setting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="integration setting not found")
    return setting


def _required_text(raw_value, field_name: str) -> str:
    value = str(raw_value).strip() if raw_value is not None else ""
    if not value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    return value


def _required_slug(raw_value, field_name: str) -> str:
    value = _required_text(raw_value, field_name).lower().replace(" ", "_").replace("-", "_")
    if not all(char.isalnum() or char == "_" for char in value):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must use letters, numbers, or underscores")
    return value


def _optional_text(raw_value, *, fallback: str | None = None) -> str | None:
    if raw_value is None:
        return fallback
    value = str(raw_value).strip()
    return value or None


def _required_choice(raw_value, allowed_values: set[str], field_name: str) -> str:
    value = _required_text(raw_value, field_name)
    if value not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return value


def _optional_choice(raw_value, allowed_values: set[str], field_name: str, *, fallback: str | None = None) -> str | None:
    if raw_value is None:
        return fallback
    value = str(raw_value).strip()
    if not value:
        return None
    if value not in allowed_values:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be one of: {', '.join(sorted(allowed_values))}")
    return value


def _clean_choice_list(raw_value, allowed_values: set[str], field_name: str, *, fallback: list[str] | None = None) -> list[str]:
    if raw_value is None:
        return list(fallback or [])
    if not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be an array")
    cleaned = sorted({str(value).strip() for value in raw_value if str(value).strip()})
    invalid = [value for value in cleaned if value not in allowed_values]
    if invalid:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} contains unsupported values: {', '.join(invalid)}")
    return cleaned


def _optional_service_level_code(raw_value, *, fallback: str | None = None) -> str | None:
    value = _optional_text(raw_value, fallback=fallback)
    if value is None:
        return None
    normalized = canonical_service_level_code(value)
    if normalized not in SERVICE_LEVEL_VALUES_SET:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"service_level_code must be one of: {', '.join(sorted(SERVICE_LEVEL_VALUES_SET))}",
        )
    return normalized


def _clean_service_level_codes(raw_value, *, fallback: list[str] | None = None) -> list[str]:
    if raw_value is None:
        return canonical_service_level_codes_list(fallback)
    if not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="service_level_codes must be an array")
    cleaned = canonical_service_level_codes_list([str(value).strip() for value in raw_value if str(value).strip()])
    invalid = [value for value in cleaned if value not in SERVICE_LEVEL_VALUES_SET]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"service_level_codes contains unsupported values: {', '.join(invalid)}",
        )
    return sorted(cleaned)


def _clean_text_list(raw_value, *, fallback: list[str] | None = None) -> list[str]:
    if raw_value is None:
        return list(fallback or [])
    if not isinstance(raw_value, list):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="alias_texts must be an array")
    return [str(value).strip() for value in raw_value if str(value).strip()]


def _optional_time(raw_value, *, fallback: str | None = None) -> str | None:
    value = _optional_text(raw_value, fallback=fallback)
    if value is None:
        return None
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="same_day_cutoff_time must use HH:MM") from exc
    return value


def _required_decimal(raw_value, field_name: str) -> Decimal:
    if raw_value in (None, ""):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} is required")
    try:
        return Decimal(str(raw_value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be a valid amount") from exc


def _optional_decimal(raw_value, *, fallback: Decimal | None = None) -> Decimal | None:
    if raw_value in (None, ""):
        return fallback if raw_value is None else None
    try:
        return Decimal(str(raw_value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="free_delivery_threshold_amount must be a valid amount") from exc


def _required_int(raw_value, field_name: str) -> int:
    try:
        return int(raw_value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{field_name} must be a whole number") from exc


def _optional_datetime(raw_value, *, fallback: datetime | None = None) -> datetime | None:
    if raw_value is None:
        return fallback
    value = str(raw_value).strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="date fields must be valid ISO timestamps") from exc


def _clean_provider_code(db: Session, raw_value, *, fallback: str | None = None) -> str | None:
    value = _optional_text(raw_value, fallback=fallback)
    if value is None:
        return None
    if get_provider(db, value) is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="provider_code must reference a known provider")
    return value
