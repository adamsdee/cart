# Cart Titan Order Operations And Logistics Implementation Plan

Date: 2026-07-12

Related contracts:

- [Cart Titan Operational Model Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Operational_Model_Spec.md)
- [Cart Titan Schema Dictionary](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Schema_Dictionary.md)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md)
- [Cart Titan Dashboard Style Guide](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md)
- [Cart Titan Phase 1 TDD Plan](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Phase1_TDD_Plan.md)
- [Cart Titan Phase 1 Wayfinder](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Phase1_Wayfinder.md)
- [CT-002 Cart Titan Phase 1 Schema And API Foundation](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-002-cart-titan-phase1-schema-and-api-foundation.md)
- [CT-003 Cart Titan Frontend Queue And Detail Foundation](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-003-cart-titan-frontend-queue-and-detail-foundation.md)
- [CT-004 Cart Titan QC Workflow](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-004-cart-titan-qc-workflow.md)
- [CT-005 Cart Titan Provider Assignment And Status Updates](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-005-cart-titan-provider-assignment-and-status-updates.md)

Reference implementation seam to recover:

- [buybetter-fez-admin-tools.php](/Users/kamsi/Downloads/odoo1/buybetter-fez-admin-tools/buybetter-fez-admin-tools.php:1)
- [fez-logistics-ops-playbook.md](/Users/kamsi/Downloads/odoo1/docs/fez-logistics-ops-playbook.md:1)

Important scope lock:

- `Fez` is the first provider seam to recover and prove
- it is not the final or only provider model
- `Cart Titan` must support adding more providers and more internal operator lanes later without redoing the core data model

## Purpose

This file locks the recommended operating model for:

- order processing
- quality control
- logistics dispatch
- provider assignment
- delivery-status tracking
- post-delivery feedback

It answers one core question:

- what should the separate internal operations system be, if `Ymir Core` stays middleware and `Odoo` stays ERP truth?

## Locked Recommendation

Build a separate internal commerce-operations application called **Cart Titan**.

Use it as the operator-facing system for:

- new-order queueing
- route-based filtering
- quality control
- pick / pack readiness
- pickup readiness
- delivery-provider assignment
- post-handover provider follow-up for non-API providers
- actual provider-side delivery cost capture
- dispatch tracking
- provider exception handling
- customer delivery feedback

Keep `Ymir Core` as the platform spine for:

- integrations
- normalization
- orchestration
- eventing
- sync between systems

Keep `Odoo` as the execution and stock truth for:

- `sale.order`
- fulfillment stock reservation / deduction
- outbound delivery records
- inventory movement
- replenishment downstream effects

Keep `WooCommerce` / `Shopify` as:

- source of raw customer orders
- customer-facing storefront status surfaces

This means:

- channels do not remain the internal operations console
- `Odoo` does not become the main daily queue/filter UI for logistics staff
- `Ymir Core` does not get treated as the full business app
- `Cart Titan` becomes the operator-facing app that speaks to `Ymir Core`

## Operator UX And Language Lock

`Cart Titan` is an operator product.
So the UI and copy must optimize for speed, clarity, and low training overhead.

Locked UX rules:

- use plain operational language, not technical/system jargon
- labels should describe the user action or real-world meaning, not backend model names
- status names must be understandable to floor staff, QC, and logistics without translation
- error messages must explain:
  - what happened
  - why it is blocked
  - what the user should do next
- the default queue and page layouts must reflect how teams actually work, not how tables are modeled

Examples of the intended posture:

- prefer `Ready` over internal model language such as `ready_for_handover`
- prefer `Needs Printing` over making users infer work from raw payment-cleared state
- prefer `Proof Missing` over technical validation failure text

## Design And Testing Gate

Design and testing should not be postponed until after the backend is done.

Locked implementation rule:

- every major Cart Titan slice must carry:
  - UX/copy acceptance criteria
  - interaction/flow acceptance criteria
  - test acceptance criteria

Recommended delivery posture:

