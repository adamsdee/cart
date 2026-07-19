# CT-008 Cart Titan post-order resolutions

## Purpose

Build the first controlled post-order resolutions lane for `Cart Titan`.

This lane covers:

- cancellations
- refunds
- replacements
- exchanges
- redelivery

Important Phase 1 posture:

- cancellation and exchange requests may start from customer contact
- but they are opened internally by staff, not by customer self-service
- full physical returns/RMA handling remains out of scope for this first lane

## Must Respect

- [Cart Titan Post-Order Resolutions Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Post_Order_Resolutions_Spec.md:1)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)
- [Cart Titan Operational Model Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Operational_Model_Spec.md:1)

## Scope

- add explicit resolution records
- add operator-facing resolution statuses
- add cancellation/refund/replacement/redelivery workflow
- add payment verification and refund-target visibility for money-changing cases
- add internal intake path for customer-contact-driven cancellation/exchange requests
- connect approved reversal actions to `Ymir`
- keep stock and outbound truth in `Odoo`

## Blocking Edges

- depends on `CT-002` for schema/API foundation
- depends on `CT-003` for operator UI foundation
- depends on `CT-005` for post-handover/provider context
- depends on `Ymir` reversal execution seams for cancellation/refund

## Child Tickets

- [CT-008.1](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.1-resolution-case-schema-and-history.md:1)
- [CT-008.2](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.2-cancellation-and-refund-operator-workflow.md:1)
- [CT-008.3](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.3-ymir-reversal-bridge-for-cancellation-and-refund.md:1)
- [CT-008.4](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.4-like-for-like-replacement-and-redelivery-lane.md:1)
- [CT-008.5](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.5-controlled-exchange-lane.md:1)
- [CT-008.6](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-008.6-payment-verification-and-refund-target-identity.md:1)

## Success

- post-order corrections become explicit case records
- staff can see whether a correction is pending, approved, failed, or closed
- payment-sensitive cases surface real payment evidence and refundability posture
- cancellation/refund execution reaches `Ymir` safely
- replacement and redelivery stop being ad hoc manual improvisations
