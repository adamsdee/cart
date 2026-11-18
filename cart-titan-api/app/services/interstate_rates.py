"""Default customer charges and selection for the existing interstate routes."""
from datetime import UTC, datetime
from decimal import Decimal

# These are customer prices, not amounts payable to a carrier.
INTERSTATE_RATE_DEFAULTS = {
    "abc_default": ("ABC terminal pickup — other states", "6500.00"),
    "abc_KW": ("ABC terminal pickup — Kwara", "5500.00"),
    "abc_OG": ("ABC terminal pickup — Ogun", "5500.00"),
    "abc_ON": ("ABC terminal pickup — Ondo", "5500.00"),
    "fez_north_central": ("FEZ delivery — North Central", "7750.00"),
    "fez_north_west": ("FEZ delivery — North West", "7750.00"),
    "fez_north_east": ("FEZ delivery — North East", "7750.00"),
    "fez_south_east": ("FEZ delivery — South East", "6500.00"),
    "fez_south_south": ("FEZ delivery — South South", "6500.00"),
    "fez_south_west": ("FEZ delivery — South West", "5500.00"),
}

# New flat-rate options use the same pricing records as the regional rate card.
# The prefix distinguishes their provider identity from the legacy regional keys.
INTERSTATE_PROVIDER_PREFIX = "carrier:"


def configured_interstate_rates(snapshot, *, currency: str):
    candidates = sorted(snapshot.pricing_rules, key=lambda row: (row.channel_code is None, row.priority, str(row.id)))
    selected = {}
    for row in candidates:
        if (row.scope_type == "interstate_rate" and (row.area_code or "").startswith(INTERSTATE_PROVIDER_PREFIX)
                and row.fulfillment_method_code == "delivery" and row.service_level_code == "extended"
                and row.currency_code == currency and row.is_active and row.approval_status == "approved"):
            code = row.area_code.removeprefix(INTERSTATE_PROVIDER_PREFIX)
            if code and code not in {"abc", "fez", "fez_interstate"}:
                selected.setdefault(code, row)
    return sorted(selected.items())


def interstate_rate_seeds():
    for store in ("uby", "trr"):
        for code, (label, amount) in INTERSTATE_RATE_DEFAULTS.items():
            yield dict(
                rule_name=label, store_code=store, scope_type="interstate_rate",
                area_code=code, area_label=label, fulfillment_method_code="delivery",
                service_level_code="extended", customer_charge_amount=Decimal(amount),
                currency_code="NGN", priority=100, approval_status="approved",
                approved_by="system_seed", approved_at=datetime.now(UTC),
            )


def resolve_interstate_rate(snapshot, *, provider: str, state: str, zone: str, currency: str):
    if provider == "abc":
        key = f"abc_{state}" if f"abc_{state}" in INTERSTATE_RATE_DEFAULTS else "abc_default"
    else:
        key = f"fez_{zone}" if f"fez_{zone}" in INTERSTATE_RATE_DEFAULTS else "fez_north_central"
    candidates = [row for row in snapshot.pricing_rules
                  if row.scope_type == "interstate_rate" and row.area_code == key
                  and row.fulfillment_method_code == "delivery" and row.service_level_code == "extended"
                  and row.currency_code == currency and row.is_active and row.approval_status == "approved"]
    # Snapshot already enforces store/channel scope. Prefer a channel-specific row.
    candidates.sort(key=lambda row: (row.channel_code is None, row.priority, str(row.id)))
    if candidates:
        rate = candidates[0]
        return Decimal(rate.customer_charge_amount), str(rate.id)
    # Preserve quotes for pre-existing integrations with unconfigured store codes.
    # Both supported stores are initialized with editable rows before serving.
    return Decimal(INTERSTATE_RATE_DEFAULTS[key][1]), None
