# Cart Titan Grill And Decision Record

Date: 2026-07-08

## Purpose

This document is the compiled grill-and-review pack for the planned `Cart Titan` layer.

It exists to:

- pressure-test the architecture before implementation
- separate `Cart Titan` from `Ymir Core` and `Ymir Ops UI`
- force explicit answers for the main product and operations questions
- give stakeholders one document to review, mark up, and lock

This is not yet the final locked spec.
It is the structured decision pack to review before final implementation planning.

## Clarification: Ymir Ops UI vs Cart Titan

These are **not** just backend vs frontend names for the same thing.

### `Ymir Core`

This is the middleware/platform backend.

It owns:

- integrations
- normalization
- orchestration
- event processing
- retries
- cross-system sync

### `Ymir Ops UI`

This is the frontend/admin surface for `Ymir Core`.

It exists for:

- middleware visibility
- job visibility
- provider runtime visibility
- review/readiness visibility
- safe middleware control actions

It does **not** exist to run daily logistics work.

### `Cart Titan`

This is a separate business application.

It should be the operator-facing system for:

- order processing
- quality control
- dispatch
- provider assignment
- delivery exception handling
- customer delivery feedback

So the split is:

- `Ymir Core` = platform backend
- `Ymir Ops UI` = middleware frontend/admin console
- `Cart Titan` = separate operations product

That is a **system boundary distinction**, not just a frontend/backend distinction.

---

## Decision Set

For each question below:

- `Recommendation` = the answer I recommend we lock
- `Why` = why that answer is better operationally
- `Alternative` = the strongest credible other answer

---

## 1. Should Cart Titan be internal-only at first?

### Recommendation

Yes.
Phase 1 should be internal-only.

### Why

Operationally:

- the immediate pain is on the internal ops side
- customer account / self-service / public UI would slow the first slice down badly
- internal queue, QC, dispatch, and provider control are the real missing workflows today

So the correct move is:

- solve internal operations first
- design the domain so customer-facing features can reuse it later
- do not ship public customer surfaces in the first slice

### Alternative

Build internal ops and customer order-tracking together from day one.

### Why I do not recommend the alternative

It looks elegant on paper, but it creates too much surface area too early:

- customer auth
- customer permissions
- public API shaping
- customer messaging and UX
- security review

That is too much for the first operational slice.

---

## 2. Should Cart Titan be designed to evolve into part of the future storefront layer?

### Recommendation

Yes.
Design the domain model for that future, but do not build the public layer yet.

### Why

Operationally:

- future storefront order tracking, fulfillment visibility, returns, and delivery feedback will likely need the same core objects
- if we design the domain cleanly now, later storefront work reuses it instead of remapping it

So:

- internal-first delivery
- future-storefront-aware model

### Alternative

Treat Cart Titan as purely back-office forever and let a future storefront build a separate model later.

### Why I do not recommend the alternative

That increases future rewrite risk:

- duplicated order-status semantics
- duplicated fulfillment concepts
- remapping provider / feedback history later

---

## 3. What is Cart Titan’s primary job?

### Recommendation

Cart Titan should be the **internal commerce operations control plane**.

### Why

Operationally it should answer:

- what should the team work on now?
- what is blocked?
- what passed QC?
- what is ready for pickup?
- what is waiting for dispatch?
- who is carrying this order?
- what failed and why?

That is the daily operational job to solve.

### Alternative

Make Cart Titan mostly a reporting/visibility dashboard and keep work execution in WooCommerce / Shopify / Odoo.

### Why I do not recommend the alternative

That preserves the current problem:

- fragmented work surfaces
- shared sheet dependence
- store/backend hopping

---

## 4. Where should order intake truth live?

### Recommendation

Raw order-source truth still begins in the sales channels.
Operational truth for internal execution should be normalized into `Ymir Core` and surfaced in `Cart Titan`.

### Why

Operationally:

- WooCommerce / Shopify create the customer order
- `Ymir Core` makes it coherent
- `Cart Titan` makes it actionable

This keeps source truth and internal truth separate but connected.

### Alternative

Treat WooCommerce / Shopify admin as the real operational queue and only mirror order copies into Cart Titan.

### Why I do not recommend the alternative

That would leave the real operational chaos where it already lives.

---

## 5. Should Odoo stay in the middle of fulfillment execution?

### Recommendation

Yes.
`Odoo` should remain the ERP and stock-execution truth.

### Why