1. lock schema and workflow contract
2. lock auth/RBAC bootstrap so the real internal roles exist in-system from the start
3. design the queue/page/action surfaces against the real user roles
4. define acceptance scenarios in user language
5. implement slice-by-slice
6. validate with role-based operational test runs

Minimum test layers for Phase 1:

- backend tests for workflow/state rules
- API tests for provider update ingestion and status mapping
- UI tests for queue visibility, action guards, and understandable copy
- role-based scenario tests for:
  - order processor
  - QC operator
  - logistics coordinator
  - logistics tracker
  - logistics lead

Design recommendation:

- yes, we should set this up now
- not full visual polish first
- but enough UX/design definition now so implementation does not drift into technical internal tooling language

## Why This Direction Is Correct

### 1. WooCommerce is already the wrong operator surface

Current pain described by the business:

- order filtering is too slow
- staff print all daily orders, then sort manually
- old order numbers can reactivate later and break the current work queue
- routing by fulfillment type is operationally messy
- the team is already relying on a sheet to run real logistics work

That means the channel storefront is not just imperfect.
It is already being bypassed operationally.

### 1A. The logistics team split should be mirrored, not flattened

BuyBetter already has a real logistics split:

- one internal lane assigns or hands the order to the provider / pickup flow
- another internal lane follows up afterward and records provider-side status updates where no API exists
- a logistics lead oversees and resolves exceptions

Separately, providers themselves should also have a lightweight way to submit:

- delivery outcome updates
- delivery issues
- final actual delivery cost

`Cart Titan` should mirror that model.

It should not flatten all of that into one generic dispatch user, because that would lose:

- accountability
- auditable handover trail
- auditable post-handover follow-up trail
- clear ownership of cost/status entry
- clear distinction between provider-originated updates and internal updates

### 1B. Recover the Fez / safe-locker pattern, but generalize it

The old Fez locker seam already showed the right backbone:

- internal submission into the provider flow
- provider reference captured back into the order
- provider-side status tracked separately from commercial order status
- explicit status-source distinction:
  - system
  - webhook
  - manual override
- manual fallback when webhook sync failed

That is the correct reference seam.

`Cart Titan` should reuse that pattern, but improve it by:

- storing append-only provider status history instead of one latest field
- supporting provider-linked/manual submissions alongside webhook/API updates
- staying provider-agnostic instead of Fez-specific

So the implementation posture is:

- prove the first live provider seam with `Fez`
- keep provider runtime isolated behind `provider_code` + adapter/mapping seams
- do not bake `Fez`-only assumptions into the schema, workflow engine, or operator roles

### 2. Odoo should stay truth, not become the full logistics workstation

`Odoo` is still the right place for:

- stock truth
- order objects
- delivery operations
- reservation / deduction
- procurement consequences

But making logistics teams live full-time inside `Odoo` would likely require too much UI customization and role hardening for workflows that are:

- highly operational
- queue-heavy
- filter-heavy
- exception-heavy
- provider-heavy

That is the wrong place to spend custom-code budget.

### 3. Ymir Core should stay the spine, not become the app

`Ymir Core` already sits between channels and `Odoo`.
It is already the right place for:

- normalization
- orchestration
- provider-aware logic
- queues
- retries
- auditability

But that does **not** mean the operator-facing business product should be called or treated as `Ymir`.

So the missing piece is:

- a separate internal application
- with its own frontend and backend codebases
- using `Ymir Core` APIs, events, and orchestration without sharing application packages

That separate application is `Cart Titan`.

## Code Boundary Lock

`Cart Titan` and `Ymir` may share infrastructure.
They must not share application code in Phase 1.

Locked rules:

- no shared-auth package
- no shared-ui package
- no shared-types package
- no shared-runtime package
- no shared business-logic package

`Cart Titan` should own its own:

- `cart-titan-api`
- `cart-titan-web`
- auth wiring
- DTOs and types
- runtime/config handling
- UI components
- tests
- business logic

