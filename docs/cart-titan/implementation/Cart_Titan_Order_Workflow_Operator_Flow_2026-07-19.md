# Cart Titan Order Workflow Operator Flow

Date: `Sunday, July 19, 2026`

## Live Workflow

The main operational order flow is now:

1. `needs_printing`
2. `ready_to_pack`
3. `picked`
4. `ready`

Operational meaning:

- `needs_printing`
  - order exists and is actionable
  - no packing slip has been printed yet
- `ready_to_pack`
  - packing slip has been generated and recorded
  - floor team can now pack the order
- `picked`
  - picker has packed or bagged the order
  - order is now waiting for QC review
- `ready`
  - QC approved the packed order
  - logistics can assign provider or record handover

## Live Actions

### Print slip

- available from:
  - `needs_printing`
- result:
  - opens a printable packing-slip artifact
  - includes:
    - human-readable order reference
    - Cart Titan order operation UUID
    - QR code generated from the Cart Titan UUID
    - item lines
    - picker and QC signature boxes
  - after the artifact is prepared, Cart Titan records the print event and moves the order to `ready_to_pack`

### Quick pick scan

- available on:
  - Orders page
- operator behavior:
  - scan the Cart Titan order operation UUID
  - scanner types into the quick-pick field
  - Enter submits automatically on keyboard-wedge scanners
- result:
  - Cart Titan calls `mark-picked`
  - order moves from `ready_to_pack` to `picked`

### Drawer mark picked

- available from:
  - `ready_to_pack`
- result:
  - moves the order to `picked`

### QC pass

- available from:
  - `picked`
- result:
  - moves the order to `ready`

### Return for rework

- available from:
  - `picked`
- result:
  - moves the order back to `ready_to_pack`

## Logistics Flow

Once QC has moved the order to `ready`, logistics owns the next operational lane.

### Provider assignment

- available from:
  - `ready`
- actor:
  - `logistics_coordinator`
  - `logistics_lead`
  - `head_ops`
- result:
  - Cart Titan shows only approved and compatible providers
  - assignment is recorded against the order
  - estimated delivery cost can be captured at assignment time

### Handover

- available from:
  - `ready`
  - after a provider has been assigned
- actor:
  - `logistics_coordinator`
  - `logistics_lead`
  - `head_ops`
- result:
  - order moves from `ready` to `in_progress`
  - handover reference and note are recorded

### Delivered

- available from:
  - `in_progress`
  - `delivery_exception`
- actor:
  - `logistics_tracker`
  - `logistics_lead`
  - `head_ops`
- result:
  - provider-side delivered update is recorded
  - final delivery cost can be captured in the same update
  - order moves to `delivered`
  - delivery queue classifies it under `completed`

### Issue reported

- available from:
  - `in_progress`
  - `delivery_exception`
- actor:
  - `logistics_tracker`
  - `logistics_lead`
  - `head_ops`
- result:
  - Cart Titan records a provider-side issue update
  - order moves to `delivery_exception`
  - delivery queue classifies it under `needs_attention`

## Actor Rules

- `order_processor`
  - can print
  - can mark picked
- `qc_operator`
  - can mark ready
  - can return for rework
- `order_processing_lead`
  - can perform backward override
- `head_ops`
  - can perform backward override

Backward movement is intentionally not a normal queue action.
It is exposed only in the order drawer through the override control.

## Audit History

The order drawer now shows workflow audit cards with:

- event title
- actor
- timestamp
- note
- `from_status -> to_status` transition where applicable

This is the main operator-facing history surface for workflow movement.

## Production Proof On July 19, 2026

- production normalized delivery-rule tables were restored from staging
- production delivery-rules API now returns `169` active merged rows
- production still retained the two live `ready_to_pack` orders for manual testing
- staging and production both serve the new overview payload including `picked`

## Follow-Up Gap

No remaining runtime gap is tracked in this note.
The retired QC lane has been removed from the active contract/spec language.
