from __future__ import annotations

from dataclasses import dataclass


TRR_STORE_CODE = "trr"
UBY_STORE_CODE = "uby"
BUYBETTER_SHOPIFY_STORE_CODE = "buybetter_shopify"


@dataclass(frozen=True)
class StorefrontDefinition:
    store_code: str
    label: str
    channel_code: str


STOREFRONT_DEFINITIONS: tuple[StorefrontDefinition, ...] = (
    StorefrontDefinition(store_code=TRR_STORE_CODE, label="TRR Woo", channel_code="woocommerce"),
    StorefrontDefinition(store_code=UBY_STORE_CODE, label="UBY Woo", channel_code="woocommerce"),
    StorefrontDefinition(store_code=BUYBETTER_SHOPIFY_STORE_CODE, label="BuyBetter Shopify", channel_code="shopify"),
)

STORE_OPTIONS: tuple[dict[str, str], ...] = tuple(
    {"value": definition.store_code, "label": definition.label}
    for definition in STOREFRONT_DEFINITIONS
)
STORE_VALUES = {definition.store_code for definition in STOREFRONT_DEFINITIONS}

_LEGACY_SHOPIFY_STORE_CODES = {"buybetter", "uby", BUYBETTER_SHOPIFY_STORE_CODE}


def delivery_store_code_for_source(source_system: str) -> str:
    """Keep Ymir's source identity separate from Shopify's delivery-rule store."""
    return BUYBETTER_SHOPIFY_STORE_CODE if source_system == "shopify" else source_system


def canonicalize_store_code(store_code: str, channel_code: str | None = None) -> str:
    normalized_store = str(store_code or "").strip()
    normalized_channel = str(channel_code or "").strip().lower() or None
    if normalized_channel == "shopify" and normalized_store in _LEGACY_SHOPIFY_STORE_CODES:
        return BUYBETTER_SHOPIFY_STORE_CODE
    return normalized_store

