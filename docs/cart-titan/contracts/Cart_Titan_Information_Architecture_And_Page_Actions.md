# Cart Titan Information Architecture And Page Actions

Date: `2026-07-12`

## Purpose

This document locks the Phase 1 information architecture for `Cart Titan`.

It answers:

- what the left sidebar should contain
- which pages exist in Phase 1
- what each page should show
- how that information should be displayed
- what actions should exist on each page

This is a product/UI contract, not a final visual spec.

Related documents:

- [Cart Titan Dashboard Style Guide](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md:1)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)
- [Cart Titan Operational Model Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Operational_Model_Spec.md:1)
- [Cart Titan Page Copy And UX Language Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Page_Copy_And_UX_Language_Contract.md:1)

## IA Correction

The first draft of the sidebar was too state-led:

- `QC`
- `Handover`
- `In Flight`
- `Exceptions`

Those are real workflow states, but they should not each feel like separate mini-products.

Phase 1 should optimize for how people work:

- process and prepare orders
- check and release them
- track them after handover
- print and manage operational artifacts

So the navigation should be:

- task-oriented
- simple
- role-aware
- shallow

The state splits should live mostly inside queue rails, filters, and detail panels.

## Locked Phase 1 Sidebar

Locked Phase 1 sidebar entries:

- `Overview`
- `Orders`
- `Logistics`
- `Finance Review`
- `Exports`
- `Settings`

Important rules:

- not every role sees every sidebar item
- `Orders` is the main pre-handover work surface
- `Logistics` is the main post-`Ready` / post-handover work surface
- `QC`, `Handover`, `In Flight`, and most `Exceptions` handling move inside those pages as queue buckets and filtered views
- provider configuration should not get its own top-level sidebar item in Phase 1
- provider setup belongs under `Settings`, but it should still use a paginated table plus right-side drawer pattern
- `Finance Review` may remain a restricted sidebar page for finance-sensitive work
- `Exports` may remain a sidebar page even if it begins as a lighter first slice

## Why This Is Better

This shape is cleaner because:

- operators do not have to decide which workflow-state page to open first
- one order can move across states without feeling like it leaves one app and enters another
- the sidebar stays short enough to learn quickly
- the UI can still expose all the operational complexity through queue rails, filters, drawers, and timelines

Operational simplification:

- `Orders` = everything up to release/handover readiness
- `Logistics` = everything from assignment/handover through provider follow-up and completion

## Common Shell

All major pages should share:

- left sidebar navigation
- top bar
- primary content area
- detail drawer or split detail panel where relevant

Recommended top-bar controls:

- global search:
  - order ref
  - customer
  - provider ref
- date filter
- route filter
- status filter
- role-aware quick actions

## Common Display Patterns

Preferred display patterns across the product:

- KPI cards
- dense operational tables
- queue rails for working-queue splits
- side drawers for row detail
- vertical timeline lists
- proof blocks
- exception callouts
- lightweight confirm modals only where needed

Operational rule:

- tables are the default working surface
- cards are for summary
- drawers/panels are for detail and actions

## Page Map

### 1. Overview

**Purpose**

Top-level operational summary for the day or selected time window.

**What it shows**

- ready-to-pack count
- waiting-for-QC count
- ready count
- in-progress count
- exception count
- route summaries
- provider summaries
- overdue orders
- recent operational activity

**How it is displayed**

- top KPI card row
- summary tables or compact lists below
- recent activity shown as a timeline list

**Actions**

- open ready-to-pack queue
- open waiting-for-QC queue
- open ready queue
- open delivery follow-up queue
- open orders needing attention

### 2. Orders

**Purpose**

Main operational page for everything up to release/handover readiness.

This is the primary page for:

- order processing
- packing
- QC
- pre-handover exception handling

**What it shows**

- order ref
- customer name
- route
- payment state
- current operational status
- item count
- order total
- checkout delivery charge
- age / time in queue
- assigned provider if any
- proof status where relevant
- latest event time

**How it is displayed**

- two-column workspace:
  - slim left queue rail
  - primary right table/content area
- large sticky-header table
- top utility/filter bar above the table
- bulk action bar appears only when one or more rows are selected

Locked Phase 1 queue rail:

- `Needs Printing`
- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `Needs Resolution`
- `Closed`

Privileged-only queue:

- `Finance Review`

Important queue rule:

- these are work queues, not raw statuses
- multiple internal statuses may map into one queue
- terminal outcomes must not keep cluttering active work queues

The row click opens order detail in:

- a right-side detail drawer first, or
- a split detail layout when the page is widened

**Actions**

- print slip
- send to QC
- mark ready
- open order detail
- add internal note
- bulk print selected rows
- select all visible rows
- select all matching rows in the current queue when supported
- add QC note
- open cancellation case
- open exchange / replacement case
- send to finance review when allowed

Important rule:

- `Orders` should behave like an inbox of work, not one giant status table
- QC is not a separate top-level workspace in Phase 1
- it is a queue inside `Orders`
- `Mark as Packed` should not be a prominent standalone Phase 1 action
- packing completion is operationally implied by the `Mark Picked` action
- a QC failure should route the order back into rework with notes, not live forever as a primary permanent queue
- cancelled, refunded, returned, and otherwise terminal orders should leave the live operational queues
- unresolved cancellations, refunds, exchanges, and returns belong in `Needs Resolution`
- completed outcomes belong in terminal audit views, not the default work queue
- cancelled, returned, refunded, completed, and administratively closed outcomes should stay distinguishable in detail, filters, and audit reporting

**Queue rail behavior**

- queue names should stay visible on desktop
- each queue should show a count badge
- the active queue controls the table contents by default
- users should not need to build filters just to find their next work
- filters refine the queue; they do not replace the queue model

**Queue mapping**

- `Needs Printing`
  - actionable orders with no approved printed slip yet
- `Ready to Pack`
  - printed or print-cleared orders awaiting packing completion
- `Waiting for QC`
  - orders sent to QC and awaiting release
- `Ready`
  - QC-approved orders awaiting pickup handover or provider assignment
- `Needs Resolution`
  - cancellation, refund, exchange, return, or delivery-problem cases where work is still open
- `Closed`
  - non-actionable history and administrative closures
  - should be filterable by terminal outcome: completed, cancelled, returned, refunded, closed

**Placement rule**

- the queue rail should feel like a calm Dub-style mailbox rail, not a crowded pill strip
- on desktop, the rail sits inside the `Orders` workspace on the left
- on smaller screens, it may collapse into a compact selector or drawer

### 3. Logistics

**Purpose**

Main operational page for everything from assignment/handover through provider follow-up and final delivery outcome.

This is the primary page for:

- provider assignment
- pickup release
- dispatch handover
- post-handover tracking
- provider follow-up
- delivery exceptions
- returns after dispatch
- actual delivery cost capture

**What it shows**

- order ref
- route
- handover mode:
  - pickup
  - locker
  - provider dispatch
- assigned provider
- provider reference
- latest provider status
- status update source:
  - internal manual
  - provider-linked update
  - provider API/webhook
- actual delivery cost
- last update time
- issue notes
- proof status

**How it is displayed**

- operational follow-up table
- top filter bar
- tabs that group the delivery job

Locked Phase 1 tabs:

- `Ready`
- `In Progress`
- `Exceptions`
- `Completed`
- `Cancelled`
- `Returned`
- `Closed`

Tab mapping:

- `Ready`
  - orders ready for pickup release, locker handoff, or provider assignment
- `In Progress`
  - handed-over deliveries or pickup/locker work still awaiting final outcome
- `Exceptions`
  - delivery, pickup, return, or handover problems that still need action
- `Completed`
  - `delivered` and `pickup_completed`
- `Cancelled`
  - `cancelled_complete`; visible for source reason, no-handover proof, and CS/Finance audit
- `Returned`
  - `returned_complete`; visible for return, refund, exchange, and provider accountability review
- `Closed`
  - administrative closures that are no longer actionable and do not cleanly belong to completed, cancelled, or returned

The row click opens:

- provider assignment block
- handover block
- proof block
- provider update timeline
- cost block

Provider-directory rule:

- the provider table stays the primary surface
- clicking a provider row opens a right-side drawer
- existing providers open in read-only detail mode first
- `Edit` is visible only for `Draft` providers
- `New Draft` opens an empty editable drawer
- `Provider code` is generated on first save and is not casually editable afterward
- `Provider mode`, `Default cost policy`, `Pickup integration mode`, and `Delivery integration mode` use controlled dropdowns
- `Services`, `Coverage zones`, and `Fulfillment methods` use explicit multi-select controls instead of raw text entry
- system readiness flags stay visible as status, but they are not part of the normal draft-edit form
- contract metadata entry should begin from a file selector surface rather than raw storage-key editing

**Actions**

- assign provider
- reassign provider if allowed
- record pickup handover
- record provider handover
- capture handover proof
- record provider status update
- mark delivered
- mark delivery exception
- mark returned
- enter final actual delivery cost
- add follow-up note

Important rule:

- `Handover`, `In Flight`, and delivery-side `Exceptions` do not become separate sidebar items
- they live inside `Logistics`
- logistics does not choose whether the order is pickup or delivery
- the customer / channel choice defines that upstream
- logistics begins acting once the order is already `Ready`
- terminal tabs are audit/reporting tabs; they should not show primary action buttons unless a privileged role is explicitly reopening or resolving an exception

### 4. Order Detail

**Purpose**

Primary detail surface for a single operational order.

This is not a standalone sidebar entry.
It opens from queue rows.

**What it shows**

- summary facts:
  - order ref
  - customer
  - route
  - operational status
  - payment state
  - channel/storefront
- item list
- QC block
- provider assignment block
- handover block
- proof block
- delivery cost block
- exception/note block
- operational timeline

**How it is displayed**

- right-side drawer or split layout
- summary block first
- each major concern in its own readable section:
  - items
  - QC
  - assignment
  - handover
  - proof
  - costs
  - timeline

**Actions**

Role-specific actions only:

- print slip
- send to QC
- mark ready
- send back for rework
- assign provider
- record handover
- add provider update
- capture proof
- record actual delivery cost
- reopen or escalate exception for privileged roles

### 5. Print Batches

**Purpose**

Traceable record of printed slips and manifests.

**What it shows**

- print batch id
- batch type:
  - daily slip run
  - route slip run
  - provider manifest
  - single order slip
- route
- provider
- printed by
- printed at
- document count

**How it is displayed**

- table or compact card list
- detail panel with included orders

**Actions**

- create print batch
- reprint batch
- open included orders
- add print note

Important rule:

- Phase 1 printing is explicit user-triggered printing
- silent auto-printing is not the default contract
- if later needed, a local print agent may consume approved print jobs for one dedicated packing station

### 6. Finance Review

**Purpose**

Restricted workspace for payment verification, settlement review, refunds, and other finance-sensitive order checks.

**What it shows**

- finance-review queue rows
- payment status
- settlement status
- payment reference
- refund state
- review notes

**How it is displayed**

- restricted operational table
- search and filters at the top
- row click opens detail drawer

**Actions**

- review payment issue
- confirm payment state
- move into refund handling where allowed
- add finance note

### 7. Exports

**Purpose**

Reserved workspace for snapshots, operational exports, and downstream packet outputs.

**What it shows**

- export runs
- export type
- created by
- created at
- file status

**How it is displayed**

- export history table
- row click opens detail drawer

**Actions**

- create export
- download export
- open export detail

### 8. Settings

**Purpose**

Privileged configuration page for workflow and policy controls.

This page also holds provider configuration in Phase 1, but the interaction shape should mirror the provider table + drawer flow rather than an always-open editable form.

**What it shows**

- settings rail:
  - `Delivery partners`
  - `Fulfillment logic`
  - `Delivery pricing`
  - `Integrations`
- one active settings section at a time
- the active section's directory/list
- row-level detail in a right-side drawer

**How it is displayed**

- left app sidebar remains unchanged
- inside `Settings`, a second smaller rail selects the active settings section
- the active section shows one large directory card
- search sits at the top of the section
- pagination sits at the bottom-right of the card
- clicking an existing row opens a right-side drawer
- clicking `New` opens the same drawer in empty state

**Actions**

- open existing record
- create new record
- save draft
- submit for approval
- approve
- reject
- close drawer

**Important rules**

- settings work should not happen in a permanently visible inline form
- the drawer is the standard interaction model for both existing rows and new entries
- non-technical stakeholder language should be used throughout

