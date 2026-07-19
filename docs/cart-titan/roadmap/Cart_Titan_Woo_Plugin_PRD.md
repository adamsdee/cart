# Cart Titan Woo Plugin PRD

Date: `2026-07-10`

## Purpose

Define the Phase 1 product boundary for the `Cart Titan` WooCommerce plugin.

This plugin is not the delivery brain.
It is the storefront adapter between WooCommerce and `Cart Titan`.

## Why This Exists

The live WooCommerce checkout/delivery setup is fragmented across:

- Woo shipping zones
- multiple payment/shipping plugins
- active DB snippets
- theme-specific checkout presentation

Reference audit:

- [WooCommerce Checkout + Delivery Live Audit](/Users/kamsi/Downloads/odoo1/docs/commerce-audits/woocommerce_checkout_delivery_audit_2026-07-10.md:1)

The goal is to replace snippet-driven delivery behavior with:

- one thin Woo plugin
- one controlled delivery quote contract
- one normalized order metadata contract
- one downstream `Cart Titan` order-ingest seam

Legacy extraction reference:

- [Cart Titan TRR Shipping Options 2 Extraction And Normalization Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_TRR_Shipping_Options_2_Extraction_And_Normalization_Spec.md:1)

## Product Boundary

### The Woo plugin owns

- collecting cart and destination context from Woo
- collecting customer fulfillment intent:
  - delivery
  - store pickup
  - locker pickup
- requesting fulfillment options from `Cart Titan`
- rendering the returned options in Woo checkout/cart handoff flow
- persisting the selected fulfillment packet in Woo session
- writing normalized fulfillment/order metadata onto the Woo order
- sending a normalized post-order payload into `Cart Titan`

### The Woo plugin does not own

- delivery pricing rules
- provider selection rules
- serviceability logic
- locker eligibility logic
- operational assignment logic
- actual delivery cost logic
- QC / dispatch / fulfillment workflow
- payment gateway execution
- category/listing/search rendering

Those belong in `Cart Titan`, Woo configuration, or the storefront theme layer.

## Phase 1 User Experience

The customer should still experience Woo checkout, but with delivery logic controlled by the plugin.

Target flow:

1. customer adds product to cart
2. customer enters checkout or cart-handoff step
3. customer chooses fulfillment path
4. plugin persists that fulfillment intent in Woo session
5. plugin sends quote request to `Cart Titan`
6. if pickup or locker is chosen, the plugin reuses the selected location code on revalidation
7. plugin renders only the returned allowed options for that path
8. Woo checkout proceeds with payment as normal
9. plugin writes normalized fulfillment facts onto the Woo order
10. plugin notifies `Cart Titan` after order creation

## Phase 1 Scope

### In scope

- one versioned Woo plugin codebase
- quote request to `Cart Titan`
- rendering returned fulfillment options
- explicit fulfillment intent UI for `delivery`, `store_pickup`, and `locker_pickup`
- replacing active snippet-driven delivery pricing behavior
- replacing active checkout guard snippets where needed
- normalized order meta persistence
- post-order `Cart Titan` ingest call

### Out of scope

- replacing Woo payment gateways
- full headless checkout
- replacing Woo catalog/product/listing pages
- moving all cart math out of Woo
- replacing all promotion logic
- rebuilding the entire storefront theme

## Live Behaviors To Preserve First

The plugin must initially preserve business outcomes already visible live:

- Lagos delivery price differentiation by area/city
- standard / same-day / extreme route distinctions where applicable
- store pickup availability
- locker pickup availability where configured
- shipping-method confirmation safeguards if still desired
- Woo payment handoff after shipping choice is resolved

The goal is parity first, cleanup second.

## Locked Legacy Rule Source

For `TRR`, the primary legacy delivery rule source is:

- active Code Snippets row `shipping options 2`

That snippet is the rule source for migration.
Woo order records are the evidence source for validation.

This distinction matters:

- snippet logic tells us what the system intended
- order records tell us what customers were actually charged and allowed to choose

The plugin replacement should be shaped against both, but the normalized backend config must not be derived from display labels alone.

## Required Runtime Contracts

This PRD depends on:

- [Cart Titan Woo Quote API Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Quote_API_Contract.md:1)
- [Cart Titan Woo Order Meta Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Order_Meta_Contract.md:1)

## Non-Negotiable Technical Rules

- no new checkout/delivery business logic should be added as mutable DB snippets
- pricing logic must move out of Woo snippets and into `Cart Titan`
- the plugin must be able to fail safely:
  - clear fallback state
  - observable errors
  - no silent wrong pricing
- order metadata must be durable enough for later operational ingestion
- plugin behavior must not depend on one specific storefront theme long term

## Success Criteria

- TRR and UBY can both use one controlled Woo plugin path
- delivery pricing no longer depends on active Code Snippets rows
- fulfillment mode is explicit and normalized
- Woo orders persist the same fulfillment facts in a consistent shape
- `Cart Titan` can ingest a normalized order packet after checkout
- the same delivery brain can later be reused for Shopify

## Implementation Shape

Recommended slices:

1. define quote contract
2. define order meta contract
3. scaffold plugin with settings and auth
4. add quote-request seam
5. render returned fulfillment options
6. persist session and order meta
7. send post-order ingest payload to `Cart Titan`
8. retire legacy snippets after parity proof

## Related Workstream

- [CT-006 Cart Titan Woo checkout and fulfillment adapter](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006-cart-titan-woo-checkout-and-fulfillment-adapter.md:1)
