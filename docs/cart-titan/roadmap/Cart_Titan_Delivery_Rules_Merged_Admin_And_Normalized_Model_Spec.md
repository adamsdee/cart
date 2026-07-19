# Cart Titan Delivery Rules Merged Admin And Normalized Model Spec

Date: `2026-07-14`

## Problem Statement

The current delivery rule truth is fragmented and operationally weak.

Today:

- live delivery pricing behavior still depends materially on Woo snippet logic
- route eligibility and customer charge are understood together by operators but not modeled cleanly together
- fallback behavior and same-day cutoff behavior exist as real business rules but are not surfaced as first-class editable controls
- a flat all-in-one backend rule shape would be easy to start with, but would lock future change into one tangled concept

The operational need is:

- one simple editing surface for the team
- one truthful backend model that does not confuse eligibility, pricing, fallback, and same-day policy
- one path to migrate current TRR rule truth out of snippet-owned behavior
- one durable rule-history model so old commercial truth is preserved for audit, reconciliation, and historical order interpretation

## Solution

Build one merged `Delivery Rules` admin surface in `Cart Titan`, while keeping a small set of distinct backend rule concepts underneath.

The admin experience should feel like one object:

- one delivery-rules table
- one row per area + fulfillment method + service level
- operators can decide whether an option is allowed and what it costs in one place

The backend should still keep the underlying concerns distinct:

- `delivery_price_rule`
- `delivery_fallback_rule`
- `same_day_eligibility_policy`
- `fulfillment eligibility`

This is not a generic rules engine.
It is a narrow normalized model for the rule types already proven real by current operations.
It must also be append-friendly so rule changes do not destroy prior business truth.

## User Stories

1. As a head ops user, I want one delivery-rules table, so that I can manage delivery charges and route availability without hopping across multiple settings screens.
2. As a head ops user, I want to edit whether `same_day`, `standard`, or `extreme` is allowed for an area, so that the admin surface matches operational routing reality.
3. As a head ops user, I want to edit the customer-facing charge for an allowed route, so that commercial pricing changes do not require code edits.
4. As a head ops user, I want fallback Lagos pricing to be managed explicitly, so that unresolved destinations can still quote safely without pretending to be a real area.
5. As a head ops user, I want the same-day cutoff policy to be editable in one place, so that I do not have to touch many area rows just to change one operational time gate.
6. As an operator, I want the admin table to hide model noise such as `store_code`, so that the screen reflects the real workflow rather than internal scaffolding.
7. As a delivery operations lead, I want area eligibility and pricing to appear together in the UI, so that creating a new route feels like one action.
8. As a backend maintainer, I want pricing and eligibility stored as separate concerns, so that price-only changes do not force policy rewrites and policy-only changes do not force price churn.
9. As a backend maintainer, I want fallback rules separated from canonical area rows, so that fallback behavior never silently overrides a resolved area.
10. As a backend maintainer, I want same-day policy modeled separately from area pricing, so that one cutoff change updates all affected same-day paths consistently.
11. As a quoting service, I want to consume one normalized rule source, so that storefront quote behavior no longer depends on mutable Woo snippet branches.
12. As a product owner, I want the first slice to preserve current TRR business outcomes before cleanup, so that migration does not regress customer-facing delivery behavior.
13. As an auditor, I want rule changes to remain reviewable and attributable, so that delivery charge and route-policy changes can be traced later.
14. As a future implementer, I want the model to support later expansion into pickup, locker, provider capability, promo pricing, and multi-store divergence without a rewrite, so that today’s implementation does not box in tomorrow’s work.
15. As a finance or operations reviewer, I want old delivery price records preserved after a rule change, so that past orders can still be understood against the rule truth that existed when they were quoted.
16. As an operator, I want editing a delivery rule to retire the old rule and create a new one, so that I do not accidentally erase historical commercial truth.
17. As a migration owner, I want the TRR pricing workbook to be importable as seed truth, so that the first normalized dataset comes from an editable business artifact rather than hand-copied rows.

