---
id: finance
title: Finance
---

# Finance

Use this guide when an order needs payment review, refund review, settlement context, or finance approval.

Finance owns money-sensitive actions. Customer Service can request a refund after speaking to the customer, but Finance reviews and completes finance-controlled work.

## Daily flow

| Queue | What it means | What you do |
| --- | --- | --- |
| Finance Review | A refund, payment, or settlement issue needs Finance | Review the case and payment context. |
| Needs Resolution | An open case blocks the order | Read the issue before taking action. |
| Completed finance action | Finance work is done | The order can return to the correct operational path if allowed. |

## Review a refund request

Use this when Customer Service sends a partial or full refund case to Finance.

1. Open **Finance Review**.
2. Open the order.
3. Read the resolution note.
4. Check whether the request is partial or full.
5. For partial refunds, confirm the affected product and amount.
6. Check payment evidence and source reference where available.
7. Approve, complete, or escalate according to the available action.

What happens next: Cart Titan records the finance decision and the order either continues or stays blocked depending on the case.

Important rule: do not approve a refund without checking the order and payment context.

## Complete a partial refund

Use this when only one product or part of the order should be refunded.

1. Confirm the affected product.
2. Confirm the refund amount.
3. Confirm the customer decision from Customer Service notes.
4. Record the finance action.
5. Add a clear finance note.

Good note example: `Partial refund approved for unavailable TIAM Vita B3 only. Remaining items can continue.`

Important rule: partial refund should not cancel the whole order unless the case says so.

## Complete a full refund

Use this when the whole order should be refunded.

1. Confirm the case says **Full Refund**.
2. Confirm the customer requested cancellation/refund for the whole order.
3. Check the payment reference.
4. Record the finance decision.
5. Add a finance note.

What happens next: fulfillment remains blocked for that order.

Important rule: do not send a full-refund order back to picking, packing, or dispatch.

## Resolve payment issues

Use this when the order has a payment mismatch, missing reference, or unclear settlement state.

1. Open **Finance Review**.
2. Open the affected order.
3. Check payment status, settlement status, and payment reference.
4. Compare the payment evidence with the order total.
5. Add a note explaining the finance decision or blocker.
6. Escalate if the evidence is insufficient.

Important rule: if payment truth is unclear, do not mark the finance issue resolved.

## Review provider settlements

Use **Settlement Review** when Finance needs to review a Paystack, OPay, or SeerBit payout before it is posted to Odoo.

1. Open **Settlement Review**.
2. Choose the provider payout.
3. Review gross amount, fees, expected bank amount, matched transactions, and exceptions.
4. Resolve every exception with a clear note.
5. Post to Odoo only after the payout has zero open exceptions.

Detailed tutorial: [Review provider settlements](./settlement-review.md)

Important rule: order-level payment review and provider settlement review are different. Order payment review asks whether one order was paid. Settlement review asks whether the provider payout reconciles and can safely post to Odoo.

## Separation of duties

| Team | Can request | Can approve/complete |
| --- | --- | --- |
| Customer Service | Customer decision and refund request | No |
| Order Processing | Physical picking/packing updates | No |
| Logistics | Handover/delivery updates | No |
| Finance | Finance review and refund action | Yes, if role permits |

## What not to do

- Do not perform warehouse or logistics actions from Finance.
- Do not approve unclear refund requests.
- Do not ignore payment mismatch notes.
- Do not expose payment details outside the required finance workflow.

## Links

- Open Cart Titan: https://orders.buybetter.ng
- Full guide: https://orders.buybetter.ng/docs/
- Settlement Review guide: https://orders.buybetter.ng/docs/settlement-review/
- Customer Service guide: https://orders.buybetter.ng/docs/customer-service/
- Operating rules: https://orders.buybetter.ng/docs/rules/