What may still be shared temporarily:

- same `Hetzner` host
- same `Docker` host
- same `PostgreSQL` server
- same deployment platform
- same CI platform

## Canonical System Boundary

### Channels

Channels own:

- customer storefront
- order placement
- customer payment state coming from the storefront
- final customer-visible order status sync back out

Channels do **not** own:

- internal picking queue
- quality control workflow
- dispatch assignment logic
- courier exception management

### Cart Titan

`Cart Titan` owns the internal operator-facing workflow:

- order intake queue
- route classification
- work assignment
- quality control
- operational status changes
- provider assignment
- post-handover provider tracking
- provider result reconciliation
- delivery issue tracking
- delivery feedback analytics

### Ymir Core

`Ymir Core` owns:

- ingest from channels and providers
- normalized operational events
- orchestration
- inter-system sync
- command routing to `Odoo`, channels, and providers
- platform-level audit trail and retries

### Odoo

`Odoo` should remain the inventory and outbound execution truth:

- channel-specific `sale.order`
- stock source routing
- outbound operation type
- picking / delivery record
- deduction from the correct serving location
- replenishment downstream

### Shared Sheet / Non-Integrated Providers

The shared sheet should stop being internal truth.

It may remain a courier communication seam for providers that do not have APIs, but:

- the internal authoritative record should be `Cart Titan`
- the sheet should become an export / sync target, not the operational source of truth

## The Core Operational Problem We Are Solving

The business does not just need an order list.
It needs a dispatch control system that can answer:

- which orders are new and actionable now?
- which orders are pickup vs delivery?
- which orders are waiting for payment clearance?
- which orders passed quality control?
- which orders are ready to pick?
- which orders are packed?
- which orders are assigned to which provider?
- who internally assigned them?
- who internally last updated the provider-side status?
- what did the customer pay for delivery?
- what did the provider actually cost us?
- which ones are delayed, failed, or returned?
- which providers are underperforming?

## Additional Phase 1 Structural Locks

Before ticket breakdown, these should be treated as locked:

1. Provider config is first-class

- add explicit provider config records
- provider assignment must select from configured providers
- provider-to-route eligibility must be config-backed, not hardcoded

2. Route proof policy is first-class

- proof rules must be configurable by route
- pickup, locker, and delivery should not be forced into one global proof shape

3. `delivered` is not the same as `completed`

- final fulfillment outcomes such as `delivered` and `pickup_completed` are operational truth
- `completed` is only a derived business-close state after a real final outcome exists
- storefront statuses like WooCommerce `completed` must not be treated as delivery truth automatically

That is not a storefront problem.
That is not primarily an ERP-screen problem.
That is an internal operations-console problem.

## Canonical Route Types

These should be first-class route types in `Cart Titan`:

- `pickup_lekki`
- `pickup_surulere`
- `safe_locker`
- `same_day_delivery`
- `standard_delivery`

Later, if needed:

- `wholesale_dispatch`
- `partnership_dispatch`

These route types should be attached to the normalized order in `Ymir Core`, regardless of whether the raw source was `WooCommerce`, `Shopify`, or another channel later.

## Recommended Fulfillment State Model

Keep the state model operational, not storefront-shaped.

Recommended **required operational states**:

1. `new`
2. `payment_hold`
3. `ready_to_pack`
4. `picked`
5. `ready`
6. `assigned_to_provider`
7. `dispatched`
8. `delivered`
9. `delivery_exception`
10. `returned`
11. `cancelled`

Important distinction:

- channels may still show simpler statuses like `processing`, `completed`, `cancelled`
- `Cart Titan` should keep the richer internal operational states

### Optional telemetry milestones

These may be captured when operationally useful, but should not be mandatory state transitions in Phase 1:

- `packing_started_at`
- `packed_at`
- `qc_checked_at`
- `sealed_at`

Recommended rule:

- `picked` is a required workflow state in Phase 1 because the floor now explicitly marks completion of pick/pack before QC
- finer telemetry such as scan events and packing timestamps can still remain additive

