---
id: index
title: Cart Titan tutorial
slug: /
---

# Cart Titan tutorial

Cart Titan is the operations console for BuyBetter order work after a paid WooCommerce order enters the internal queue.

## Daily flow

| Step | Who owns it | What happens |
| --- | --- | --- |
| Needs print | Order processing | Print the packing slip and prepare the order for picking. |
| Ready to pack | Order processing | Pick products, then either mark the order picked or mark it pending with a clear reason. |
| Needs resolution | Customer service | Resolve blocked orders before packing, QC, or dispatch continues. |
| Finance review | Finance | Review refund/payment issues and provider settlement exceptions. |
| Packing | Order processing | Pack the order after all open exceptions are closed. |
| QC | QC or operations lead | Check packed items against the order. |
| Pickup ready | Logistics | Assign dispatch, handover, or store pickup. |
| Collected | Logistics | Record final collection or delivery outcome. |

## Hard rules

- Do not continue packing, QC, or dispatch when an order has an open exception.
- If a product cannot be picked, use **Mark pending** and select the missing item.
- Customer service owns customer contact, replacement, and refund decisions.
- Finance-only actions stay inside finance review permissions.
- Provider payouts are reviewed in **Settlement Review** before clean settlements post to Odoo.
- Every exception must leave an audit trail.

## Open the app

Use [Cart Titan](https://orders.buybetter.ng/) for live operations.
