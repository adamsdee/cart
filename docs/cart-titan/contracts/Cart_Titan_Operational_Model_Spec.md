# Cart Titan Operational Model Spec

Date: `2026-07-12`

## Purpose

This document defines the proposed operational data model for `Cart Titan`.

It exists to lock the transactional layer before implementation so that:

- workflow states are derived from a coherent model
- pickup, locker, and delivery flows fit one framework
- proof, QC, provider assignment, and handover are first-class
- `Ymir Core` can stay the integration spine without the data layer becoming accidental

This is the operational write-model contract, not the analytics warehouse model.

Related contracts:

- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md)

Reference seam to recover:

- [buybetter-fez-admin-tools.php](/Users/kamsi/Downloads/odoo1/buybetter-fez-admin-tools/buybetter-fez-admin-tools.php:1)
- [fez-logistics-ops-playbook.md](/Users/kamsi/Downloads/odoo1/docs/fez-logistics-ops-playbook.md:1)

Important scope lock:

- `Fez` is the first provider seam to recover as a reference
- it is not the only provider the model should support
- the same operational model must support additional providers and additional operator lanes later without schema rewrite

## Boundary

Locked runtime split:

- `Cart Titan` = operator-facing order operations product
- `Ymir Core` = integration and orchestration spine
- `Odoo` = ERP, stock, and outbound execution truth
- channels = customer storefront truth and customer-facing order surfaces

Locked application/code split:

- `Cart Titan` is not a feature module inside `Ymir`
- `Cart Titan` should have its own `cart-titan-api` and `cart-titan-web`
- `Ymir` keeps its own `ymir-api` and `ymir-web`
- the two systems may share infrastructure, but not shared application packages in Phase 1

Recommended storage split:

- Cart Titan operational records live in the `Ymir Core` operational database in Phase 1
- Cart Titan does not create a second stock ledger
- Cart Titan stores operational workflow truth around order handling, QC, proof, and handover
- `Odoo` remains the source of truth for stock movement and outbound fulfillment execution

## Core Principles

- one business order may have one or more internal fulfillment operations over time
- route type is first-class
- fulfillment method must stay generic enough to support pickup, locker, and delivery
- operator-facing state should be derived from durable operational records, not only raw channel statuses
- proof should be modeled explicitly, not left in notes or paper
- QC is a real gate, not a comment
- provider assignment is operational truth, but provider runtime integration still belongs to `Ymir Core`
- manual provider follow-up for non-API providers is first-class operational work
- provider-originated status updates are first-class operational input
- pending payment orders may be visible, but they are not actionable and should not drive stock execution

## Canonical Modeling Direction

Recommended core records:

- `order_operation`
- `order_operation_line`
- `fulfillment_route`
- `provider`
- `provider_allowed_route`
- `route_proof_policy`
- `fulfillment_event`
- `quality_check`
- `provider_assignment`
- `handover_record`
- `fulfillment_proof`
- `print_batch`

These records should be sufficient to support:

- actionable queues
- route-based filtering
- QC workflow
- pickup proof
- courier handover
- provider configuration
- provider exceptions
- provider-originated delivery updates
- customer-facing status mapping

## Why Not A Delivery-Only Schema

BuyBetter already supports or expects:

- store pickup
- safe locker collection
- same-day delivery
- standard delivery
- wholesale dispatch later

So the model should not assume every order follows:

- dispatch
- in transit
- delivered

Instead, the model should separate:

- route type
- operational state
- handover party
- proof type

That keeps pickup and delivery in one system without abusing courier-only fields.

## Aggregate Shape

### `order_operation`

This is the main operational aggregate for one order’s active fulfillment workflow inside Cart Titan.

One `order_operation` should exist per normalized business order per operational fulfillment attempt.

Locked interpretation:

- a business order may have more than one `order_operation` over its lifetime
- each `order_operation` represents one work cycle / fulfillment attempt
- Phase 1 should usually have one active `order_operation` per order per route at a time
- if fulfillment fails and the business retries operationally, create a new attempt rather than mutating old attempt history into ambiguity

It owns:

- current operational status
- route type
- payment clearance state for actionability
- channel/storefront identity
- checkout delivery charge snapshot
- assignment and exception pointers

It does not own:

- stock truth
- accounting truth
- final product catalog truth

### `order_operation_line`

This stores the order-line snapshot relevant to internal operations.

It exists so the ops system can:

- print correctly
- run QC against expected contents
- record pickup / dispatch proof against the actual items

This is an operational snapshot, not the commercial source of truth for pricing policy.

### Delivery charge and cost tracking

Cart Titan should track delivery money in two separate layers:

- what the customer was charged at checkout
- what the delivery actually costs BuyBetter operationally

Locked distinction:

- checkout delivery pricing may still be configured in the storefront for Phase 1
- but Cart Titan must store that customer-facing delivery charge on the order operation
- Cart Titan must also store or derive the actual provider-side delivery cost as operational truth
- Cart Titan should be able to compare the two so ops and finance can see:
  - estimated vs actual
  - profitable vs lossmaking routes/providers
  - provider overrun or undercharge patterns

### `fulfillment_event`

This is the append-friendly event/history layer.

Recommended rule:

- state may be stored for fast queueing
- but every meaningful operational transition should also create a `fulfillment_event`

Examples:

- payment_cleared
- routed
- slip_printed
- sent_to_qc
- qc_rework_requested
- ready
- provider_assigned
- handover_recorded
- in_progress
- pickup_completed
- delivered
- delivery_exception

### `quality_check`

QC should not be just a status flip.

It should support:

- pass/fail
- operator
- timestamp
- structured reason codes
- note
- optional per-line discrepancy linkage later

### `provider_assignment`

Provider assignment is not the same thing as dispatch result.

This record should capture:

- who the order was assigned to
- in what mode
- when
- under what assignment status
- estimated delivery cost if known at assignment time
- actual delivery cost once the provider confirms or ops records it

Operationally this may involve two different internal actors:

- one actor who assigns and hands the order to the provider
- another actor who follows up later and records provider-side status or final cost

The model should preserve that audit trail rather than collapsing it into one generic dispatch edit history.

Provider runtime interaction remains in `Ymir Core`, but Cart Titan needs the operational assignment record.

Locked rule:

- `provider_assignment` is append-only history
- reassignment should create a new record, not overwrite the previous one
- current assignment is derived from the latest active assignment for the `order_operation`

### Fez / safe-locker reference seam

The old Fez locker flow already proved the right operational pattern:

- provider-specific reference was captured back into the order
- provider-side status was tracked separately from the main commercial order status
- status source was tracked explicitly:
  - system
  - webhook
  - manual override
- manual fallback existed when provider webhook sync did not update cleanly

That seam should be recovered conceptually in `Cart Titan`, but generalized beyond Fez.

Locked interpretation:

- Phase 1 may start by proving the seam with `Fez`
- but the model must stay provider-agnostic:
  - `provider_code` is data, not hardcoded logic
  - provider status mapping is configuration/adapter driven
  - internal operator flow must not assume one provider forever

What to carry forward:

- separate provider-side lifecycle from the main business/commercial order lifecycle
- preserve source-of-update
- allow provider webhook/API and manual fallback to land in one structured history
- preserve provider reference / tracking reference

What to improve:

- move from one latest provider status field to append-only `provider_status_update` history
- support provider-linked/manual/API submissions without requiring a separate always-open provider form surface
- keep the model provider-agnostic, not Fez-specific

### `handover_record`

Handover should be first-class because:

- pickup handover is different from courier dispatch
- safe locker handover is different from direct customer pickup
- operations needs explicit evidence of custody transfer

This record should model the handover moment, not just the final delivery result.

Locked distinction:

- `handover_record` answers who BuyBetter handed custody to, when, and how
- `fulfillment_proof` answers what proves the outcome or confirmation of that handover
- they should stay separate but linked

### `fulfillment_proof`

Proof should be generic and typed.

Examples:

- pickup signature
- staff confirmation
- OTP confirmation
- photo proof
- courier manifest acknowledgement
- delivered proof later

This prevents the model from hardcoding one proof style.

Locked rule:

- proof type should be configurable by route and location
- every pickup flow must capture:
  - collector identity
  - staff confirmation
  - timestamp
  - at least one proof method such as signature, OTP, or QR confirmation

### `print_batch`

Printing is part of the real floor workflow.

This record should support:

- daily work packet generation
- route packet grouping
- provider manifest grouping
- traceability of what was printed and when

Locked rule:

- `print_batch` is first-class in Phase 1 because printing is part of the live floor workflow, not a later reporting concern
- default printing should be explicit operator-triggered printing
- fully automatic printer firing should stay out of the default Phase 1 contract
- if later needed, it should run through a local print agent or print queue, not ad hoc browser behavior

## Recommended Operator-Facing Statuses

These are the operational states the UI should expose.
They are not the only stored records in the model.

- `new`
- `payment_hold`
- `ready_to_pack`
- `picked`
- `ready`
- `in_progress`
- `delivered`
- `delivery_exception`
- `returned`
- `cancelled`
- `pickup_completed`
- `cancelled_complete`
- `refunded_complete`
- `returned_complete`
- `closed`

Important rule:

- `picked` is a required Phase 1 operational state
- it represents the order being picked, packed, and handed to QC
- `qc_failed` may exist as an event or audit reason, but should not be a dominant steady-state queue in the default UI
- `ready` is the single clean user-facing state that means QC-approved and ready for handover / dispatch
- terminal statuses must be split by meaning; do not collapse cancelled, returned, refunded, delivered, and administratively closed records into one ambiguous bucket

## Payment-Cleared Actionability Rule

Orders may enter Cart Titan before they are actionable.

Recommended rule:

- unpaid or unresolved orders can exist as `payment_hold`
- they remain visible for awareness and monitoring
- they do not join the default actionable queue
- they do not create stock-moving work in `Odoo`

Once payment is cleared or the order becomes operationally valid:

- the order becomes actionable
- the related `Odoo sale.order` can be created or activated for fulfillment flow

## Route Model

Recommended first-class route codes:

- `pickup_lekki`
- `pickup_surulere`
- `safe_locker`
- `same_day_delivery`
- `standard_delivery`

Later:

- `wholesale_dispatch`
- `partnership_dispatch`

Route should determine:

- default work queue
- print grouping
- handover mode
- proof expectations
- whether provider assignment is required

Route should not by itself hardcode every downstream status or proof field.

## Provider Config Model

Provider selection should be config-backed, not embedded in workflow code.

Locked recommendation:

- use a first-class `provider` config table
- use a `provider_allowed_route` join so the system knows which providers can serve which routes
- keep provider runtime specifics behind `provider_code` and adapter/mapping seams in `Ymir Core`

This matters because:

- `Fez` is only the first seam
- more providers will be added later
- internal operators must select from allowed providers without the schema becoming provider-specific

## Route Proof Policy Model

Proof requirements should be route-configurable rather than globally hardcoded.

Locked recommendation:

- use a first-class `route_proof_policy`
- define required proof types, optional proof types, and minimum proof count by route

Example posture:

- `pickup_lekki`
  - collector identity
  - staff confirmation
  - signature or OTP or QR

- `standard_delivery`
  - provider status update
  - optional POD/photo when available

- `safe_locker`
  - locker reference / provider confirmation

This keeps proof policy extensible without changing the transactional tables.

## Proof Model

Pickup proof should be first-class from day one.

Recommended proof examples:

- collector_name
- staff_confirmer
- confirmed_at
- signature
- OTP
- QR confirmation
- photo attachment

Delivery/courier proof may later include:

- provider POD reference
- delivered photo
- customer confirmation

Use one proof model with typed proof records, not separate ad hoc note fields for each case.

## Delivered vs Completed

This distinction should stay hard-locked:

- `delivered` = final delivery outcome confirmed
- `pickup_completed` = final pickup outcome confirmed
- `completed` = derived business-close state after the fulfillment outcome is genuinely final
- `cancelled_complete` = the source/customer stop is final and no live fulfillment work remains
- `refunded_complete` = the money reversal is final and no live fulfillment work remains
- `returned_complete` = the post-handover return is final and no live fulfillment work remains
- `closed` = an administrative resolution record kept for audit when the order is no longer actionable