Operationally:

- stock reservation
- source bucket deduction
- outbound operation
- replenishment consequences

all already belong there.

Cart Titan should not become a shadow inventory or fulfillment ledger.

### Alternative

Move fulfillment execution fully out of Odoo and let Cart Titan own operational stock movement truth.

### Why I do not recommend the alternative

That would create a second inventory brain.
It is too risky and too expensive right now.

---

## 6. When should Odoo records be created?

### Recommendation

Create the `Odoo sale.order` early, near order ingest, but only once the order is payment-cleared or otherwise operationally valid.

### Why

Operationally:

- stock implications start early once the order is real work
- replenishment and availability truth need the order to exist
- downstream fulfillment should not depend on a late ERP backfill
- unpaid or unresolved payment orders should not start reserving or distorting stock too early

Recommended interpretation:

- `payment_hold` orders may be visible in Cart Titan
- but they should not become part of the actionable queue
- and they should not reserve or deduct stock in Odoo until payment is cleared or the order is otherwise approved for operational execution

### Alternative

Run QC and dispatch internally first, then create the Odoo order much later.

### Why I do not recommend the alternative

That delays stock truth and weakens replenishment control.

---

## 7. Should pick/pack workflow live mainly in Cart Titan or Odoo?

### Recommendation

Operator workflow should live in Cart Titan.
Formal stock-moving execution truth should still land in Odoo.

### Why

Operationally:

- teams need a fast operational queue
- but stock truth still belongs in Odoo

So:

- Cart Titan = workbench
- Odoo = stock record

### Alternative

Make operators do pick/pack directly in Odoo and use Cart Titan only for visibility.

### Why I do not recommend the alternative

That pushes day-to-day ops back into an ERP UX that is not optimized for this queue problem.

---

## 8. What route types should exist on day one?

### Recommendation

Use these as first-class route types:

- `pickup_lekki`
- `pickup_surulere`
- `safe_locker`
- `same_day_delivery`
- `standard_delivery`

### Why

Operationally those are already the real routing distinctions the team works with.

### Alternative

Keep one generic fulfillment queue and use only filters/tags later.

### Why I do not recommend the alternative

That preserves the ambiguity that is already slowing them down.

---

## 9. What should be the internal status model?

### Recommendation

Use a richer internal lifecycle than the channels expose, with only the truly-used floor states mandatory in Phase 1:

- `new`
- `payment_hold`
- `ready_to_pick`
- `packed_pending_qc`
- `qc_failed`
- `ready_for_handover`
- `assigned_to_provider`
- `dispatched`
- `delivered`
- `delivery_exception`
- `returned`
- `cancelled`

### Why

Operationally this reflects how the team actually works.

Important nuance:

- if pickers do not separately mark `picked` today, do not force `picked` as a required state
- keep `picked` as an optional telemetry event if needed later
- first required post-floor checkpoint should be `packed_pending_qc`

### Alternative

Reuse only storefront-style statuses such as:

- pending
- processing
- completed
- cancelled

### Why I do not recommend the alternative

That is too coarse for internal warehouse and dispatch work.

Important modeling note:

- these are operational states, not a rigid set of hardcoded database columns
- the storage model should still be event-friendly and fulfillment-method-agnostic underneath
- the state list is the operator-facing lifecycle, not the entire schema design

---

## 10. Should QC be mandatory before dispatch?

### Recommendation

Yes.
QC should be an explicit gate before sealing and then before dispatch or pickup handover.

### Why

Operationally:

- it matches what the team actually does
- they QC after the order has already been picked and packed
- it stops bad orders from flowing downstream
- it gives visibility into why an order is held

Recommended interpretation:

- floor work can happen continuously
- the first enforced checkpoint is when the order is ready for QC
- QC then decides whether it becomes ready for handover

### Alternative

Make QC optional and only use it for flagged orders.

### Why I do not recommend the alternative

That weakens process control and hides quality failure rates.

---

## 11. What should QC record?

### Recommendation

At minimum:

- pass / fail
- failure reason
- operator
- timestamp
- note

Recommended failure reasons:

- wrong item
- missing item
- damaged item
- quantity mismatch
- packaging issue
- supervisor hold

### Why

Operationally this creates real traceability instead of a vague “held” state.

### Alternative

Only store pass/fail with a free-text note.

### Why I do not recommend the alternative

It is too weak for analytics and exception pattern tracking.

---