This keeps the system aligned with the locked runtime flow instead of keeping the retired QC queue language.

## Quality Control Recommendation

Quality control should live in `Cart Titan`, not in the storefront backend.

Important correction:

- QC is not an early pre-pick gate
- QC happens after pick and pack, before sealing and handover

QC should be able to record:

- pass / fail
- failed reason
- product mismatch
- quantity issue
- packaging issue
- damaged item
- missing item
- hold for supervisor

Operational rule:

- order should not progress from `picked` into handover or dispatch until QC has passed

Operational floor sequence:

1. order is routed
2. order is batch-printed and moved into `ready_to_pack`
3. order is picked and packed on the floor
4. once packing is effectively complete, it enters `picked`
5. QC checks packed contents against the invoice / order lines
6. if QC passes, the order is sealed
7. then it becomes `ready`
8. then it moves to pickup handover or provider dispatch

### Why `picked` should not be mandatory now

If the pickers do not currently stop and mark orders as separately picked, forcing that update creates a new operational bottleneck.

So the Phase 1 rule should be:

- enforce the statuses the team truly uses
- keep finer-grained station events optional until the floor is ready for them

## Odoo Synchronization Recommendation

### What should happen immediately

When a payment-cleared or otherwise operationally valid order lands from a channel:

- `Ymir Core` should normalize the order
- `Ymir Core` should create the correct `Odoo sale.order`
- the order should map to the correct channel-serving stock bucket and outbound operation

Examples:

- `WooCommerce Ecommerce`
  - source bucket = `WH/Ecommerce`
  - outbound operation = `OUT: Ecommerce`

- `Shopify Wholesale`
  - source bucket = `WH/Wholesale`
  - outbound operation = `OUT: Wholesale`

### What should not require heavy Odoo UI dependence

Operators should not need to run their day by living in `Odoo` filters and list views.

### Payment-cleared gating rule

Not every raw storefront order should immediately become actionable stock work.

Recommended rule:

- unpaid / unresolved orders may appear in `Cart Titan` as `payment_hold`
- they remain visible for awareness
- they do not enter the default actionable queue
- they do not reserve or deduct stock in `Odoo`
- only payment-cleared or otherwise operationally approved orders should create the effective fulfillment workload

### Recommended milestone sync rule

Phase 1:

- create the `Odoo` order early
- use `Cart Titan` as the operational queue
- keep `Odoo` as the stock / delivery record
- sync final meaningful fulfillment milestones into `Odoo`

Meaning:

- `Cart Titan` is where the team works
- `Odoo` is where the stock truth and formal outbound record live

This avoids trying to rebuild every small operator interaction inside `Odoo` first.

## Generic Fulfillment Modeling Recommendation

The Phase 1 workflow should be operator-friendly, but the data model underneath should stay fulfillment-method-agnostic.

Recommended direction:

- do not design the core model as if every order is only a courier delivery
- keep pickup, locker collection, and delivery under one fulfillment framework
- store operational truth through generic objects and events, then derive route-specific behavior from type and proof

Recommended core concepts:

- `order_operation`
- `fulfillment_route`
- `fulfillment_event`
- `fulfillment_proof`
- `handover_party`

This means:

- route-specific workflows stay configurable
- new fulfillment methods do not require redesigning the entire schema
- dashboards can compare fulfillment patterns without hardcoding everything around delivery only

## Delivery Provider Model

Providers should be modeled by capability, not assumed to all behave the same way.

Each provider should have a fulfillment mode:

- `api_integrated`
- `portal_manual`
- `sheet_update`
- `in_house`

This allows one internal workflow while supporting mixed provider maturity.

It should also support one internal delivery-cost model while provider maturity differs:

- customer-facing checkout delivery charge can arrive with the order immediately
- estimated provider cost may be known at assignment time
- actual provider cost may arrive later from integration or manual ops confirmation

### For integrated providers

`Ymir Core` should support:

- create dispatch
- receive provider status
- receive actual provider delivery cost when the provider exposes it
- map provider status into internal status
- push relevant customer-facing updates outward

### For non-integrated providers

`Cart Titan` should still support:

- provider assignment
- dispatch manifest creation
- manual status update
- manual actual-delivery-cost entry
- optional sheet export/import seam

This means non-integrated providers are not an excuse to keep the whole business on a shared sheet.

## Delivery Charge vs Actual Delivery Cost

These are separate facts and should stay separate.

- `Checkout Delivery Charge`
  - what the customer was charged at checkout
  - enters the system early with the order
  - may still be configured in the storefront in Phase 1

- `Actual Delivery Cost`
  - what BuyBetter actually pays or expects to pay the provider
  - may arrive later from integration such as Fez or from manual ops confirmation
  - belongs to the operational fulfillment layer

Recommended rule:

- Cart Titan stores and shows both
- Ymir sends the customer-facing charge into Odoo with early order creation
- Ymir sends the actual provider cost into Odoo later as a separate update
- do not overwrite one with the other

## Shared Sheet Recommendation

Do not kill the sheet on day one if the team still depends on it.

Instead:

- demote it from internal truth to communication helper
- let `Cart Titan` generate the provider-facing export where needed
- let updates from the sheet be imported or manually mirrored into `Cart Titan`

That keeps the transition realistic without preserving the wrong ownership model.

## Customer Delivery Feedback Recommendation

This should be part of the same control-tower model.

After delivery:

- send the customer a delivery-rating request
- attach feedback to:
  - order
  - provider
  - route type
  - dispatch date
  - delivery completion date

Recommended starter metrics:

- delivery rating
- on-time delivery yes / no
- rider professionalism
- order condition on arrival
- wrong / missing / damaged complaint

This allows the business to answer:

- which provider is late most often?
- which route type fails most?
- which store-pickup flow performs best?

## What Odoo Should Still Do

The internal console should not replace ERP truth.

`Odoo` should still remain the source of truth for:

- stock deduction
- source location for outbound sale
- delivery order record
- replenishment reaction
- procurement downstream consequences

If `WH/Ecommerce` runs low:

- reorder / reallocation logic still ultimately depends on `Odoo`
- not on a separate logistics spreadsheet

## What The New System Must Fix Immediately

Phase 1 should solve these exact operational failures:

1. No more “print the whole day and manually sort it.”
2. No more dependence on raw storefront order numbering as the work queue.
3. No more relying on a shared sheet as the internal operational truth.
4. No more mixing pickup, locker, same-day, and standard delivery in one unmanaged queue.
5. No more hiding provider performance inside scattered manual updates.

## Current Floor Workflow We Are Replacing

Current live workflow described by the business:

1. all daily orders are printed
2. order records / QR references are scanned into a sheet
3. team manually separates:
   - Lekki pickup
   - Surulere pickup
   - safe locker
   - same-day delivery
   - normal delivery
4. orders are picked and packed
5. QC checks invoice vs the actual packed items
6. after QC, the order is sealed
7. dispatch team hands orders to providers and notes which provider got which order
8. provider and delivery status updates are managed operationally through the sheet/process
9. channel backend is updated afterward

Cart Titan should replace the internal truth and queueing parts of this flow without pretending the floor no longer needs print artifacts.

## Target Phase 1 Daily Flow

1. payment-cleared or operationally valid orders enter `Cart Titan` from `Ymir Core`
2. operators open the correct work queue, not the raw storefront backlog
3. `Needs Printing` is the default print-preparation queue for actionable orders without an approved slip yet
4. operators batch-select the right rows and print slips/manifests
5. printed orders move into `Ready to Pack`
6. floor team picks and packs the order
7. order moves into `Waiting for QC`
8. QC checks invoice / order lines against packed contents
9. QC either returns the order for rework or marks it `Ready`
10. `Ready` orders wait for pickup handover or provider assignment
11. handover / dispatch is recorded
12. provider-side follow-up is updated either by:
   - the logistics tracking lane, or
   - provider-originated form/API submission
