# CT-022 FEZ booking repair and reliability

Date: 19 October 2026
Status: planning complete; implementation not started
Priority: P0 parcel reconciliation; P1 prevention and reliability

## What to build

Repair the demonstrated Abuja locker classification and free-merchandise approval gaps, improve the existing booking-status display, reconcile the affected parcels and establish safe durable FEZ booking behavior. Reuse existing routing, approval, submission and operator surfaces.

The [Wayfinder](../roadmap/Cart_Titan_FEZ_Booking_Repair_And_Reliability_Wayfinder_2026-10-19.md) owns shared scope, baseline, acceptance, blast radius and releases. The [simplicity review](../audits/FEZ_Fixes_Simplicity_Review_2026-10-19.md) explains what to reuse and what to defer.

## Children

1. [CT-022.1 — Reconcile affected parcels](CT-022.1-reconcile-affected-fez-parcels.md): P0, operational evidence dependency.
2. [CT-022.2 — Preserve approved locker selection](CT-022.2-preserve-approved-locker-selection.md): P1, ready for implementation.
3. [CT-022.3 — Approve free goods with paid shipping](CT-022.3-approve-free-goods-with-paid-shipping.md): P1, code ready; provider declared-value check before booking enablement.
4. [CT-022.4 — Show truthful booking status](CT-022.4-show-truthful-fez-booking-status.md): P1, ready for implementation.
5. [CT-022.5 — Verify FEZ reconciliation contract](CT-022.5-verify-fez-reconciliation-contract.md): P1, discovery ready.
6. [CT-022.6 — Durable booking and safe recovery](CT-022.6-durable-fez-booking-and-safe-recovery.md): P1, gated by contract evidence and status support.

## Acceptance criteria

- [ ] Each named parcel has an evidence-backed disposition; ambiguous identity is explicitly unresolved rather than rebooked.
- [ ] Both approved Abuja lockers survive checkout, paid/completed relays and repeated updates without guessed routing.
- [ ] Approved free merchandise with paid delivery can fulfill with correct payment controls and a durable audit.
- [ ] Existing operator surfaces distinguish unbooked, blocked, unknown, confirmed booking and carrier progress.
- [ ] Provider acceptance/reconciliation evidence controls recovery behavior; unknown is never automatically treated as absent.
- [ ] Three booking entry points converge on one durable intent and preserve permissions, payment and QC behavior.
- [ ] New regressions, required complete suites, staging, production checks and rollback evidence accompany each code release.

## Blocked by

No blocker to .2/.4 implementation or .5 investigation. Follow the Wayfinder for partial dependencies and recovery facts. No application changes are included in this planning ticket set.
