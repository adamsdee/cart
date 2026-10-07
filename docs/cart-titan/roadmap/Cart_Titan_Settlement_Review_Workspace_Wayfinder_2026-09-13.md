# Cart Titan Settlement Review Workspace Wayfinder

Date: `2026-09-13`

## Operating Decision

Manual settlement review belongs in Cart Titan, not Odoo.

Ymir owns provider settlement ingestion, matching, exception creation, and Odoo posting instructions. Cart Titan gives Finance a usable workspace to review the payout, inspect unmatched transactions, decide what happened, and only then allow clean settlements to post to Odoo. Odoo remains the ledger and receives only clean accounting instructions.

## User Flow

1. Finance opens `Settlement review`.
2. Finance sees payout-level cards: total settlements, ready for Odoo, in review, action needed, and settled amount in view.
3. Finance filters by status, provider, or settlement reference.
4. Finance opens one settlement.
5. Cart Titan loads the settlement detail from Ymir.
6. Finance reviews transaction rows and opens exceptions.
7. The exception drawer shows provider reference, amount, provider, Woo/order context, and resolution choices.
8. Until every exception is resolved, `Re-check & Post to Odoo` is disabled.
9. Once clean, Ymir close-control can post the settlement instruction to Odoo.

## Current Implementation

- `CT-019.1`: implemented locally.
- `CT-019.2`: implemented locally.
- `CT-019.3`: implemented locally.
- `CT-019.4`: implemented locally.
- `CT-019.5`: implemented locally.
- Cart Titan API proxies Ymir settlement list/detail behind Cart Titan auth.
- Cart Titan web has a Finance-only `Settlement review` route.
- The first UI slice renders list, KPIs, settlement detail, transaction list, exception review drawer, and blocked Odoo posting state.
- Resolution actions now post Finance decisions to Ymir with action and required note.
- Clean settlements can trigger Ymir close-control and post-to-Odoo through Cart Titan.
- Settlement detail now includes audit history and the main page includes a reports drawer.
- Finance operating docs now include a Settlement Review tutorial page with review, exception-resolution, and clean-posting instructions.

## Tests

- Cart Titan API: `python3 -m pytest tests/test_settlement_review.py`
- Cart Titan web: `pnpm test -- src/routes/route-render.test.tsx`
- Cart Titan web build: `pnpm build`
- Cart Titan docs build: `pnpm build`
- Ymir settlement API: `python3 -m pytest tests/test_settlement_review_api.py tests/test_settlement_posting.py tests/test_settlement_reconciliation.py`

## Remaining Tickets

- Production deployment verification and screenshots remain after the local slice is deployed.

## Guardrails

- Cart Titan must not create fake provider settlement truth.
- Cart Titan must not post directly to Odoo.
- A settlement with open exceptions must not be postable.
- Amount-only matching must remain review-only.
- Finance-only route access is enforced by `settlement_status.read`.