## 11C. Should `picked` be a mandatory state in Phase 1?

### Recommendation

No.

### Why

Operationally, if the team does not already stop and mark `picked` separately, forcing that state introduces a new bottleneck.

Cleaner Phase 1 model:

- `ready_to_pick`
- floor team physically picks and packs
- order enters `packed_pending_qc`
- QC decides whether it becomes `ready_for_handover`

`picked` can still exist later as:

- optional telemetry
- station scan event
- SLA metric

### Alternative

Require `picked` as a hard state before packing or QC can proceed.

### Why I do not recommend the alternative

It adds process friction before the floor has the station discipline to support it.

---

## 11A. Should Cart Titan support route-specific print packets and provider manifests?

### Recommendation

Yes.

### Why

Operationally the floor still depends on printed work packets and handover manifests.
If Cart Titan ignores that, staff will keep printing elsewhere and the workflow will stay fragmented.

### Alternative

Leave printing outside the system entirely.

### Why I do not recommend the alternative

That preserves a major piece of the current broken process.

---

## 11B. What should be the default working queue?

### Recommendation

Show only orders that are operationally actionable now:

- paid / cleared
- not cancelled
- not already operationally closed
- waiting for pick, pack, QC, handover, or dispatch work

### Why

Operationally this prevents the team from hunting through stale rows just to find today’s real work.

### Alternative

Show every order by default and rely on manual filtering each time.

### Why I do not recommend the alternative

That recreates the current WooCommerce problem almost exactly.

---

## 12. How should the work queue sort?

### Recommendation

Sort by **actionable recency**, not raw storefront order number.

### Why

Operationally this fixes the exact WooCommerce problem described:

- old orders can re-activate
- status changes matter more than creation position

### Alternative

Sort only by order creation sequence.

### Why I do not recommend the alternative

That recreates the current failure mode.

---

## 13. Should the shared sheet remain part of the process?

### Recommendation

Yes, but only as a transition seam for non-integrated providers.

### Why

Operationally:

- teams already rely on it
- some couriers may not support proper integration

But the sheet should not remain the internal source of truth.

### Alternative

Kill the sheet immediately.

### Why I do not recommend the alternative

That may create operational breakage before the replacement flow is stable.

---

## 14. How should delivery providers be modeled?

### Recommendation

Model provider capability explicitly:

- `api_integrated`
- `portal_manual`
- `sheet_update`
- `in_house`

### Why

Operationally not all providers behave the same way, and the system should admit that instead of pretending they do.

### Alternative

Treat all providers as one generic dispatch object with no capability model.

### Why I do not recommend the alternative

It makes workflow branching messy and hidden.

---

## 15. Where should provider assignment happen?

### Recommendation

Inside Cart Titan.

### Why

Operationally provider assignment is part of the internal decision workflow, not something that belongs in the channel admin.

### Alternative

Let provider assignment happen manually outside the system and only log final outcomes.

### Why I do not recommend the alternative

That loses auditability and makes SLA tracking weak.

---

## 16. Should customer-facing status updates be pushed back to channels?

### Recommendation

Yes.
Cart Titan should keep richer internal states, while `Ymir Core` pushes simplified customer-facing states back out.

### Why

Operationally:

- customers still look at the channel/storefront
- internal teams still need richer states

### Alternative

Do not sync statuses back; force customers to rely only on email or manual support.

### Why I do not recommend the alternative

That creates customer-service load and a fragmented experience.

---

## 16A. Should WooCommerce `completed` be treated as delivered?

### Recommendation

No.

### Why

Operationally the business has clarified that `completed` is currently being used more like:

- picked
- packed
- QC checked
- sealed

That is internal fulfillment completion, not true delivery completion.

### Alternative

Continue treating `completed` as the final delivered state.

### Why I do not recommend the alternative

It would corrupt delivery analytics and provider-performance truth.

---

## 16B. Should the fulfillment model be route-/handover-agnostic instead of delivery-specific?

### Recommendation

Yes.

### Why

Operationally, BuyBetter already has multiple fulfillment methods:

- store pickup
- safe locker
- same-day delivery
- standard delivery

And more may be added later.

So the core model should not assume that every order ends in the same courier-style lifecycle.

The model should stay generic enough that:

- `delivery` is one fulfillment pattern
- `pickup` is another
- `locker collection` is another

### Alternative

Start with delivery-specific modeling and extend later.

### Why I do not recommend the alternative

