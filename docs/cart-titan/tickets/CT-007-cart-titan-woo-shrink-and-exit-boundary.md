# CT-007 Cart Titan Woo shrink and exit boundary

## Purpose

Convert `WooCommerce` from a daily business surface into a thinner storefront shell, while making `Cart Titan` the owned operations/decision layer and keeping `Ymir` as the integration spine.

## Must Respect

- [Cart Titan Woo Shrink And Exit Boundary Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Woo_Shrink_And_Exit_Boundary_Spec.md:1)
- [Cart Titan Woo Plugin PRD](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Woo_Plugin_PRD.md:1)
- [Cart Titan DB And Logic Separation](/Users/kamsi/Downloads/odoo1/docs/cart-titan/references/Cart_Titan_DB_And_Logic_Separation.md:1)
- [WooCommerce Checkout + Delivery Live Audit](/Users/kamsi/Downloads/odoo1/docs/commerce-audits/woocommerce_checkout_delivery_audit_2026-07-10.md:1)

## Scope

- lock the business/system boundary so new work lands in the right app
- define the shrink path for `WooCommerce`
- prevent accidental growth of Woo snippets and Woo admin dependence
- prevent accidental growth of low-level channel plumbing inside `Cart Titan`

## Blocking Edges

- depends on `CT-006` for the first Woo adapter lane
- depends on `Ymir` channel-ingest and orchestration seams staying authoritative
- blocks clean retirement of Woo as an internal operations console

## Child Tickets

- [CT-007.1](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-007.1-lock-day-to-day-ops-out-of-woo.md:1)
- [CT-007.2](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-007.2-move-checkout-decision-logic-into-cart-titan.md:1)
- [CT-007.3](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-007.3-keep-channel-normalization-and-retry-safety-in-ymir.md:1)
- [CT-007.4](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-007.4-retire-woo-as-an-internal-ops-surface.md:1)
- [CT-007.5](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-007.5-lock-the-storefront-shell-end-state.md:1)

## Success

- new business decision logic lands in `Cart Titan`
- new low-level channel plumbing lands in `Ymir`
- staff stop using `WooCommerce` as the normal ops console
- `WooCommerce` gets thinner over time instead of becoming more critical
