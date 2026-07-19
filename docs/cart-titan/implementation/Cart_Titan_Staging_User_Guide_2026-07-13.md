# Cart Titan Staging User Guide

## Staging link

- URL:
  - `https://orders-staging.buybetter.ng`

## Current staging admin login

- email:
  - `admin@buybetter.ng`
- password:
  - `Buybetter@1`
- role:
  - `head_ops`

## What the staging portal is for

Cart Titan is the internal order-operations portal replacing day-to-day manual processing inside WooCommerce and Shopify admin.

Current live staging scope:

- actionable order queues
- batch print trigger from `Needs Printing`
- queue movement into `Ready to Pack`
- QC workflow
- logistics assignment and handover flow
- delivery progress updates
- resolution-case entry points
- finance-sensitive payment / refund visibility lanes

## Role lanes and what each user type should use it for

### `head_ops`

Use for:

- end-to-end review of all queues
- operational supervision
- exception override / escalation review
- validating the overall flow before narrower user rollout

### `order_processor`

Use for:

- working the `Needs Printing` queue
- batch-selecting orders and triggering print
- moving printed work into packing / QC handoff
- opening cancellation / exchange / replacement cases when an issue is raised

Should not own:

- QC approval
- provider assignment
- refund approval

### `order_processing_lead`

Use for:

- supervising pre-handover order work
- handling the same queue as processors with added approval control
- approving simple pre-handover cancellation / exchange decisions

### `qc_operator`

Use for:

- reviewing packed orders
- recording QC pass / rework outcome
- moving only QC-cleared orders forward

### `logistics_coordinator`

Use for:

- assigning the dispatch lane / provider
- recording handover
- managing orders once they are `Ready`

### `logistics_tracker`

Use for:

- updating in-progress delivery state
- recording provider-side updates
- capturing actual delivery cost

### `logistics_lead`

Use for:

- supervising the logistics lane
- handling operational exceptions
- reopening or correcting restricted cases where needed

### `finance_officer`

Use for:

- reading payment status
- reading settlement posture
- reviewing payment references and verification context

Should not own:

- refund approval

### `finance_lead`

Use for:

- refund authority
- finance-side mismatch resolution
- exception handling where payment / settlement posture matters

## Current operational status of the staging build

Working now:

- login
- operational queue views
- order detail drawer
- batch print action
- QC pass / rework movement
- provider assignment and handover actions
- in-progress / delivered / exception updates
- resolution case entry points

Not yet fully complete:

- final logistics print document redesign output
- automatic cheapest-provider routing is intentionally out of the current release scope
- full production user seeding by department / person

## Recommended use right now

Use staging for:

- workflow review
- queue logic review
- role / permission review
- operational acceptance walkthroughs

Do not use staging yet as the final live floor tool until:

- the print artifact redesign is approved
- named user accounts are seeded for the real operators

## Explicit scope note

The current release path does **not** include automatic cost-based provider routing.

What is included now:

- manual provider assignment
- handover recording
- delivery progress updates
- actual delivery-cost capture
- provider drawer review flow:
  - click a provider row to review details
  - only `Draft` providers expose `Edit`
  - `New Draft` opens an empty drawer
  - provider code is generated on first save, then stays locked for continuity
  - provider mode, cost policy, and integration modes are controlled dropdowns
  - services, coverage, and fulfillment methods are controlled multi-select check groups
  - `Supports API`, `Requires manual update`, `Pickup configured`, `Delivery configured`, and `Integration enabled` are shown as system status, not normal edit inputs
  - provider contract capture now starts with a file picker and uploads straight into object storage when the bucket is configured

What is intentionally not included in this release:

- system-driven cheapest-provider auto-routing
- automatic logistics assignment policy optimization