Suggested internal sections:

- `Routes`
- `Proof Policies`
- `Providers`
- `Submission Rules`

**Actions**

- edit route rules
- edit proof policy
- open provider drawer
- create provider draft
- edit provider only when the record is still `Draft`
- activate/deactivate provider
- assign allowed routes
- edit privileged operational settings

## Role-Aware Page Visibility

### `order_processor`

Should see:

- `Overview`
- `Orders`
- `Print Batches`

Should not default into:

- `Reports`
- `Settings`

### `qc_operator`

Should see:

- `Overview`
- `Orders`

Expected working emphasis:

- `Orders` -> `Needs Printing`
- `Orders` -> `Ready to Pack`
- `Orders` -> `Waiting for QC`
- rework orders should return to the normal processing lane with clear notes, not a giant separate page

### `logistics_coordinator`

Should see:

- `Overview`
- `Orders`
- `Logistics`
- `Print Batches`

Expected working emphasis:

- `Orders` -> `Waiting for QC`
- `Orders` -> `Ready`
- `Logistics` -> `Ready`

### `logistics_tracker`

Should see:

- `Overview`
- `Logistics`
- `Orders` for detail lookup only

Expected working emphasis:

- `Logistics` -> `In Progress`
- `Logistics` -> `Exceptions`
- `Logistics` -> terminal tabs for audit only

### `logistics_lead`

Should see:

- all operational pages
- `Reports`

### `finance_officer` and `finance_lead`

Should see:

- `Overview`
- `Orders`
- privileged `Finance Review` surfaces inside `Orders`
- `Reports` where money-sensitive operational summaries are needed

Expected working emphasis:

- `Orders` -> `Finance Review`
- `Orders` -> `Needs Resolution`

### `head_ops`

Should see:

- all pages
- including `Settings`

## Page Actions By Workflow Area

### Pre-pack and packing work

Main page:

- `Orders`

Actions:

- print slip
- add note
- send to QC
- batch print selected rows

### QC work

Main page:

- `Orders`

Primary queue:

- `Waiting for QC`

Actions:

- mark ready
- send back for rework

### Handover preparation

Main pages:

- `Orders`
- `Logistics`

Primary queues:

- `Orders` -> `Ready`
- `Logistics` -> `Ready`

Actions:

- assign provider
- record pickup handover
- record provider handover
- capture proof

### After handover / provider follow-up

Main page:

- `Logistics`

Primary tab:

- `In Progress`

Actions:

- record status update
- record final delivery cost
- mark delivered
- mark exception
- mark returned

### Problem resolution

Main pages:

- `Orders`
- `Logistics`

Primary queues:

- `Orders` -> `Finance Review`
- `Logistics` -> `Exceptions`

Actions:

- reopen
- resolve
- escalate
- reassign provider

## Localhost Review Sequence

Before any live integration, the expected first visible pages should be:

1. app shell
2. `Orders`
3. `Order Detail`
4. `Logistics`
5. `Print Batches`
6. `Reports`
7. `Settings`

Important note:

- there is no need to ship `QC`, `Handover`, or `In Flight` as separate first-class pages before localhost review
- the important thing is that their queue states exist correctly inside `Orders` and `Logistics`
- `Orders` should prove the queue-rail model early so the page never becomes a dumping-ground table

Related implementation tickets:

- [CT-003.1 Cart Titan web app shell and local run path](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-003.1-cart-titan-web-app-shell.md:1)
- [CT-003.2 Cart Titan queue page scaffold](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-003.2-cart-titan-queue-page-scaffold.md:1)
- [CT-003.3 Cart Titan order detail page scaffold](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-003.3-cart-titan-order-detail-scaffold.md:1)
- [CT-003.4 Cart Titan real API wiring](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-003.4-cart-titan-real-api-wiring.md:1)

## Locked UX Rules For These Pages

- plain operational language only
- table-first where users work through queues
- cards only for summary
- details must surface the most important facts first
- timeline/history must be easy to scan
- blocked actions must explain:
  - what is blocked
  - why it is blocked
  - what the user should do next

Specific readability rule:

- the sidebar should feel like a short map of the job, not a list of internal state machines
