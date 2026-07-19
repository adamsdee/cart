# CT-010 Cart Titan finance review cross-order index

## Purpose

Build the first real `Finance Review` workspace as the finance index across all orders.

This ticket family exists to make the page truthful in one specific way:

- `Orders` stays the operational and per-order entry point
- `Finance Review` becomes the cross-order finance entry point

## Must Respect

- [Cart Titan Finance Review First-Slice Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Finance_Review_First_Slice_Spec.md:1)
- [Cart Titan Post-Order Resolutions Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Post_Order_Resolutions_Spec.md:1)
- [Cart Titan Role Page Access Matrix](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Role_Page_Access_Matrix.md:1)
- [Cart Titan Information Architecture And Page Actions](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Information_Architecture_And_Page_Actions.md:1)

## Scope

- real `Finance Review` route instead of placeholder copy
- sidebar finance slices that filter one shared table
- dense paginated table of finance-relevant orders
- shared finance detail drawer reachable from `Finance Review` and `Orders`
- narrow first-slice finance actions

## Blocking Edges

- depends on `CT-003` queue/page foundation
- depends on `CT-008.2` for controlled refund/cancellation lane behavior
- depends on `CT-008.6` for payment status, settlement status, and refund-target visibility

## Child Tickets

- [CT-010.1](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-010.1-finance-review-route-and-cross-order-table.md:1)
- [CT-010.2](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-010.2-finance-sidebar-slices-and-filter-counts.md:1)
- [CT-010.3](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-010.3-shared-finance-detail-entry-from-orders-and-finance-review.md:1)
- [CT-010.4](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-010.4-finance-review-actions-and-note-flow.md:1)

## Success

- finance can enter one restricted page and see all finance-relevant orders
- sidebar slices filter the same cross-order table rather than creating disconnected sub-pages
- the page does not rely on undefined finance-owner assignment
- the order-level finance detail is consistent between `Orders` and `Finance Review`
