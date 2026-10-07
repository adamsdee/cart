---
id: settlement-review
title: Review provider settlements
---

# Review provider settlements

Use this when Finance needs to check a Paystack, OPay, or SeerBit payout before it is posted to Odoo.

Settlement Review answers one question:

**Did the provider payout match the orders/payments we expected, and is it safe to post the money movement to Odoo?**

## When to use this

Use **Settlement Review** when:

- A provider payout has exceptions.
- A provider payout is marked **Ready for Odoo**.
- Finance needs to confirm why money was received but the order/payment record is unclear.
- Finance needs to post a clean settlement to Odoo.

Do not use this page to pick, pack, dispatch, or edit customer orders.

## Daily flow

| Step | What you check | What happens next |
| --- | --- | --- |
| Open Settlement Review | See all provider payouts | Choose a payout to review. |
| Review payout summary | Gross amount, fees, expected bank amount, matched count, exceptions | Confirm whether the payout is clean. |
| Review exceptions | Transactions that Ymir could not safely match | Choose the correct Finance decision. |
| Resolve exceptions | Add a required note explaining the decision | Cart Titan sends the decision to Ymir. |
| Post to Odoo | Only available when there are no open exceptions | Ymir sends the posting instruction to Odoo. |

## Review a payout

1. Open **Settlement Review**.
2. Use the tabs to choose the work bucket.
3. Filter by provider if needed.
4. Search by settlement reference, provider reference, or order number if needed.
5. Select **Review** on the payout row.
6. Check the summary cards:

| Card | Meaning |
| --- | --- |
| Gross amount | Total customer payments in the payout before fees. |
| Fees | Provider fees deducted from the payout. |
| Expected bank amount | What should land in the bank after fees and adjustments. |
| Matched transactions | Transactions safely matched to known payment records. |
| Need review | Exceptions Finance must resolve before posting. |

Important rule: if **Need review** is greater than zero, do not try to post the payout to Odoo.

## Review an exception

Use this when a transaction row is marked **Exception**.

1. Open the payout.
2. Select the **Exceptions** tab.
3. Find the transaction row.
4. Select **Review**.
5. Read the provider reference, amount, date, provider, and Woo/order context.
6. Choose one resolution action.
7. Add a clear note.
8. Select **Save and resolve**.

Good note example:

`Paystack reference 504750_1786096804 belongs to Woo 504750. Order was cancelled after payment, so Finance should confirm refund status before settlement closure.`

## Resolution choices

| Choice | Use when | What it means |
| --- | --- | --- |
| Confirm correct match | The transaction is already linked to the right order/payment | The exception can close because the match is correct. |
| Attach missing payment | The provider proves payment, but Ymir is missing the payment verification row | Ymir should create/link the missing payment evidence. |
| Mark as refunded or reversed | The transaction was refunded, reversed, or should not count as collectible revenue | Finance records that the money movement needs refund/reversal handling. |
| Mark as external/non-Woo transaction | The transaction is real money but not a Woo order | Keep it out of Woo order matching and handle it as external finance context. |
| Escalate | Finance cannot safely decide from the available evidence | Leave a note explaining what needs deeper review. |

Important rule: never resolve an exception just to clear the payout. The note must explain the evidence.

## Post a clean payout to Odoo

Use this only after every exception is resolved.

1. Open the payout.
2. Confirm **Need review** is zero.
3. Confirm the expected bank amount makes sense.
4. Select **Re-check and Post to Odoo**.
5. Wait for the result.
6. Confirm the payout changes to **Posted to Odoo**.

What happens next: Cart Titan asks Ymir to re-check the payout. If the payout is clean, Ymir sends the posting instruction to Odoo. Odoo remains the accounting ledger.

Important rule: Cart Titan does not post accounting entries directly. It only gives Finance the workspace and sends approved actions to Ymir.

## What not to do

- Do not post a payout with open exceptions.
- Do not match a transaction by amount alone.
- Do not mark cancelled orders as unpaid without checking provider evidence.
- Do not use Odoo as the manual review workspace for provider settlement exceptions.
- Do not bypass the note field. Finance decisions must be auditable.

## Quick example

Paystack payout `11700253` contains many transactions.

One transaction says:

| Field | Example |
| --- | --- |
| Provider reference | `504750_1786096804` |
| Amount | `NGN 29,332` |
| Provider status | `Success` |
| Woo order | `504750` |

If Woo says the order was cancelled but Paystack says the customer paid, that is not a normal order-processing issue. It is a Finance exception.

Finance should check whether the customer was refunded, whether the order was cancelled after payment, and whether Odoo has the correct accounting record.

## Done when

You are done when:

- Every exception has a clear Finance decision.
- Every exception has a note.
- The payout has zero open exceptions.
- A clean payout has been posted to Odoo or is intentionally left unposted with a reason.
