# Cart Titan Page Copy And UX Language Contract

Date: `2026-07-12`

## Purpose

This document locks the Phase 1 user-facing language for `Cart Titan`.

It answers:

- what each page should be called
- what text should appear at the top of each page
- what queues, buttons, and labels should say
- what wording should stay hidden from users

This is an operational UX contract, not marketing copy.

Related documents:

- [Cart Titan Information Architecture And Page Actions](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Information_Architecture_And_Page_Actions.md:1)
- [Cart Titan Dashboard Style Guide](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md:1)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)

## Visual Language Lock

The base UI stays `Dub`-led:

- light
- border-first
- calm
- neutral

Operational accents may be used for routes and priority, but the interface should not become loud.

## Language Rules

Locked rules:

- use words that order processors, QC, logistics, and finance will understand immediately
- do not expose database status names as the main UI language
- actions should sound like real work, not system mutation
- blocked states must explain what the user should do next
- one state should only mean one thing

Prefer:

- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `In Progress`
- `Needs Attention`
- `Needs Printing`
- `Needs Resolution`
- `Finance Review`
- `Proof Missing`

Avoid:

- `packed_pending_qc`
- `ready_for_handover`
- `assigned_to_provider`
- `awaiting_provider_update`
- `delivery_exception`
- `transition blocked`

## Global Navigation Labels

- `Overview`
- `Orders`
- `Logistics`
- `Finance Review`
- `Exports`
- `Settings`

Why this works:

- the labels are task-first
- the sidebar stays short
- state complexity lives inside queue rails and detail panels, not as separate mini-products

## Page-Level Copy

### 1. Overview

#### Page title

`Overview`

#### Supporting text

`See what needs attention today across packing, QC, ready orders, and delivery follow-up.`

#### KPI card labels

- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `In Progress`
- `Needs Attention`

#### Quick links

- `Open Orders`
- `Open Delivery Queue`
- `Review Problems`

#### Empty-state copy

`Nothing urgent right now. New work will appear here as orders move through the day.`

### 2. Orders

#### Page title

`Orders`

#### Supporting text

`Work through paid orders, print the slip, and move them through QC until they are ready for handover or pickup.`

#### Queue rail

- `Needs Printing`
- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `Needs Resolution`
- `Closed`
- `Finance Review`

Rules:

- `Needs Printing` is the first batch-print work queue
- `Finance Review` is privileged-only
- `Ready` means packed and QC-approved
- there is no permanent user-facing `QC Failed` lane in Phase 1
- QC failures should return the order to rework with notes
- `Closed` is not part of day-to-day packing work; it is archive/history

Queue-rail behavior:

- the queue rail should sit on the left side of the `Orders` workspace on desktop
- it should look like a calm Dub-style mailbox rail, not a crowded tab strip
- the active queue should be visually obvious
- count badges should be subtle, not loud
- the right side should keep most of the breathing room for the table and bulk actions

#### Primary actions

- `Print Slip`
- `Print Selected`
- `Mark Picked`
- `Mark Ready`
- `Return for Rework`
- `Add Note`
- `Open Cancellation`
- `Open Exchange`
- `Send to Finance Review`

Why this works:

- `Mark Picked` matches the live floor action after packing is complete
- `Mark Ready` matches the exact operational meaning the team wants
- `Return for Rework` is better than forcing users to manage a giant failure queue
- cancellation and exchange begin from the order itself
- `Print Selected` matches a proven queue workflow and fits the batch-slip use case

#### Bulk-selection copy

- `Select all`
- `Print selected`
- `Mark printed`
- `Selected 50 orders.`
- `Select all 300 matching orders?`

Why:

- this is familiar from Gmail-style batch UX
- it scales cleanly when there are many matching orders
- it avoids forcing the user to print one order at a time

#### Suggested table columns

- `Order`
- `Customer`
- `Route`
- `Status`
- `Items`
- `Total`
- `Delivery Charge`
- `Age`
- `Last Updated`

#### Good blocked-state messages

- `This order cannot go to QC yet. Finish packing it first.`
- `This order cannot move forward because payment is still on hold.`
- `This order is already with logistics. Reopen it first if you need to change it.`
- `Only finance can complete the next step on this order. Send it to Finance Review.`

#### Queue descriptions

- `Needs Printing`
  - `Paid orders that still need a packing slip.`
- `Ready to Pack`
  - `Printed orders waiting for packing.`
- `Waiting for QC`
  - `Packed orders waiting for QC release.`
- `Ready`
  - `QC-approved orders ready for pickup handover or provider assignment.`
- `Needs Resolution`
  - `Orders with cancellation, refund, return, exchange, or delivery issues still in progress.`
- `Closed`
  - `Finished orders kept for lookup and audit.`

### 3. Logistics

#### Page title

`Logistics`

#### Supporting text

`Assign providers, record handover, and follow ready orders through delivery or pickup.`

#### Tabs

- `Ready`
- `In Progress`
- `Needs Attention`
- `Completed`

Rules:

- `Ready` is the first delivery-side working queue
- logistics does not choose whether the order is pickup or delivery
- that choice comes from the customer / channel upstream

