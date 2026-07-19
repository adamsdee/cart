# Cart Titan Phase 1 E2E Acceptance Matrix

Date: `2026-07-12`

Related docs:

- [Cart Titan Phase 1 TDD Plan](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Phase1_TDD_Plan.md:1)
- [Cart Titan Phase 1 Wayfinder](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Phase1_Wayfinder.md:1)
- [CT-Execution_Ticket_Map.md](/Users/kamsi/Downloads/odoo1/docs/cart-titan/tickets/CT-Execution_Ticket_Map.md:1)

## Purpose

This file answers one practical delivery question:

- after we finish a ticket, what exactly do we test end to end?

It exists because not every ticket needs the same level of verification.

Some tickets need:

- unit/repository/API/UI checks only

Some tickets need:

- full operator-flow end-to-end proof

This matrix prevents two bad outcomes:

- pretending a foundational ticket needs a fake full-flow test before the flow exists
- forgetting to rerun the real end-to-end flows once the required slices are present

## Test Cadence Rule

Use two layers of done checks:

### 1. Ticket-level completion checks

Run after every child ticket:

- unit/service/API/UI tests relevant to that ticket
- blocked-state checks
- role visibility checks where relevant
- schema/API contract checks where relevant

This is mandatory for every ticket.

### 2. Flow-level E2E acceptance checks

Run only when the ticket completes or changes a real user journey.

This is mandatory whenever a ticket changes:

- queue membership
- QC progression
- provider assignment
- provider updates
- delivery-cost capture
- cancellation/refund/reversal
- exchange/replacement/redelivery
- outward sync to `Ymir` / `Odoo` / channels

So the rule is:

- not every tiny ticket gets a brand-new full E2E run
- but every ticket that changes a live journey must rerun the affected E2E scenarios

## Required Evidence Format

When an E2E scenario is run, retain:

- deployed commit or local commit under test
- seed/input order or case reference
- resulting queue bucket(s)
- key event/timeline proof
- resulting external side effect if relevant:
  - `Ymir`
  - `Odoo`
  - provider update
  - refund/reversal result

## Scenario Matrix

| Scenario ID | Flow | Minimum ticket gate before first real run | Must rerun when these tickets change | Evidence to keep |
| --- | --- | --- | --- | --- |
| `E2E-A` | Payment hold visibility and block | `CT-002.4`, `CT-003.4` | `CT-002.3`, `CT-002.4`, queue/UI tickets | queue bucket, blocked action, user-facing message |
| `E2E-B` | Needs Printing -> Print Selected -> Ready to Pack | `CT-002.4`, `CT-003.4` | queue/API/UI/printing tickets | print batch, queue movement, reprint trace |
| `E2E-C` | Ready to Pack -> Waiting for QC -> Ready | `CT-004.1`, `CT-004.2` | QC/backend/UI tickets | QC record, queue movement, blocked handover before QC |
| `E2E-D` | Ready -> provider assignment -> handover -> In Progress | `CT-005.2`, `CT-003.4` | assignment/handover/API/UI tickets | assignment history, handover record, queue movement |
| `E2E-E` | Provider update -> timeline -> delivered / exception / returned | `CT-005.3`, `CT-003.4` | provider update tickets, queue/detail API, UI detail timeline | provider update source, mapped status, queue result |
| `E2E-F` | Actual delivery cost captured and reflected outward | `CT-005.4`, `CT-001.3` | provider-cost / Odoo reflection tickets | cost value, confirmation event, Odoo reflection proof |
| `E2E-G` | Cancellation request -> resolution -> reversal/refund | `CT-008.2`, `CT-008.3`, `CT-008.6` | resolution/refund/reversal tickets | resolution case, approval lane, reversal/refund outcome |
| `E2E-H` | Exchange / replacement / redelivery | `CT-008.4`, `CT-008.5` | resolution tickets | case history, queue movement, resulting fulfillment path |
| `E2E-I` | Role-based visibility across all main lanes | `CT-003.4`, `CT-008.6` | auth/RBAC/API/UI tickets | screenshots or assertions per role |
| `E2E-J` | Outward status sync to channels / `Ymir` where relevant | `CT-006`, `CT-007`, plus relevant ops flow | channel sync / Ymir sync tickets | source order, internal state, outward mapped state |

## Detailed Flow Cases

### `E2E-A` Payment hold visibility and block

Prove:

- order appears in the correct non-actionable lane
- order is not treated as printable/actionable
- UI explains why it is blocked

### `E2E-B` Needs Printing batch-print flow

Prove:

- actionable unprinted orders appear in `Needs Printing`
- operator can multi-select rows
- `Print Selected` creates a traceable print batch
- printed orders leave `Needs Printing`
- printed orders appear in `Ready to Pack`
- reprint remains traceable

### `E2E-C` QC release flow

Prove:

- packed order enters `Waiting for QC`
- QC can mark `Ready`
- QC can return for rework
- orders cannot reach handover without QC release

### `E2E-D` Assignment and handover flow

Prove:

- only `Ready` orders can be handed to logistics
- provider assignment is append-only
- handover record is created
- custody transfer is auditable

### `E2E-E` Provider update flow

Prove:

- internal manual update lands correctly
- provider form update lands correctly
- provider API/webhook update lands correctly
- timeline preserves source attribution
- queue movement matches the mapped state

### `E2E-F` Delivery-cost reflection flow

Prove:

- checkout delivery charge remains unchanged
- actual delivery cost lands later
- actual cost is visible in Cart Titan
- actual cost reflection to `Odoo` is auditable

### `E2E-G` Cancellation and refund flow

Prove:

- case starts from the order
- it routes into `Needs Resolution`
- finance-sensitive control is respected
- reversal/refund execution is safe and traceable
- closed result leaves live work queues

### `E2E-H` Exchange / replacement / redelivery flow

Prove:

- the original order history is preserved
- the resolution case remains auditable
- resulting fulfillment path is explicit
- unresolved work stays in `Needs Resolution`

### `E2E-I` Role visibility matrix

Prove at minimum:

- `order_processor`
- `qc_operator`
- `logistics_coordinator`
- `logistics_tracker`
- `finance_officer`
- `finance_lead`
- `head_ops`

For each role, prove:

- visible queues
- hidden queues
- allowed actions
- blocked actions

### `E2E-J` Outward sync behavior

Prove where applicable:

- internal state remains richer than outward state
- outward sync does not collapse internal truth
- channel / `Ymir` / `Odoo` updates happen only at the intended points

## Practical Rule Per Ticket Family

### Foundation tickets

Examples:

- `CT-002.1`
- `CT-002.2`
- `CT-002.4`

Required after completion:

- ticket-level tests
- at most targeted smoke E2E where the flow already exists

### Workflow tickets

Examples:

- `CT-004.*`
- `CT-005.*`
- `CT-008.*`

Required after completion:

- ticket-level tests
- rerun the affected E2E scenarios from the matrix

### UI tickets

Examples:

- `CT-003.*`

Required after completion:

- route/component tests
- role visibility tests
- queue movement smoke checks
- rerun relevant full E2E scenarios once real API wiring exists

## Minimum Release Gate

Before any real operator rollout, the following must have passed at least once on the intended environment:

- `E2E-A`
- `E2E-B`
- `E2E-C`
- `E2E-D`
- `E2E-E`
- `E2E-F`
- `E2E-I`

If cancellation/refund is in scope for that rollout, also require:

- `E2E-G`

If exchange/replacement/redelivery is in scope for that rollout, also require:

- `E2E-H`
