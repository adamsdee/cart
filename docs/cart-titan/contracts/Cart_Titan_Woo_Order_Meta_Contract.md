# Cart Titan Woo Order Meta Contract

Date: `2026-07-10`

## Purpose

Lock the Woo order metadata shape written by the Cart Titan Woo plugin.

This contract exists so:

- order facts are normalized across storefronts
- `Cart Titan` ingest can trust a consistent payload
- legacy snippet behavior can be retired without losing fulfillment truth

## Boundary

Writer:

- Woo plugin

Readers:

- `Cart Titan` ingest seam
- future `Ymir` channel adapters if needed
- Woo admin extensions

## Required Meta Fields

Recommended Woo order meta keys:

- `_ct_quote_id`
- `_ct_store_code`
- `_ct_fulfillment_mode`
- `_ct_selected_option_code`
- `_ct_checkout_delivery_charge_amount`
- `_ct_checkout_delivery_currency`
- `_ct_pickup_location_code`
- `_ct_locker_location_code`
- `_ct_service_level_code`
- `_ct_quote_snapshot_json`

## Field Meanings

### `_ct_quote_id`

The `Cart Titan` quote id used for the final selected option.

### `_ct_store_code`

The Woo storefront source:

- `trr`
- `uby`

### `_ct_fulfillment_mode`

One of:

- `delivery`
- `store_pickup`
- `locker_pickup`

### `_ct_selected_option_code`

The exact selected option returned by the quote API.

### `_ct_checkout_delivery_charge_amount`

The customer-facing delivery amount charged at checkout.

This is not the internal provider cost.

### `_ct_checkout_delivery_currency`

Normally `NGN` in Phase 1.

### `_ct_pickup_location_code`

Store pickup location code if applicable.

Nullable for delivery.

### `_ct_locker_location_code`

Locker location code if applicable.

Nullable for delivery and store pickup.

### `_ct_service_level_code`

Examples:

- `same_day`
- `standard`
- `extended`
- `pickup`
- `locker`

This value should be forwarded unchanged in the post-order ingest payload so `Cart Titan` can persist the canonical service level on the operational order record.

### `_ct_quote_snapshot_json`

Canonical serialized quote/selection payload used for downstream ingest.

This should contain the returned fulfillment facts the backend needs without re-deriving them from display labels.

## Optional Meta Fields

Optional but recommended:

- `_ct_delivery_area_code`
- `_ct_delivery_area_label`
- `_ct_provider_hint`
- `_ct_quote_expires_at`
- `_ct_resolution_source`
- `_ct_quote_status`
- `_ct_unavailability_reason`
- `_ct_rule_refs_json`

## Serialization Rules

- numeric money values should be stored in a stable machine-readable form
- snapshot JSON should preserve codes, not only display labels
- snapshot JSON should be treated as immutable historical record for that checkout

## Phase 1 Ingest Rule

After Woo order creation, the plugin should send a normalized packet into `Cart Titan`.

That packet should prefer:

- meta codes
- quote snapshot
- order lines

and should not rely on parsing rendered shipping labels.

## What Not To Store As Truth

Do not treat these as canonical operational truth:

- human-readable shipping line labels only
- theme-rendered text only
- plugin-internal temporary DOM state

The durable truth must be in normalized order meta.

Additional recommendation after the first in-repo plugin build:

- store resolution source explicitly
- store decision status explicitly
- store rule references in machine-readable JSON

That keeps support, ingest, and diagnostics from needing to re-derive operational truth from labels or partial snapshots.

## Relationship To Odoo

This metadata supports later downstream reflection of:

- checkout delivery charge

Actual provider-side delivery cost remains separate and should be captured later by `Cart Titan` operational flow.

## Related Contracts

- [Cart Titan Woo Quote API Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Quote_API_Contract.md:1)
- [WooCommerce Checkout + Delivery Live Audit](/Users/kamsi/Downloads/odoo1/docs/commerce-audits/woocommerce_checkout_delivery_audit_2026-07-10.md:1)
