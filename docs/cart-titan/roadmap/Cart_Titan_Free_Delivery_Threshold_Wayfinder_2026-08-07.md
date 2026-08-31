# Cart Titan Free Delivery Threshold Wayfinder 2026-08-07

## Decision

Free delivery for Woo checkout is enforced by `Cart Titan` quote output, not by a WooCommerce free-shipping method or snippet.

The first live threshold is:

- channel: `woocommerce`
- currency: `NGN`
- fulfillment mode: `delivery`
- scope: Lagos (`LA`) destinations only
- threshold: `120000.00`
- comparison: `>=`
- basis: discounted cart goods subtotal when the storefront sends it, otherwise raw cart subtotal

## Why

`Woo` already converts Cart Titan quote options into Woo shipping rates. If free shipping is added as a Woo method, the storefront can show a zero delivery fee without the Cart Titan quote metadata needed by order ingest, printing, finance, and later audit.

The stable KISS rule is:

1. Cart Titan resolves the normal delivery price.
2. Cart Titan applies the free-delivery threshold to the priced delivery option only when the destination state is Lagos (`LA`).
3. Woo displays the exact `checkout_delivery_charge_amount` returned by Cart Titan.
4. Woo revalidates the selected option before payment.
5. Woo persists the quote facts onto order meta.
6. Cart Titan ingest stores the selected charge and raises an audit event when a zero delivery charge arrives without the free-delivery marker.

## Non-Goals

- no Woo free-shipping method
- no checkout snippet that mutates shipping cost outside Cart Titan
- no new option code for free delivery
- no blocking of order ingest for audit-only anomalies in this first slice

## Implementation Tickets

- [CT-013 Cart Titan free delivery threshold enforcement](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013-cart-titan-free-delivery-threshold-enforcement.md:1)
- [CT-013.1 Apply free delivery in storefront quote output](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.1-apply-free-delivery-in-storefront-quote-output.md:1)
- [CT-013.2 Harden Woo checkout revalidation and order meta](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.2-harden-woo-checkout-revalidation-and-order-meta.md:1)
- [CT-013.3 Add ingest audit for zero delivery charge anomalies](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.3-add-ingest-audit-for-zero-delivery-charge-anomalies.md:1)

## Proof

- quote tests cover below-threshold, exact-threshold, Lagos-only scope, and non-Lagos/interstate paid delivery paths
- Woo adapter tests cover discounted subtotal in the quote fingerprint
- ingest tests cover zero-charge anomaly detection and marked free-delivery pass-through