#### Primary actions

- `Assign Provider`
- `Record Handover`
- `Add Delivery Update`
- `Mark as Delivered`
- `Mark as Returned`
- `Record Delivery Cost`
- `New Draft`

#### Suggested table columns

- `Order`
- `Route`
- `Provider`
- `Delivery Status`
- `Reference`
- `Last Update`
- `Actual Cost`
- `Proof`

### 4. Finance Review

#### Page title

`Finance Review`

#### Supporting text

`Check payment status, settlement details, refund actions, and finance-sensitive exceptions in one restricted workspace.`

#### Suggested table columns

- `Order`
- `Customer`
- `Channel`
- `Payment Status`
- `Settlement Status`
- `Refund Status`
- `Assigned To`
- `Last Updated`
- `Open`

#### Drawer titles

- existing row:
  - `Finance review details`
- new row:
  - `New finance review`

#### Drawer field labels

- `Order number`
- `Customer`
- `Channel`
- `Payment status`
- `Settlement status`
- `Refund status`
- `Finance owner`
- `Reference`
- `Notes`

#### Good blocked-state messages

- `Only finance can complete the next step on this order.`
- `Refund cannot begin until the request is approved.`
- `This order is already closed and cannot be changed here.`

### 5. Exports

#### Page title

`Exports`

#### Supporting text

`Download snapshots, operational lists, and packet-ready outputs without leaving the workspace.`

#### Suggested table columns

- `Export`
- `Purpose`
- `Scope`
- `Created By`
- `Created At`
- `Status`
- `Open`

#### Primary actions

- `New export`
- `Download`
- `Open`

#### Empty-state copy

`No exports yet. New downloads will appear here when they are generated.`

### 6. Settings

#### Page title

`Settings`

#### Supporting text

`Manage delivery rules, pricing, and integration settings from one controlled workspace.`

#### Settings rail

- `Delivery partners`
- `Fulfillment logic`
- `Delivery pricing`
- `Integrations`

Rules:

- these are settings sections, not separate products
- the settings rail should use the same calm left-rail pattern already used for queue buckets
- the active settings section should be visually obvious
- users who can draft or approve at least one settings section should be allowed into this page
- once inside, they should only see the sections relevant to their role

#### Shared page behavior

All settings sections should use the same working pattern:

- top search bar
- optional filters when needed
- one main table/directory card
- pagination at the bottom-right of the card
- click a row to open details in a right-side drawer
- click `New` to open the same drawer in empty state
- the drawer must contain an `Audit history` area for the current record
- the audit area must show:
  - `Created by`
  - `Last edited by`
  - `Last edited at`
  - `Change log`
- the audit area must be visible to leads and `head_ops`

Do not:

- place a large inline form permanently on the page
- split create and edit into different page types
- expose technical field names to non-technical users

#### 6.1 Delivery partners

##### Section title

`Delivery partners`

##### Supporting text

`Keep your delivery providers, contact details, and approval status up to date.`

##### Suggested row columns

- `Provider`
- `Coverage`
- `Delivery types`
- `Contact`
- `Status`
- `Open`

##### Drawer titles

- existing row:
  - `Partner details`
- new row:
  - `New delivery partner`

##### Drawer field labels

- `Business name`
- `Contact person`
- `Email address`
- `Phone number`
- `Business address`
- `Delivery types`
- `Coverage areas`
- `How updates come in`
- `Approval status`
- `Notes`

##### Workflow rule

- logistics staff create, edit, and submit drafts
- draft ownership is not exclusive; another logistics staff user may continue the draft
- logistics lead and `head_ops` approve or reject
- approved records should not be casually edited in place; a new controlled edit cycle should be used when needed

#### 6.2 Fulfillment logic

##### Section title

`Fulfillment logic`

##### Supporting text

`Control which delivery or pickup choices are available in each area.`

##### Suggested row columns

- `Area / Pickup point`
- `Fulfillment type`
- `Available options`
- `Store`
- `Status`
- `Open`

##### Drawer titles

- existing row:
  - `Rule details`
- new row:
  - `New fulfillment rule`

##### Drawer field labels

- `Store`
- `Area or pickup point`
- `Alternative names customers may use`
- `Fulfillment type`
- `Available options`
- `Same-day cutoff time`
- `Available days`
- `Use Lagos default options if area is unclear`
- `Status`
- `Notes`

##### Fulfillment type values

- `Delivery`
- `Store pickup`
- `Locker pickup`
- `Provider pickup`

##### Available options values

- `Same-day`
- `Standard`
- `Extreme`

##### Workflow rule

- logistics staff do not create or edit fulfillment logic
- logistics lead creates, edits, and submits drafts
- `head_ops` approves or rejects
- record audit must remain visible on the rule drawer

#### 6.3 Delivery pricing

##### Section title

`Delivery pricing`

##### Supporting text

`Control how much each available delivery choice costs.`

##### Suggested row columns

- `Area`
- `Option`
- `Charge`
- `Store`
- `Status`
- `Open`

##### Drawer titles

- existing row:
  - `Price rule details`
- new row:
  - `New price rule`

##### Drawer field labels

