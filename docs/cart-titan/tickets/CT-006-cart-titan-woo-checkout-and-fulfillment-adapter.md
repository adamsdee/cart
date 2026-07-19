# CT-006 Cart Titan Woo checkout and fulfillment adapter

## Purpose

Build the WooCommerce adapter that moves checkout delivery logic out of active snippets and into `Cart Titan`.

## Scope

- define the Woo-to-`Cart Titan` quote seam
- define normalized Woo order metadata
- scaffold the versioned Woo plugin
- replace snippet-driven delivery pricing behavior
- replace snippet-driven checkout shipping guards where appropriate
- send normalized orders into `Cart Titan`

Do not:

- replace Woo payment gateways in this ticket family
- replace storefront listing/search rendering
- build full headless checkout

## Must Respect

- [Cart Titan Woo Plugin PRD](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Woo_Plugin_PRD.md:1)
- [Cart Titan Woo Shrink And Exit Boundary Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Woo_Shrink_And_Exit_Boundary_Spec.md:1)
- [Cart Titan Woo Quote API Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Quote_API_Contract.md:1)
- [Cart Titan Woo Order Meta Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Order_Meta_Contract.md:1)
- [WooCommerce Checkout + Delivery Live Audit](/Users/kamsi/Downloads/odoo1/docs/commerce-audits/woocommerce_checkout_delivery_audit_2026-07-10.md:1)

## Blocking Edges

- depends on `CT-002.1` for durable `Cart Titan` schema shape
- depends on `CT-002.3` for route / fulfillment service concepts
- depends on `CT-002.4` for backend API foundation
- should align with `CT-001.2` delivery-charge reflection seam
- blocks clean removal of Woo shipping snippets

## Child Tickets

- [CT-006.1](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.1-cart-titan-woo-quote-endpoint.md:1)
- [CT-006.2](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.2-cart-titan-woo-plugin-scaffold-and-settings.md:1)
- [CT-006.3](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.3-cart-titan-woo-checkout-ui-and-session-state.md:1)
- [CT-006.4](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.4-cart-titan-woo-order-meta-persistence.md:1)
- [CT-006.5](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.5-cart-titan-woo-post-order-ingest.md:1)
- [CT-006.6](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.6-trr-uby-parity-and-legacy-snippet-retirement.md:1)
- [CT-006.7](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-006.7-live-rollout-guardrails-and-observability.md:1)

## TDD

- contract tests for quote endpoint first
- plugin session/meta tests first where possible
- parity tests against known TRR/UBY outcomes before snippet retirement

## Success

- Woo delivery logic is versioned code, not active DB snippet truth
- quote and selection are normalized
- orders carry durable fulfillment metadata
- `Cart Titan` receives a normalized downstream order payload
- `WooCommerce` becomes thinner rather than growing as the business logic owner

## Boundary Note

This ticket family makes `WooCommerce` thinner.

It does not turn `Cart Titan` into the low-level integration spine.

Low-level webhook normalization, retry safety, and cross-system orchestration still belong in `Ymir`.