13. delivery or pickup outcome is updated
14. unresolved cancellations, refunds, exchanges, returns, and delivery problems live in `Needs Resolution`
15. completed outcomes move into `Closed`
16. exceptions, proof, and customer-facing status sync are managed through the same lifecycle

## Printing Recommendation

The business still needs printable artifacts.

So Cart Titan should support:

- daily print batch for `Needs Printing`
- route-specific print packets
- one printable invoice / pick packet per order
- one provider handover manifest per provider batch
- checkbox-based multi-select and `Print Selected`
- explicit reprint support when slips are damaged or lost

This means the system should not assume that digitizing the queue removes printing.

## Queue Recommendation

The main working workspace should not show every raw order equally.

Recommended `Orders` queue rail:

- `Needs Printing`
- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `Needs Resolution`
- `Closed`
- privileged `Finance Review`

Queue mapping rule:

- queue buckets are saved work views, not one-to-one raw status labels
- multiple internal states may map into one queue
- filters refine the active queue; they do not replace the queue model
- terminal outcomes must leave the live work queues

Route and date filters still matter, but they sit inside the active queue instead of replacing it.

This directly replaces the current “print everything, then sort manually” pattern.

## Channel Status Semantics Recommendation

Current live floor meaning suggests that `WooCommerce completed` is being used more like:

- packed
- QC checked
- sealed

That is not the same thing as `delivered`.

So Cart Titan should separate:

- internal fulfillment completion
- actual delivery completion

Recommended rule:

- Cart Titan keeps the real internal lifecycle
- outward channel statuses are mapped deliberately
- do not assume `completed` means customer-delivered

## Pickup Proof Recommendation

Pickup proof should be first-class from the beginning, not left as a paper-only side process.

Recommended pickup proof fields:

- collector name
- staff confirmer
- timestamp
- optional signature / OTP / QR / photo proof
- fulfillment location

Why this matters:

- current paper signatures create an audit gap
- pickup is not a smaller version of delivery; it is its own fulfillment completion path
- operations, customer support, and dispute handling need durable proof

## Recommended Phase 1 Scope

Build the first slice narrowly.

Phase 1 should include:

- order intake from current live channels
- route classification
- queue-rail `Orders` workspace
- `Needs Printing` batch-print lane
- print packet / manifest support
- QC ready / return-for-rework after pick-pack
- `Ready to Pack` / `Waiting for QC` / `Ready` queue progression
- provider assignment
- manual provider status updates
- push final customer-facing status outward
- Odoo order + stock-routing linkage already preserved

Phase 1 should not yet try to solve:

- full driver mobile app
- courier-side external portal
- route optimization engine
- advanced SLA prediction
- auto-refund logic
- full returns platform

## Recommended Architecture

### Cart Titan backend/app

Build `Cart Titan` as a separate application on top of `Ymir Core`.

It should consume:

- `Ymir Core` APIs
- normalized order events
- fulfillment/provider events
- internal action endpoints

### Ymir Core

Keep `Ymir Core` responsible for:

- normalized event ingest
- job queue
- provider registry
- orchestration
- channel / ERP sync

### Odoo

Keep `Odoo` integration lean:

- create / maintain `sale.order`
- create / maintain outbound records
- preserve stock truth
- preserve replenishment implications

## Canonical First-Slice Flow

Example: WooCommerce ecommerce order

1. Customer places order on `WooCommerce`.
2. `Ymir Core` ingests the order.
3. `Ymir Core` classifies route:
   - `pickup_lekki`
   - `pickup_surulere`
   - `safe_locker`
   - `same_day_delivery`
   - `standard_delivery`
