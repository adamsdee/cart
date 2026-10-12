# CT-021 Cart Titan queue-aware bulk workflow

Date: `2026-10-12`
Status: implemented; deployment verification in progress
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