## Implementation Decisions

- The operator-facing experience will be one merged `Delivery Rules` screen.
- The merged screen will not expose `store_code`.
- The first editing row shape should focus on:
  - `delivery_area_code`
  - `delivery_area_label`
  - `fulfillment_method_code`
  - `service_level_code`
  - `is_allowed`
  - `customer_charge_amount`
  - `currency_code`
  - `priority`
  - same-day policy visibility where relevant
  - notes/source
- The backend should not collapse everything into one delivery-rule table.
- The backend should keep only the few rule concepts already proven real:
  - `delivery_price_rule`
  - `delivery_fallback_rule`
  - `same_day_eligibility_policy`
  - `fulfillment eligibility`
- Rule records that affect quoting truth must be append-only in operational behavior.
- Editing a live rule must create a successor row and retire the prior row instead of mutating or deleting the old row in place.
- Retirement should be explicit:
  - prior row remains queryable
  - prior row is marked inactive or retired
  - successor relationship or equivalent audit linkage should be retained where practical
- Deletion should not be the normal path for delivery pricing, fallback, same-day policy, or fulfillment eligibility once a rule has been active.
- `lagos_fallback` must not be represented as a fake delivery area row.
- Same-day cutoff must not be repeated inside every delivery price row.
- The write path should accept merged admin edits and fan them out into the normalized underlying rule tables.
- The write path should implement retirement-aware edits:
  - current rule row is retired
  - successor row is created with the new values
  - historical references remain intact
- The read path should compose those underlying rule tables back into one merged admin read model.
- Current TRR snippet truth and the workbook [trr_delivery_price_rules_2026-07-14.xlsx](</Users/kamsi/Downloads/trr_delivery_price_rules_2026-07-14.xlsx>) should be used as the initial seed/reference dataset for parity.
- The quote engine should move to the normalized rule source only after parity is proven against the extracted TRR logic.
- This work should not attempt a broad generic rules engine or arbitrary rule-combinator system.
- This work should not force immediate multi-store modeling into the operator workflow.

## Testing Decisions

- Good tests should verify external behavior, not persistence internals.
- Prefer high seams:
  - merged delivery-rules query service
  - merged write facade / command handler
  - quote-engine rule resolution behavior
  - admin API contract
  - admin UI table behavior
- Repository tests should confirm that normalized rule rows persist and round-trip correctly where schema behavior matters.
- API tests should prove:
  - merged rows are returned in the expected shape
  - merged edits split into the correct underlying rule records
  - merged edits retire prior live rows instead of overwriting them in place
  - fallback rules do not override resolved areas
  - same-day policy affects availability without mutating price rows
- Quote tests should prove:
  - area-specific price-only change
  - eligibility-only change
  - same-day cutoff change
  - Lagos fallback path when no area resolves
  - a historical order or quote context can still be matched to the prior retired rule truth
- UI tests should prove:
  - operators can edit one merged row
  - `store_code` is absent from the table
  - editing communicates that a new version will be created and the prior version retired
  - fallback and same-day controls are understandable and non-destructive

## Out Of Scope

- building a fully generic delivery rules engine
- redesigning all provider capability and dispatch assignment logic
- full pickup/locker/provider lifecycle modeling beyond the first merged rules surface
- broad multi-store rule administration UX
- replacing every Woo checkout flow in this slice
- immediate UBY parity extraction if the source truth is still not locked

## Further Notes

- Operationally, the UI should feel combined because the team thinks in “what options are offered here and what do they cost”.
- Architecturally, the backend should remain slightly split because those concerns change independently in real operations.
- This is the least-regret shape:
  - combined operator workflow
  - small normalized backend model
  - parity-first migration out of snippet-owned rule truth
  - append-only commercial history for rule changes
