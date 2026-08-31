# CT-013 Cart Titan free delivery threshold enforcement

## Scope

Make Cart Titan the only authority for the Woo free-delivery threshold.

Free delivery applies only to Lagos (`LA`) delivery-mode Woo quote options when the discounted cart goods subtotal is at least `NGN 120000.00`.

## Blocking Edges

- depends on `CT-006.1`
- depends on `CT-006.3.1`
- depends on `CT-006.4.1`
- reinforces `CT-007.2`
- reinforces `CT-011`

## Child Tickets

- [CT-013.1 Apply free delivery in storefront quote output](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.1-apply-free-delivery-in-storefront-quote-output.md:1)
- [CT-013.2 Harden Woo checkout revalidation and order meta](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.2-harden-woo-checkout-revalidation-and-order-meta.md:1)
- [CT-013.3 Add ingest audit for zero delivery charge anomalies](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.3-add-ingest-audit-for-zero-delivery-charge-anomalies.md:1)

## Acceptance Criteria

- [x] Lagos delivery quote output returns `0` delivery charge at `NGN 120000.00+`
- [x] same delivery option code is preserved when the price becomes free
- [x] quote metadata records threshold, basis, original charge, and discount reason
- [x] Lagos fallback delivery quotes also qualify
- [x] non-Lagos/interstate quotes do not qualify even when the threshold is met
- [x] Woo sends discounted subtotal and revalidates stale selected-price changes
- [x] Woo persists free-delivery facts on order meta
- [x] ingest records an audit event for suspicious zero-charge delivery orders without a free-delivery marker

## Success

Operators can trust that a zero delivery charge came from Cart Titan quote logic, not from an untracked Woo-side override.
