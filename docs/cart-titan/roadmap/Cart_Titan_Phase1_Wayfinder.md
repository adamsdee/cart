# Cart Titan Phase 1 Wayfinder

Date: 2026-07-12

## Destination

Build the first working `Cart Titan` lane on top of `Ymir Core` so BuyBetter can stop using channel admin and sheets as the internal source of truth for order-processing, QC, handover, and provider follow-up.

## Locked Boundaries

- `Cart Titan` = operator-facing workflow UI
- `Ymir Core` = integration/orchestration/API/backend
- `Odoo` = stock/outbound truth
- channels = customer order/source truth

Code/package boundary:

- `Cart Titan` must be its own apps:
  - `cart-titan-api`
  - `cart-titan-web`
- `Ymir` remains its own apps:
  - `ymir-api`
  - `ymir-web`
- no shared application packages between them in Phase 1
- shared infrastructure is acceptable; shared code is not

## Phase 1 Map

### Track A. Domain and persistence foundation

- finalize Cart Titan schema contracts
- add DB tables/migrations
- add repository layer
- add service-layer workflow/state engine

Blocking edges:

- blocks all API and frontend slices

### Track B. Odoo prerequisite foundation

- finish outbound-routing prerequisites for non-POS channels
- confirm stock deduction from correct serving locations
- confirm Odoo reflection seam for actual delivery cost

Blocking edges:

- blocks production-grade operational truth
- some Cart Titan UI can start before this, but operational rollout cannot

### Track C. Core order-ops API layer

- create order-operation records from normalized orders
- route classification
- queue/detail/timeline APIs
- role guards

Blocking edges:

- depends on Track A
- blocks frontend work beyond static scaffolds

### Track D. Cart Titan operator UI foundation

- queue-rail `Orders` workspace
- order detail page
- role-aware actions
- plain-language errors and statuses
- design-guide-aligned surfaces

Blocking edges:

- depends on Track C

### Track E. QC workflow

- send-to-QC -> waiting-QC
- QC ready / return-for-rework
- QC reason/note
- QC gating

Blocking edges:

- depends on Tracks A, C, D

### Track F. Provider assignment and update seam

- provider config
- provider assignment
- provider form/manual/API status updates
- actual delivery cost capture

Blocking edges:

- depends on Tracks A, C, D
- needed before full logistics rollout

### Track G. Outward reflection

- push simplified statuses outward
- reflect actual delivery cost into Odoo
- keep Cart Titan richer than outward surfaces

Blocking edges:

- depends on Tracks B, C, F

### Track H. Woo shrink and exit boundary

- reduce `WooCommerce` into a thinner storefront shell
- move checkout decisioning into `Cart Titan`
- keep normalization/retry safety in `Ymir`
- retire Woo as a daily ops surface

Blocking edges:

- depends on Tracks C, D, E, F
- aligns with `CT-006`

### Track I. Post-order resolutions

- add explicit cancellation/refund/replacement/exchange/redelivery cases
- keep operator workflow in `Cart Titan`
- keep reversal execution and retry safety in `Ymir`
- avoid silent order-history mutation

Blocking edges:

- depends on Tracks C, D, F
- aligns with `CT-008`

## Recommended Build Order

1. Track A
2. Track B
3. Track C
4. Track D
5. Track E
6. Track F
7. Track G
8. Track H
9. Track I

## First Proof Slice

The first meaningful proof should be:

- one payment-cleared order appears in Cart Titan
- order processor can see it in the right work queue
- batch printing can start from `Needs Printing`
- QC gate works
- logistics coordinator assigns provider
- logistics tracker or provider form updates status
- actual cost lands
- timeline is auditable

## Locked Queue View

The `Orders` workspace should not be one giant table of all orders.

It should behave like an inbox of work queues.

Locked `Orders` queue buckets:

- `Needs Printing`
- `Ready to Pack`
- `Waiting for QC`
- `Ready`
- `Needs Resolution`
- `Closed`
- privileged `Finance Review`

Important queue reading:

- these are queue buckets, not raw database statuses
- multiple internal states may map into one queue
- terminal outcomes should leave the live work queues
- filters refine the active queue; they do not replace the queue model

## Anti-Drift Rules

- do not let frontend vocabulary drift into backend model names
- do not let provider-specific assumptions leak into shared schema
- do not let Cart Titan become a second ERP
- do not let Odoo become the queue/workbench

## Queue-aware bulk workflow (CT-021)

[Wayfinder](Cart_Titan_Queue_Aware_Bulk_Workflow_Wayfinder_2026-10-12.md) — implements normal queue progression with per-order eligibility, outcomes, and guarded retries.