That would bake the wrong assumptions into the schema, APIs, and dashboards early.

---

## 16C. What is the recommended core schema direction for fulfillment data?

### Recommendation

Use generic records such as:

- `order_operation`
- `fulfillment_route`
- `fulfillment_event`
- `fulfillment_proof`
- `handover_party`

instead of a long list of hardcoded route-specific columns.

### Why

Operationally this gives the business room to add new fulfillment methods without redesigning the entire data model.

It also makes the history cleaner:

- state is derived from events
- proof is attached as its own record
- route-specific differences sit in typed events or proof records, not in dozens of one-off columns

### Alternative

Drive the first design mainly with direct columns such as:

- `delivered_at`
- `delivered_by`
- `pickup_signed_at`
- `pickup_signed_by`
- `sealed_at`
- `qc_checked_at`

### Why I do not recommend the alternative

Some of those fields may still exist later as derived convenience fields, but they should not be the primary model.
If they are primary too early, every new fulfillment method causes schema churn.

---

## 16D. Should pickup proof be first-class from day one?

### Recommendation

Yes.

### Why

Operationally, the current paper-signature pickup process creates an audit gap because nobody realistically rekeys that proof into a durable system record.

So pickup should have its own first-class proof path, such as:

- collector name
- staff confirmer
- timestamp
- optional signature / photo / OTP / QR confirmation

### Alternative

Focus only on courier delivery proof first and defer pickup proof.

### Why I do not recommend the alternative

That would preserve one of the exact manual-control gaps you already called out.

---

## 17. Should Cart Titan own customer delivery feedback?

### Recommendation

Yes.

### Why

Operationally:

- it ties provider performance directly to completed deliveries
- it gives one place to analyze late/poor providers
- it supports future customer-facing order history and trust features

### Alternative

Collect feedback only through external tools or forms.

### Why I do not recommend the alternative

That disconnects the feedback from the order and provider history.

---

## 18. Should Cart Titan include provider scorecards from day one?

### Recommendation

No.
Collect the raw data from day one, but make scorecards a later slice.

### Why

Operationally the first priority is execution, not analytics polish.

### Alternative

Build full provider scorecards immediately.

### Why I do not recommend the alternative

That increases scope too early.

---

## 19. Should Cart Titan support pickup flows and delivery flows in one product?

### Recommendation

Yes.
One product, one internal order-ops control plane, multiple route types.

### Why

Operationally the team is still managing one business order stream with different fulfillment paths.

### Alternative

Build a separate pickup tool and a separate delivery-dispatch tool.

### Why I do not recommend the alternative

That increases fragmentation and reintroduces split visibility.

---

## 20. Should payment-hold orders appear in the same queue?

### Recommendation

Yes, but clearly separated and non-actionable until cleared.

### Why

Operationally:

- teams still need visibility
- but those orders should not contaminate the ready-to-work queue

### Alternative

Hide payment-hold orders entirely from the ops system until cleared.

### Why I do not recommend the alternative

It removes situational awareness and increases surprise when orders reactivate later.

---

## 21. Should Cart Titan allow manual internal notes and exceptions?

### Recommendation

Yes.

### Why

Operationally every real dispatch system needs:

- notes
- handoff context
- exception explanation
- escalation trace

### Alternative

Restrict everything to fixed statuses only.

### Why I do not recommend the alternative

That makes the system brittle and forces side-channel communication.

---

## 22. Should Cart Titan be channel-agnostic but route-aware?

### Recommendation

Yes.

### Why

Operationally:

- order source may change over time
- route/workflow needs remain
- this future-proofs the model against moving off WooCommerce later

### Alternative

Hard-code WooCommerce assumptions into the app first.

### Why I do not recommend the alternative

It would bake in a migration problem from the start.

---

## 23. Should Cart Titan support wholesale and partnerships in the same architecture?

### Recommendation

Yes, structurally.
But do not force the full workflow complexity on day one if retail/ecommerce is the first operational slice.

### Why

Operationally:

- they should fit the same platform
- but their workflow may differ enough to delay their first UI slice

### Alternative

Ignore wholesale and partnerships entirely until much later.

### Why I do not recommend the alternative

That increases the risk of a retail-only model that later does not generalize.

---

## 24. Should Cart Titan itself write directly to Odoo?

### Recommendation

Prefer going through `Ymir Core` seams, not direct ad hoc coupling.

### Why

Operationally this preserves:

- one integration spine
- one retry/audit model
- one orchestration boundary

### Alternative

Let Cart Titan call Odoo directly for convenience.

### Why I do not recommend the alternative

That would blur boundaries and duplicate integration logic.

---

## 25. Should Cart Titan own printing/packing manifests?

### Recommendation

Yes, from Phase 1.

### Why

Operationally printing is part of the real floor workflow today:

- daily work packets are printed
- QC checks against printed invoice/line-item records
- provider handover still needs a manifest

So this is not optional polish.
It is part of the first replacement of the current process.

### Alternative

Leave all printing outside the system indefinitely.

### Why I do not recommend the alternative

That leaves too much operational drift in paper/manual workarounds.

---

## 26. Should Cart Titan include delivery-provider integration management?

### Recommendation

Partially.

Cart Titan should expose:

- assignment
- operational status
- exception handling

But the provider integration runtime itself should still be owned by `Ymir Core`.

### Why

Operationally that is the clean split between product surface and platform spine.

### Alternative

Put both provider runtime logic and provider UI logic fully inside Cart Titan.

### Why I do not recommend the alternative

That would turn Cart Titan into another integration backend.

---

## 27. Should Cart Titan have its own backend, or only a frontend over Ymir Core?

### Recommendation

Start by treating it as a separate application backed by `Ymir Core` APIs.
If needed later, add a Cart Titan-specific backend layer.

### Why

Operationally this is the most surgical start:

- fastest path to product surface
- least duplication
- keeps orchestration in one spine

### Alternative

Create a fully separate backend service for Cart Titan immediately.

### Why I do not recommend the alternative

That is premature unless we already know `Ymir Core` APIs are insufficient.

---

## 28. Should Cart Titan and Ymir Ops UI share auth and design primitives?

### Recommendation

Yes, where possible.

### Why

Operationally:

- internal team identity should be coherent
- visual/admin consistency helps
- permission primitives can be reused

But the products should still remain distinct in purpose.

### Alternative

Treat them as completely separate from day one.

### Why I do not recommend the alternative

That wastes effort and creates internal fragmentation.

---

## 29. Who are the primary day-one users of Cart Titan?

### Recommendation

Primary users:

- order processing staff
- quality control staff
- logistics/dispatch staff
- team leads
- later head of operations

### Why

Operationally those are the people currently working across WooCommerce, sheets, and manual processes.

### Alternative

Make the first users only management/reporting users.

### Why I do not recommend the alternative

That would miss the actual operational pain.

---

## 30. What is the cleanest name to lock now?

### Recommendation

Lock `Cart Titan`.

### Why

Operationally it is:

- memorable
- distinct from `Ymir Core`
- distinct from `Ymir Ops UI`
- thematically aligned with your naming preference

### Alternative

Use a descriptive but flatter name such as:

- `BuyBetter Commerce Ops`
- `BuyBetter Fulfillment Console`

### Why I do not recommend the alternative

Those are clear, but they do not create as strong a system identity and are easier to blur with temporary internal tools.

---

## Recommended Initial Lock Set

If I were locking the first-pass architecture now, I would lock these answers first:

1. `Cart Titan` is a separate application, not part of `Ymir Ops UI`.
2. `Ymir Core` remains the integration and orchestration spine.
3. `Odoo` remains stock and outbound execution truth.
4. Cart Titan starts internal-only.
5. The domain model is future-storefront-aware.
6. Route types are first-class.
7. QC is a required gate after pack and before handover/dispatch, not before picking.
8. Work queue sorts by actionable recency, not storefront numbering.
9. Shared sheet becomes a transition seam, not internal truth.
10. Provider capability is explicit.
11. Customer-facing statuses sync back outward, but Cart Titan keeps richer internal states.
12. Cart Titan talks through `Ymir Core` seams, not direct ad hoc Odoo coupling.
13. Fulfillment modeling is route-/handover-agnostic, not courier-delivery-specific.
14. Pickup proof is first-class.
15. Printing/manifests are a Phase 1 core capability, not a later nice-to-have.

## What I Need From Your Review

For each item, you can mark:

- `keep`
- `change`
- `unclear`

The most important ones to confirm first are:

- internal-only first or not
- exact route types
- exact internal statuses
- QC gate strictness
- fulfillment schema direction
- pickup proof model
- provider model
- sheet transition model
- whether Cart Titan starts as frontend-over-Ymir-Core only, or whether you want a separate backend from day one