4. `Ymir Core` creates the correct `Odoo sale.order`.
5. `Cart Titan` shows the order in `Needs Printing` if it is actionable and unprinted.
6. Team batch-selects the right rows and prints the work slips.
7. Printed orders move into `Ready to Pack`.
8. Floor team picks and packs the order.
9. Order enters `Waiting for QC`.
10. QC verifies the packed order against the invoice / order lines.
11. If QC passes, the order is sealed and moves to `Ready`.
12. If delivery is needed, ops assigns a provider.
13. Provider status updates land back in `Ymir Core`.
14. `Cart Titan` reflects the live internal state.
15. `Ymir Core` syncs customer-visible status outward.
16. `Odoo` remains the formal stock / outbound truth.
17. After delivery, customer feedback is linked back to provider performance.

## Recommended Rule For Pick / Pack / Dispatch Recording

Do not try to rebuild every warehouse movement detail in the storefronts.

Do not push operators back into raw `WooCommerce` / `Shopify` admin for internal work.

Recommended rule:

- detailed internal operator workflow lives in `Cart Titan`
- stock-moving truth still lands in `Odoo`
- customer-facing final status still lands in the channels

That is the clean split.

## Key Edge Cases This Must Cover

### 1. Old order reactivates later

Example:

- order `#5` was pending payment
- order `#6` and `#7` already moved on
- payment clears later for `#5`

Required behavior:

- `Cart Titan` should sort by actionable status / latest operational event
- not by static storefront order number position

### 2. Provider has no integration

Required behavior:

- assign provider anyway
- track assignment internally
- update provider via manual workflow or sheet seam
- keep `Cart Titan` as source of truth

### 3. QC fails

Required behavior:

- block progression from `picked` into handover / dispatch
- store failure reason
- return the order to rework without polluting the main workspace with a giant permanent failure queue

### 4. Customer pickup

Required behavior:

- pickup routes should still progress through readiness and handover states
- they should not be forced through delivery-provider logic

## Implementation Slices

### Slice 0. Lock the domain and state machine

- route types
- operational states
- provider capability model
- QC result model
- customer feedback model

### Slice 1. Finish the Odoo outbound routing foundation

Before `Cart Titan` is relied on operationally:

- finish `OUT: Ecommerce`
- finish `OUT: Wholesale`
- finish `OUT: Partnerships`
- finish channel-to-outbound-operation mapping
- prove stock deducts from the correct serving location

This is the stock-truth prerequisite.

### Slice 2. Build the Ymir Core order-ops APIs

- create internal order-ops records from normalized orders
- classify route
- expose queue filters by route and state
- sort by actionable recency, not storefront numbering

### Slice 3. Build the Cart Titan operator UI

- new order queue
- route queue
- basic order detail
- deep links into `Odoo` and channel references where needed

### Slice 4. Add QC workflow

- QC pass / fail
- reason capture
- block progression when failed

### Slice 5. Add provider assignment and manual dispatch tracking

- assign provider
- integrated vs manual vs sheet-backed provider mode
- status timeline

### Slice 6. Add customer-facing status sync

- push the right simplified status outward to the channel
- keep internal richer status inside `Cart Titan`

### Slice 7. Add delivery feedback and provider scorecards

- post-delivery feedback capture
- provider performance reporting

## What Already Exists That We Can Reuse

Already present in the current architecture:

- normalized event ingest
- `ORDER_IMPORT` seam
- `Odoo` order creation seam
- provider-aware processing runtime
- middleware admin / monitoring UI concept
- channel routing and fulfillment-location foundations

So this is not a greenfield platform.
It is a controlled extension of the current platform spine.

## Final Locked Rule

BuyBetter should not keep using `WooCommerce` or `Shopify` as the real internal logistics workstation, and it should not try to solve the entire problem by heavily expanding operator-facing `Odoo` customizations.

The right model is:

- channels = order source and customer-facing destination
- `Cart Titan` = internal order operations, QC, logistics, and provider control tower
- `Ymir Core` = integration and orchestration spine
- `Odoo` = inventory, outbound execution, deduction, and replenishment truth

That gives the business one internal operational brain without turning the middleware into the full app or losing the ERP and stock discipline already being built in `Odoo`.
