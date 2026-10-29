# Resolution integration with concurrent Cart release — 30 October 2026

Status: local integrated candidate; native financial coordinator and full
connected staging journeys remain incomplete. No refund/swap feature release
has been deployed to Cart staging or production.

The owner warned that several other agents were working on Cart. Remote main
advanced to `76712026f34d731d82b2ba606a5073d968711f35` (PR 41, customer-message
delivery outcomes). Its production run
[40968547579](https://github.com/Buybetterltd/cart-titan/actions/runs/40968547579)
passed. Independent SSH image readback confirmed that merge SHA in both live
Cart containers; live build metadata reported it and staging/live health returned
HTTP 200. Staging reported preceding source `f21aad335b2caed8b64538ba1f16b7cb5ee5adf8`.

## Minimum integration and reuse

Merged current main into a new isolated candidate at `8d30dfa`, leaving the
original dirty worktrees and unselected layout prototypes untouched. Retained
PR 41's customer-message fields, labels and tests. Restored only the functional
pending/decision, Finance evidence, Warehouse confirmation and resolution-history
components into the current order-detail layout. Existing order cards, actions,
permissions and Finance forms remain their owners; queue refund summaries reuse
the existing API financial summary. No ServiceTag, replacement order layout or
packing-slip redesign was incorporated.

Success for this integration means both workstreams are present, existing callers
pass, actual Finance account/physical confirmation remain required, and the
original layout remains usable at desktop and mobile widths. This is distinct
from native financial execution acceptance.

## Verification and limits

- Combined backend resolution/customer-message checks: **90 passed**.
- Combined frontend: **155 passed** with two local workers; unchanged route suite
  separately **38 passed**. Two default-parallel local runs failed the first
  unchanged overview heading wait; the exact cause was not established. No
  assertions, timeouts, test exclusions or deployment checks were changed.
- TypeScript and Vite production build passed. Existing bundle-size advisory
  remains; it was not turned into unrelated bundle work.
- Finance and Warehouse browser checks passed desktop/mobile, no page errors or
  overflow. Explicit journals/quantities and execution blocking were checked;
  writes were intercepted and the original case was read back unchanged.
  Screenshots were visually inspected. These are synthetic UI checks, not native
  storefront execution proof.
- Existing frontend tests modified: **none**. Added the five recovered Finance,
  decision and history test files. Earlier backend checkpoints still contain
  inherited edits to three existing workflow/bootstrap tests; this integration
  did not change them.

Evidence: `/Users/kamsi/Downloads/odoo1/outputs/cart_resolution_release_20261029/`
contains `concurrent-release-resolution-regression.xml`,
`concurrent-release-web-limited-workers.xml`, the two failed default-run reports
and the unchanged route recheck. Browser evidence is in
`outputs/cart_resolution_integrated_20261030/`. The concurrent runtime proof is
`outputs/cart_staging_connection_repair_20261029/concurrent-cart-release-verified.json`.

## Native verification remains separate

Shopify access was repaired using the existing test app/store; Woo staging's
native plugin, routing and mail/HTTP isolation were prepared and verified. Native
cash probes use explicitly tagged synthetic test orders, manual/external test
transactions, no customer receipts and no physical catalog inventory.

A Shopify add-replacement plus original-line-refund probe failed because an
incorrect outstanding balance remained. Its failed assertion/evidence were
retained; that synthetic order was subsequently reduced to zero goods/net
payment/outstanding and archived. Native order edit plus a manual test refund
then verified 100 received minus 20 refunded equals 80 goods/net payment and zero
outstanding. Shopify's GraphQL exact-amount manual-payment field rejected the
non-Plus test plan; its documented external cash import accepted exactly 20,
producing 120 goods/net payment and zero outstanding, with its external reference
recoverable without a second write. These isolated native contracts do not
establish a complete Cart/Odoo/storefront execution coordinator.

Continue checking remote heads, active deployments and actual runtime identities
before every shared environment change. Preserve the latest completed release
and repeat affected checks after integrating intervening work.
