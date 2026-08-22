# CT-017 Cart Titan handover readiness and CS operating surface

## Scope

Make Cart Titan safe enough to become the day-to-day processing and customer-service workspace.

The work covers commercial reconciliation holds, source-order repair, CS retry controls, Ops / Finance zero-value approvals, Woo to Cart Titan parity monitoring, customer comms recovery, and a CS-facing order summary.

## Blocking Edges

- reinforces `CT-006.5`
- reinforces `CT-006.7`
- reinforces `CT-007.1`
- reinforces `CT-007.4`
- reinforces `CT-008`
- reinforces `CT-010`
- reinforces `CT-014`
- blocks `CT-017.1`
- blocks `CT-017.2`
- blocks `CT-017.3`
- blocks `CT-017.4`
- blocks `CT-017.5`
- blocks `CT-017.6`
- blocks `CT-017.7`

## Child Tickets

- [CT-017.1 Add commercial reconciliation hold for bad source-order shells](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.1-add-commercial-reconciliation-hold-for-bad-source-order-shells.md:1)
- [CT-017.2 Add automatic source reconciliation from Woo through Ymir](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.2-add-automatic-source-reconciliation-from-woo-through-ymir.md:1)
- [CT-017.3 Add CS manual Reconcile from Woo action](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.3-add-cs-manual-reconcile-from-woo-action.md:1)
- [CT-017.4 Add Ops and Finance zero-value exception approval](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.4-add-ops-and-finance-zero-value-exception-approval.md:1)
- [CT-017.5 Add Woo to Cart Titan parity monitor](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.5-add-woo-to-cart-titan-parity-monitor.md:1)
- [CT-017.6 Repair customer comms retry and replay bridge](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.6-repair-customer-comms-retry-and-replay-bridge.md:1)
- [CT-017.7 Add customer-service order summary surface](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.7-add-customer-service-order-summary-surface.md:1)

## Acceptance Criteria

- [ ] suspicious source-order shells are preserved but held from fulfillment
- [ ] CS can retry source reconciliation without commercial override authority
- [ ] Ops / Finance can approve legitimate zero-value exceptions with audit
- [x] Woo paid orders have a parity monitor against Cart Titan operations
- [ ] Cart Titan customer comms actions use Ymir notification truth
- [ ] CS has a structured order summary for fulfillment, provider, payment, escalation, and comms context

## Success

Cart Titan can be handed to processing, logistics, and customer service without relying on Woo as the daily operational fallback.
