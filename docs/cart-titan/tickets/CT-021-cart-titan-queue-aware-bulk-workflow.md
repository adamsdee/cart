# CT-021 Cart Titan queue-aware bulk workflow

Date: `2026-10-12`
Status: deployed and verified
Priority: P0 execution regression; P1 workflow completion

## What to build

Make normal Orders and Logistics bulk actions execute reliably and follow each selected order's valid next step. Repair the deployed non-print no-op, enforce backend prerequisites, expose progression in the UI, report per-order outcomes and add the missing provider assignment, locker deposit and delivery completion actions.

The approved implementation contract, evidence, baseline and scope boundaries are in the [wayfinder](../roadmap/Cart_Titan_Queue_Aware_Bulk_Workflow_Wayfinder_2026-10-12.md).

## Acceptance criteria

- [ ] Existing non-print actions execute real mutations rather than clearing selection without updates.
- [ ] Individual and bulk actions use consistent eligibility, required inputs and authoritative backend validation.
- [ ] Invalid delivery/pickup handovers and uncleared orders cannot progress through bulk or individual API calls.
- [ ] Partial failures, stale state, retry and concurrent operators produce truthful per-order outcomes without duplicate effects.
- [ ] Routine workflow progression is available with a clear action/count and existing permissions.
- [ ] Missing assignment, deposit and delivered actions are completed within their route-specific rules.
- [ ] Staging acceptance and exact-release production verification are recorded.

## Child tickets

- [CT-021.1: Restore safe execution of existing bulk actions](CT-021.1-restore-safe-bulk-workflow-execution.md) — planned
- [CT-021.2: Make bulk picking and QC follow queue progression](CT-021.2-make-bulk-picking-and-qc-follow-queue-progression.md) — planned
- [CT-021.3: Complete the guarded bulk delivery handover flow](CT-021.3-enforce-delivery-handover-eligibility-in-bulk.md) — planned
- [CT-021.4: Complete the route-aware bulk pickup workflow](CT-021.4-complete-route-aware-bulk-pickup-workflow.md) — planned
- [CT-021.5: Add compatible bulk provider assignment](CT-021.5-add-compatible-bulk-provider-assignment.md) — planned
- [CT-021.6: Add guarded bulk delivery completion](CT-021.6-add-guarded-bulk-delivery-completion.md) — planned
- [CT-021.7: Prove bulk workflows on staging and promote the exact release](CT-021.7-prove-bulk-workflows-on-staging-and-promote-exact-release.md) — planned

## Blocked by

None for planning and CT-021.1. Follow the child dependency graph for implementation.

## Scope boundary

This is the normal fulfilment workflow. Finance/refund/cancellation exceptions retain their dedicated controls. The work does not include the separate Woo negative-stock incident or Odoo/Ymir recovery.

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