So:

- packed is not completed
- QC passed is not completed
- handed over is not completed
- WooCommerce `completed` should not be treated as delivery truth by default
- WooCommerce cancelled/payment-failed records may be kept as audit records, but they should not re-enter active print, pack, QC, or handover queues

## Terminal Queue Buckets

Terminal queues are not active work queues. They exist so Operations, Logistics, CS, and Finance can answer what happened without reopening the order.

Recommended terminal buckets:

- `Completed`
  - contains `delivered` and `pickup_completed`
  - owned by OP, Logistics, and CS for audit and customer follow-up
- `Cancelled`
  - contains `cancelled_complete`
  - owned by CS, Logistics Lead, Finance, and OP Lead for source-reason and no-handover checks
- `Returned`
  - contains `returned_complete`
  - owned by Logistics, CS, and Finance for return, refund, or exchange review
- `Refunded`
  - contains `refunded_complete`
  - owned by Finance and Head Ops
- `Closed`
  - contains administratively closed records that do not fit another terminal outcome cleanly
  - owned by OP Lead, Logistics Lead, Finance, and Head Ops

Important rule:

- terminal buckets may be searchable and reportable
- they must not count as default actionable work
- they must not create new Odoo stock-moving work unless explicitly reopened by a permitted role

## Delivery cost model

Recommended operational rule:

- `Checkout Delivery Charge` should be snapshotted at the `order_operation` level because it belongs to the customer order
- `Actual Delivery Cost` should be tracked at the provider-assignment or fulfillment-attempt level because the real cost may change when:
  - provider changes
  - the first assignment fails
  - the same order is reassigned
  - manual dispatch pricing is confirmed later

This lets Cart Titan answer:

- what the customer paid for delivery
- what the provider actually cost
- which provider or route produced the delta

Recommended derived metrics:

- delivery margin amount
- delivery margin percent
- provider cost variance against checkout charge

## Relationship To Odoo

Cart Titan should not replace Odoo’s outbound or stock records.

Recommended relationship:

- Cart Titan stores internal operational workflow truth
- `Ymir Core` syncs or commands downstream execution
- `Odoo` remains the truth for:
  - sale order
  - outbound operation
  - picking/delivery record
  - stock source and deduction
  - replenishment consequences

That means:

- Cart Titan may show fulfillment progress
- but stock-moving truth should still be anchored in Odoo

## Relationship To Channels

Channels remain:

- raw order source
- customer storefront status surface

Cart Titan should not inherit storefront quirks as its own core model.

Examples:

- WooCommerce order numbering should not drive queue ordering
- WooCommerce `completed` should not be treated as true delivery completion

Instead:

- Cart Titan keeps the richer internal lifecycle
- `Ymir Core` maps that back to simplified customer-facing channel statuses

## Recommended Phase 1 Storage Posture

To stay surgical:

- store the minimal durable records needed for operational truth
- keep attachments/proof references lightweight
- keep state + event history together
- avoid over-modeling warehouse station telemetry in the first cut

Phase 1 must fully support:

- actionable queueing
- route classification
- printed slips and manifests
- QC
- handover
- provider assignment
- checkout delivery charge snapshot
- actual delivery cost tracking
- pickup proof
- exception recording

Phase 1 does not need to fully support:

- route optimization
- driver mobile app
- advanced SLA modeling
- complex per-line warehouse telemetry

## Locked Schema Decisions

The current schema review locks these answers:

1. `order_operation` is one fulfillment attempt / work cycle, not one static row for the business order forever
2. `provider_assignment` is immutable append-only history
3. `handover_record` and `fulfillment_proof` stay separate but linked
4. `print_batch` is first-class in Phase 1
5. pickup proof is configurable by route/location, but proof is mandatory
6. `payment_hold` orders remain visible but not actionable

## Open Follow-On Questions

These do not block Phase 1 schema locking, but should be decided during implementation planning:

1. whether QC reasons should stay global or later become route/channel-aware
2. whether same-day delivery needs different handover-proof defaults from standard delivery
3. whether per-line QC discrepancy rows are needed in the first implementation or later
