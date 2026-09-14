---
id: order-processing
title: Order processing
---

# Order processing

Use this guide when you are printing, picking, packing, or pausing an order because something could not be picked.

Order processing owns the physical order flow from **Needs Print** through **Packing**. Your job is not to fix customer or finance issues. Your job is to record exactly what happened during picking and move the order only when the physical work is actually done.

## Daily flow

| Queue | What it means | What you do |
| --- | --- | --- |
| Needs Print | Order is ready to start | Print the packing slip. |
| Ready to Pack | Products need to be picked | Pick the products, then mark picked or mark pending. |
| Needs Resolution | Something is blocking the order | Do not continue until the issue is resolved. |
| Packing | Picking is complete | Pack the order for QC. |

## Process a new order

Use this when an order appears in **Needs Print**.

1. Open **Orders**.
2. Open the **Needs Print** queue.
3. Open the order.
4. Check the customer name and product list.
5. Print the packing slip.
6. Use the packing slip to prepare the order for picking.

What happens next: the order can move into the picking/packing flow.

Important rule: do not print or continue an order if Cart Titan says it is blocked by an open exception.

## Pick an order

Use this when an order appears under **Ready to Pack**.

1. Open **Orders**.
2. Open the **Ready to Pack** queue.
3. Open the order.
4. Pick every product and quantity shown.
5. If everything was found, select **Mark Picked**.
6. Confirm the action.

What happens next: the order moves forward for packing and QC.

Important rule: do not mark an order picked if any product is missing.

## Mark a product unavailable

Use this when one or more products cannot be found while picking.

1. Open the affected order.
2. Select **Mark Pending**.
3. Choose **Product unavailable** as the reason.
4. Confirm the assigned team is **Customer Service**.
5. Tick every product that is missing.
6. Enter the missing quantity for each selected product.
7. Add a note if useful, for example: `Checked shelf and overflow bin. Item is not available.`
8. Select **Mark Pending**.

What happens next:

| Step | Owner |
| --- | --- |
| Order pauses | Cart Titan |
| Product issue is opened | Cart Titan |
| Customer is contacted | Customer Service |
| Customer chooses replacement or refund | Customer Service |
| Order returns to the right queue | Cart Titan |

Important rule: the original product lines stay unchanged until Customer Service records the customer decision.

## Pack an order

Use this after an order has been picked and has no open exception.

1. Open the order.
2. Confirm all products are present.
3. Pack the products.
4. Select the packing action available to your role.
5. Add a note only if something unusual happened.

What happens next: the order is ready for QC or the next controlled step.

Important rule: do not pack an order that still shows **Needs Resolution**.

## What not to do

- Do not swap products yourself.
- Do not mark an order picked when a product is missing.
- Do not edit or decide refunds.
- Do not perform finance actions.
- Do not move an order forward just to clear a queue.

## Links

- Open Cart Titan: https://orders.buybetter.ng
- Full guide: https://orders.buybetter.ng/docs/
- Customer Service guide: https://orders.buybetter.ng/docs/customer-service/
- Operating rules: https://orders.buybetter.ng/docs/rules/
