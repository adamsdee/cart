# CT-019 Cart Titan settlement review workspace

Status: `implemented_locally`

## Goal

Give Finance a Cart Titan workspace for payout-level provider settlement review before clean settlements are posted to Odoo.

## Scope

- Finance-only settlement list.
- Settlement detail view.
- Transaction exception review drawer.
- Ymir-backed read model.
- Block Odoo posting while exceptions remain.

## Out Of Scope

- Cart Titan direct Odoo posting.
- Cart Titan-owned settlement ledger.
- Fake or manual creation of provider settlement truth without provider/Ymir evidence.

## Child Tickets

- `CT-019.1` Add Ymir-backed settlement review read workspace.
- `CT-019.2` Add audited settlement exception resolution actions.
- `CT-019.3` Add clean-settlement close and post-to-Odoo action.
- `CT-019.4` Add settlement audit log and reports.
- `CT-019.5` Add Finance operating docs and screenshots.

## Test Proof

- `ymir-backend`: `python3 -m pytest tests/test_settlement_review_api.py tests/test_settlement_posting.py tests/test_settlement_reconciliation.py`
- `cart-titan-api`: `python3 -m pytest tests/test_settlement_review.py`
- `cart-titan-web`: `pnpm test -- src/routes/route-render.test.tsx`
- `cart-titan-web`: `pnpm build`
- `cart-titan-web/docs-site`: `pnpm build`

## Remaining Follow-Up

- Deploy the Cart Titan and Ymir slices.
- Capture production screenshots after deployment verification.