- `Store`
- `Area`
- `Fulfillment type`
- `Option`
- `Customer charge`
- `Currency`
- `Start date`
- `End date`
- `Priority`
- `Status`
- `Notes`

##### Option values

- `Same-day delivery`
- `Standard delivery`
- `Extreme delivery`

##### Workflow rule

- logistics staff create, edit, and submit pricing drafts
- logistics lead and `head_ops` approve or reject
- logistics lead does not create pricing drafts in the locked Phase 1 workflow
- record audit must remain visible on the pricing drawer

#### 6.4 Integrations

##### Section title

`Integrations`

##### Supporting text

`View and manage the channel and middleware settings that support delivery operations.`

##### Suggested row columns

- `Connection`
- `Store`
- `Purpose`
- `Status`
- `Last checked`
- `Open`

##### Drawer titles

- existing row:
  - `Integration details`
- new row:
  - `New integration setting`

##### Drawer field labels

- `Connection name`
- `Store`
- `Purpose`
- `Update method`
- `Status`
- `Last checked`
- `Notes`

##### Workflow rule

- this section is tech / backend managed
- no normal maker-checker flow
- no raw secret fields in the standard admin drawer
- the UI may show configuration status, enablement, last check, and backend note
- every change still needs audit history on the record

#### Shared drawer buttons

Use these by section:

- `Delivery partners`
  - `Save draft`
  - `Submit for approval`
  - `Approve`
  - `Reject`
  - `Deactivate`
  - `Close`

- `Fulfillment logic`
  - `Save draft`
  - `Submit for approval`
  - `Approve`
  - `Reject`
  - `Deactivate`
  - `Close`

- `Delivery pricing`
  - `Save draft`
  - `Submit for approval`
  - `Approve`
  - `Reject`
  - `Deactivate`
  - `Close`

- `Integrations`
  - `Save changes`
  - `Disable`
  - `Close`

Avoid:

- `Create record`
- `Persist`
- `Mutate`
- `Save config`

#### Plain-language difference between the two key settings sections

- `Fulfillment logic`
  - `Decides what customers are allowed to choose.`
- `Delivery pricing`
  - `Decides how much those allowed choices cost.`

Additional settings behavior:

- delivery partners should stay in a paginated table
- clicking a provider row should open a right-side drawer
- the first drawer state for an existing provider should be read-only details
- `Edit` should appear only when the provider is still in `Draft`
- `New` should open an empty editable drawer
- approved and pending-approval providers should be reviewable, not casually editable
- maker-checker is section-specific, not page-wide
- `Integrations` must not pretend to be a normal business workflow if the real change happens on the backend
- provider code should not be a free text field in normal use
  - on a new draft, show `Generated when you save the draft`
  - after first save, show the generated code as locked continuity data
- single-choice provider settings should use dropdowns with business labels
- service, coverage, and fulfillment capability choices should use explicit multi-select controls, not comma text entry
- system status flags such as API support, manual-update requirement, and integration readiness should be displayed as review status, not as ordinary operator-edit checkboxes
- contract capture should begin from a user-facing file picker rather than raw storage key / URL entry

### 7. Order Detail

#### Panel title

`Order Details`

#### Section titles

- `Order Summary`
- `Items in this Order`
- `QC Check`
- `Delivery Plan`
- `Handover Record`
- `Proof`
- `Delivery Cost`
- `Payment Review`
- `Notes and Issues`
- `Activity`

Rules:

- `Payment Review` is privileged-only
- the summary must come first
- the actions shown should depend on the current role and state

#### Detail labels

Prefer:

- `Order Number`
- `Customer`
- `Channel`
- `Route`
- `Status`
- `Payment`
- `Assigned Provider`
- `Delivery Reference`
- `Handled By`

Avoid:

- `Order Operation ID`
- `Provider Assignment ID`
- `Fulfillment Attempt`

## Status Labels

Preferred user-facing status labels:

- `Payment Hold`
- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `In Progress`
- `Needs Printing`
- `Needs Resolution`
- `Delivered`
- `Returned`
- `Cancelled`
- `Needs Attention`
- `Refunded`

Important rule:

- `QC Failed` may exist in event history or notes
- it should not be a dominant permanent lane in the Phase 1 UI

## Role Fit

### `order_processor`

Should immediately understand:

- `Ready to Pack`
- `Waiting for QC`
- `Print Slip`
- `Mark Picked`

### `qc_operator`

Should immediately understand:

- `Waiting for QC`
- `Mark Ready`
- `Return for Rework`

### `logistics_coordinator`

Should immediately understand:

- `Ready`
- `Assign Provider`
- `Record Handover`

### `logistics_tracker`

Should immediately understand:

- `In Progress`
- `Needs Attention`
- `Add Delivery Update`
- `Record Delivery Cost`

### `finance_officer` and `finance_lead`

Should immediately understand:

- `Finance Review`
- `Payment Review`
- `Settlement`
- `Refunded`

## Final Rule

The UI language in `Cart Titan` must help operators act without mentally translating backend concepts.

If a label sounds like it belongs in:

- a schema
- an API response
- a developer dashboard

then it is probably the wrong label for the page.
