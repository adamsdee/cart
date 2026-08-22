# Cart Titan Handover Readiness Wayfinder 2026-08-22

## Decision

Cart Titan becomes the day-to-day operational surface for fulfillment and customer service.

WooCommerce remains the storefront and source-order truth for now, but operators should not need Woo for ordinary processing, customer status checks, or communication recovery.

## Why

BuyBetter is separating storefront commerce from operations. Fulfillment, customer service, customer communication evidence, and escalation work should move into Cart Titan because they are operational workflows.

This is only safe if Cart Titan refuses to let bad source-order shells enter fulfillment.

The highest-risk case is a paid customer order that arrives in Cart Titan as an empty or zero-value operation. That can produce the worst outcome: the customer paid, but the order never enters a reliable fulfillment path.

## Locked Policy

Cart Titan must not drop suspicious orders.

Cart Titan must not allow suspicious orders into normal fulfillment.

Suspicious source orders go through this escalation ladder:

1. system auto-reconciles from Woo / Ymir
2. customer service manually retries source reconciliation
3. Ops or Finance approves a true zero-value exception, or blocks/cancels it

Customer service can retry repair. Customer service cannot approve a true zero-value order for fulfillment.

## Locked Vocabulary

`needs_reconciliation`

- operational hold state
- means the order exists, but cannot be fulfilled yet
- appears in an operator-visible exception queue

`commercial_snapshot`

- the order facts Cart Titan needs before fulfillment
- includes positive quantity lines, commercial total, customer, route, and payment state

`commercial_invariant`

- the rule that decides whether an order can enter fulfillment
- requires positive items and a non-zero payable total unless an approved exception exists

`source_reconciliation`

- a fetch/rebuild attempt from Woo / Ymir source truth
- can be automatic or manually triggered by customer service

`zero_value_exception`

- an explicit Ops/Finance approval that a real `0` total order may be fulfilled
- intended for legitimate replacement, exchange, goodwill, or correction cases

## Runtime Behavior

### Clean order

1. Woo / Ymir relays the order into Cart Titan.
2. Cart Titan validates the commercial snapshot.
3. If the invariant passes, the order enters `needs_printing`.
4. Fulfillment proceeds normally.

### Bad shell order

1. Woo / Ymir relays an order with missing lines, zero quantity, zero total, or inconsistent totals.
2. Cart Titan persists the operation as `needs_reconciliation`.
3. Cart Titan records the exact block reasons.
4. Cart Titan attempts automatic source reconciliation.
5. If repaired, it releases the order to the correct workflow state.
6. If still bad, it remains visible to CS / Ops with a retry action.

### CS retry

1. CS opens the held order.
2. CS clicks `Reconcile from Woo`.
3. Cart Titan fetches the latest Woo truth through the Ymir bridge.
4. Cart Titan rebuilds lines, total, payment, customer, and route facts.
5. If the invariant passes, the order is released.
6. If it still fails, Cart Titan keeps it blocked and shows the reasons.

### True zero-value exception

1. CS cannot release the order.
2. Ops / Finance reviews the linked source order, payment, refund, replacement, or exchange context.
3. Ops / Finance either approves the exception with a reason and note, or blocks/cancels the order.
4. If approved, Cart Titan records `approved_zero_value_exception` and allows fulfillment.

## Customer Service Surface

CS needs a reliable order view that answers:

- what is the current fulfillment state?
- has payment been captured or verified?
- who printed, packed, QC'd, assigned, handed over, or updated this order?
- which provider or pickup lane owns it now?
- when was it handed over or delivered?
- are there open escalation / resolution cases?
- what customer emails were sent, failed, suppressed, or missing?
- can the right communication be resent safely?

Timeline events are useful for audit, but CS needs structured summaries for common calls.

## Customer Comms Policy

Ymir remains the notification source of truth.

Cart Titan should surface Ymir notification truth and trigger Ymir resend/replay actions.

Cart Titan must not infer email success only from local workflow events.

Required actions:

- resend order confirmation
- retry a failed notification
- send the current-state notification
- send the appropriate catch-up flow for the order's current state

## Non-Goals

- no silent drop of suspicious source orders
- no customer-service commercial override
- no Woo-only operator workaround as the target flow
- no local Cart Titan-only email truth while Ymir owns notification delivery
- no fulfillment action for unresolved commercial holds

## Implementation Tickets

- [CT-017 Cart Titan handover readiness and CS operating surface](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017-cart-titan-handover-readiness-and-cs-operating-surface.md:1)
- [CT-017.1 Add commercial reconciliation hold for bad source-order shells](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.1-add-commercial-reconciliation-hold-for-bad-source-order-shells.md:1)
- [CT-017.2 Add automatic source reconciliation from Woo through Ymir](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.2-add-automatic-source-reconciliation-from-woo-through-ymir.md:1)
- [CT-017.3 Add CS manual Reconcile from Woo action](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.3-add-cs-manual-reconcile-from-woo-action.md:1)
- [CT-017.4 Add Ops and Finance zero-value exception approval](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.4-add-ops-and-finance-zero-value-exception-approval.md:1)
- [CT-017.5 Add Woo to Cart Titan parity monitor](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.5-add-woo-to-cart-titan-parity-monitor.md:1)
- [CT-017.6 Repair customer comms retry and replay bridge](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.6-repair-customer-comms-retry-and-replay-bridge.md:1)
- [CT-017.7 Add customer-service order summary surface](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.7-add-customer-service-order-summary-surface.md:1)

## Proof

- a zero-value source relay creates a visible held order instead of a fulfillable order
- held orders cannot be printed, packed, QC'd, handed over, collected, or provider-updated
- CS can retry source reconciliation but cannot approve a true zero-value exception
- Ops / Finance can approve legitimate zero-value exceptions with durable audit
- every paid Woo order is either present in Cart Titan with a valid commercial snapshot or visible with a blocked reason
- customer comms shown in Cart Titan match Ymir notification truth
- CS can resend or retry customer comms from Cart Titan without using Woo
