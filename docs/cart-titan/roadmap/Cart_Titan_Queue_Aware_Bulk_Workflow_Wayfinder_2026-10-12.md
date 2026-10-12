# Cart Titan Queue-Aware Bulk Workflow Wayfinder

Date: `2026-10-12`
Status: deployed and verified on staging and production.
Parent: [CT-021](../tickets/CT-021-cart-titan-queue-aware-bulk-workflow.md)

## Destination

Operators can select orders in their current queue and perform the same valid next action as on an individual order. The primary bulk control names the action and count, such as **Mark 12 orders as picked**. Existing permissions, independent QC, fulfilment prerequisites, and audit history continue to apply per order.

A batch must never appear successful when no update requests ran. Partial completion must identify exactly what changed and what still needs attention.

## Verified baseline

- Production and staging latest successful deployment: `2b43978ce6dc241cfed1d25af5cc90358f285db3`.
- [Production deployment](https://github.com/adminbuybetter/cart-titan/actions/runs/37759377941), [staging deployment](https://github.com/adminbuybetter/cart-titan/actions/runs/37703037488).
- Both publicly served `/assets/index-BVeEq1eJ.js`; SHA-256 `c59bd44fb7d16fd0331fa59a41d227541f94bd57cd74e8a931ea5833c183b4c0`.
- Local nested Cart Titan checkout was `ab70eec` with unrelated local edits. It is not the release baseline. Recheck the approved deployed SHA before implementation, then work in an isolated checkout based on that release.
- [Recorded audit evidence](../audits/Cart_Titan_Bulk_Workflow_Audit_2026-10-12.json).

The seven non-print bulk actions share a dispatcher that creates async functions without invoking them. Promise.allSettled treats those functions as successful values. Selection clears and queues refresh, but no mutation request runs. This was introduced by [8e8e849e, 14 September](https://github.com/adminbuybetter/cart-titan/commit/8e8e849ea2abfe801a8b16a50698ed1ee22aeae6).

Affected: pick, QC pass, rework, pickup notification, pickup arrival, pickup completion, provider handover. Bulk printing has a separate handler.

Already present in the deployed release:
- picking shown only when all selected orders are Ready to Pack;
- QC/rework shown only when all selected orders are Picked;
- selection clears when switching queue rails;
- standard and 4x6 printing;
- per-order state checks and independent-QC enforcement.

Do not reimplement these from the older local checkout or regress the current print/finance changes.

## Audit proof and limits

- 36 existing deployed frontend route tests passed.
- Seven selected backend workflow tests passed.
- Two isolated UI probes reproduced the non-print no-op and pickup actions exposed for a delivery selection.
- Three isolated backend probes accepted provider handover for a pickup order, an unassigned delivery, and a Ready delivery whose payment was no longer cleared. Each returned HTTP 200 and transitioned to In Progress.
- Backend probes used in-memory test data with external notification emission mocked. No live orders were changed.
- No authenticated walkthrough of the reporting user's account was performed. Why that particular account sees only printing has not been independently established.
- Concurrent PostgreSQL writes were not exercised during the audit; the implementation must prove concurrency safety rather than assume it.

## Scope

Include normal Orders and Logistics progression, permitted reprints, provider assignment, delivery completion, and pickup readiness/collection actions.

Keep finance approvals, refunds, cancellation, reconciliation overrides, provider exceptions and manual order creation in their existing dedicated flows. Bulk versions of money-changing or exception actions need their own input and review contract; a generic status picker must not introduce them.

No Woo stock-guard changes, Odoo product corrections, Ymir recovery replay, or unrelated deployment cleanup belongs to this workstream.

## Queue and action contract

| Selection | Primary next action | Secondary or prerequisite actions |
|---|---|---|
| Needs Printing | Print selected | Choose standard or 4x6 format; show blocked reasons before mutation |
| Ready to Pack | Mark selected as picked | Permitted reprint |
| Picked | Pass QC for selected | Return for rework; independent-QC eligibility per order |
| Ready delivery, unassigned | Assign provider | Only approved compatible provider choices |
| Ready delivery, assigned | Record handover | Required provider reference/notes according to existing policy |
| Ready pickup awaiting transfer | Record arrival | Notification/collection unavailable until actual arrival |
| Ready locker pickup awaiting deposit | Record deposit, where existing route authority permits | Preserve provider-managed locker events; do not fabricate deposit |
| Ready pickup available | Complete collection after actual collection | Send/resend ready notification through existing policy |
| In Progress delivery | Mark delivered | Require existing assignment, required evidence/inputs and permitted actor |
| Completed or unresolved exceptions | No forward bulk transition | Existing permitted inspection/export/exception actions |

A queue is a useful default, not proof of eligibility. Fulfilment route, payment/actionable state, provider assignment, pickup availability, QC actor and changes by another operator can differ within a queue.

## Shared interaction and execution rules

1. A common action definition supplies individual and bulk labels, input requirements and eligibility. Backend validation remains authoritative at execution time.
2. Show a count-bearing primary action and valid secondary actions. Explain blocked selections. Never silently reinterpret a pickup as a delivery or skip a workflow stage.
3. When some selected orders are ineligible, show eligible and blocked counts and reasons. Executing a subset must explicitly say **Apply to N eligible orders**; it must not imply all selected orders will change.
4. Snapshot the selected IDs at submission. The initial scope is the visible page, labelled **Select all on this page**. Do not silently implement all matching orders across pages.
5. Clear selection on queue, search, filter and page changes; disable submission while displayed rows are refreshing. Preserve failed selections after a completed batch instead.
6. Track an outcome per order: updated, already completed by this request/no change, skipped because eligibility changed, or failed with a reason. Always refresh affected queues/counts after any completed attempt, including partial failures.
7. Deselect successes and keep unresolved rows selected where still visible. The result panel must retain references to rows that left the current queue. Retry failed work only.
8. Use bounded execution (initial maximum four concurrent per-order requests), prevent duplicate submission while running, and avoid a request storm for the 100-row default/250-row maximum page.
9. Validate permission and current eligibility immediately before the transition. Protect competing updates with transactional locking or an equivalent conditional update. A timeout is an unknown outcome until reread/reconciled; do not blindly repeat notifications or provider submissions.
10. Record actor, order, action and outcome through existing audit mechanisms. Repeated or concurrent attempts must not duplicate transitions, handovers, provider assignments or external side effects.
11. Keep the existing backend operations and notification/provider contracts. No direct Woo/Odoo status write shortcuts. Do not require a new global status machine or durable batch subsystem unless the implementation demonstrates why the existing operation boundaries cannot meet these criteria.

## Execution slices

| Ticket | Outcome | Type | Blocked by |
|---|---|---|---|
| [CT-021.1](../tickets/CT-021.1-restore-safe-bulk-workflow-execution.md) | Restore safe execution of existing bulk actions | AFK | None |
| [CT-021.2](../tickets/CT-021.2-make-bulk-picking-and-qc-follow-queue-progression.md) | Make bulk picking and QC follow queue progression | AFK | CT-021.1 |
| [CT-021.3](../tickets/CT-021.3-enforce-delivery-handover-eligibility-in-bulk.md) | Complete the guarded bulk delivery handover flow | AFK | CT-021.2 |
| [CT-021.4](../tickets/CT-021.4-complete-route-aware-bulk-pickup-workflow.md) | Complete the route-aware bulk pickup workflow | AFK | CT-021.2 |
| [CT-021.5](../tickets/CT-021.5-add-compatible-bulk-provider-assignment.md) | Add compatible bulk provider assignment | AFK | CT-021.3 |
| [CT-021.6](../tickets/CT-021.6-add-guarded-bulk-delivery-completion.md) | Add guarded bulk delivery completion | AFK | CT-021.3 |
| [CT-021.7](../tickets/CT-021.7-prove-bulk-workflows-on-staging-and-promote-exact-release.md) | Prove bulk workflows on staging and promote the exact release | HITL | CT-021.1–CT-021.6 |

AFK describes a self-contained implementation ticket, not permission to merge or deploy. The release ticket is HITL for operator acceptance of staged workflows. User authorization in the active implementation session governs external actions.

CT-021.1 is an inseparable safety repair: do not enable the shared logistics dispatcher without enforcing the missing handover checks or explicitly keeping unsupported actions unavailable. Later slices improve complete operator flows; they must not be used to postpone that minimum safety fix.

CT-021.2 establishes the reusable result/eligibility pattern through picking and QC. CT-021.3 and CT-021.4 extend it to delivery and pickup. CT-021.5 and CT-021.6 add the missing delivery actions.

## Release proof

- Real bulk clicks make the expected API mutations, and persisted statuses/timeline events change exactly once.
- State/role menu matrix, independent QC, payment holds and incompatible route/provider cases are covered.
- Partial success, stale selections, page/filter changes, double-clicks, retries after uncertain responses and concurrent operators are covered.
- Pickup arrival/deposit/availability and provider delivery remain distinct; required collection proof is preserved.
- Email/provider side effects occur only for genuine transitions or explicitly requested resends.
- Standard and 4x6 print artifacts, QR links, individual actions and finance surfaces retain deployed behavior.
- API transition/batch safeguards and UI execution tests are mandatory CI checks in staging and production, not only packing-slip or menu-render tests.
- Demonstrate representative flows using approved staging fixtures with real persistence and controlled notification destinations. Capture screenshots and per-order outcomes.
- Promote the exact tested SHA, record runtime versions/health and retain the prior approved release as rollback target. No blanket rollback to the old local checkout.

## Related work

- [Operational handover hardening](../tickets/CT-018-cart-titan-operational-handover-hardening.md)
- [Logistics partner and retrieved orders](../tickets/CT-020-cart-titan-logistics-partner-and-retrieved-orders.md)
- [Operational workflow](../implementation/Cart_Titan_Order_Workflow_Operator_Flow_2026-07-19.md)
- [Execution ticket map](../tickets/CT-Execution_Ticket_Map.md)

## Implementation evidence — 12 October

- Isolated branch based on approved production `2b43978`; no unrelated local changes included.
- Bounded (four concurrent requests) workflow dispatcher, server-derived eligibility, explicit eligible subsets, confirmation inputs, and per-order outcomes/retry.
- Request UUID receipts persist atomically with operations in existing fulfillment audit storage; exact-request reconciliation after unknown network outcomes. Receipts are hidden from the human timeline, which retains normal actor/action events.
- Existing operation services now lock current rows and validate handover prerequisites; bulk transitions defer commit until their receipt is recorded. FEZ automatic submission retains its default behavior and participates in the bulk transaction when invoked there.
- Individual primary actions read the same backend eligibility as bulk actions.
- Pickup collection captures each recipient and acceptance; delivery confirmation and optional costs are per order. Assignment lists the intersection of compatible approved providers.
- 284 backend tests passed, including a real PostgreSQL race between competing operators and concurrent replay of one request. All 58 frontend tests passed, including actual two-order submission for all ten workflow actions, bounded execution, mixed QC eligibility, and lost-response reconciliation. TypeScript and production build passed.
- Both deployment pipelines now require the workflow/backend tests, PostgreSQL concurrency check, and full frontend suite.
- Staging fixtures use `CT021-TEST-*` references and no customer email. Production verification is read-only.
- Prior release `2b43978ce6dc241cfed1d25af5cc90358f285db3` is the rollback target. No schema migration is needed for this release.

## Deployment verification — 12 October 2026

Application release: `b91966a3c3ecc2c8946265a01465957578a8c099`.

- [Staging deployment passed](https://github.com/adminbuybetter/cart-titan/actions/runs/38194859074).
- [Production deployment passed](https://github.com/adminbuybetter/cart-titan/actions/runs/38195475668).
- 285 backend tests and 58 frontend tests passed; TypeScript and production build passed.
- Real PostgreSQL concurrency checks proved competing updates are serialized and repeated request IDs do not duplicate transitions.
- 26 staged browser checks covered all ten non-print actions, standard/4x6 PDFs, independent QC, and partial completion with failed-only retry. Persisted event counts verified no duplicate assignment, handover, completion or retry effects.
- Both environments report the same application commit and serve the identical JavaScript bundle: SHA-256 `96ecd04e5b0a51351aa60ef7a1207be50561aaf8eef5fa5bca02dfe953f71fbd`.
- Production Orders, Logistics and Finance pages, queue APIs, eligibility and selection clearing passed read-only checks, with no browser errors.
- Eight synthetic staging orders, test accounts, provider and routes were removed after validation. They had no customer email; no real customer notifications were sent during testing.
- No production customer orders were advanced for testing. No schema migration was introduced. Rollback target remains `2b43978ce6dc241cfed1d25af5cc90358f285db3`.
- The user's explicit instruction authorized autonomous staging verification and production deployment; no further operator approval was pending.

Local evidence: `outputs/cart_titan_bulk_release_20261012/release-summary.json` in the parent workspace, with API/browser/database evidence and screenshots. The original acceptance checklists are retained for traceability; this section records the actual verification performed.
