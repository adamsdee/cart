# Cart logistics delta: implementation and design

Status: implementation in progress. Baseline main 8e8efe7; deployed application 623b5be; Woo 0.1.33. Parent CT-020.

## Scope and layout

Use the current light, border-first Cart shell, typography, neutral cards and restrained status colors. Keep the sidebar and queue rail. Do not introduce a dashboard, parallel shipment list or new generic form framework.

### Orders / Logistics worklist

Retain the existing table. Add the original order date beneath the order reference (short, subdued, labelled Placed) rather than another wide column. Retain Latest event. Add one Carrier dropdown beside the existing filters, populated from the current assignment and including Unassigned; filter all pages server-side. Selection resets on filter changes. Search should also locate a recorded waybill.

### Order detail / Fulfillment

Keep logistics partner and destination visible. Show Waybill as a compact value with Add/Edit for permitted staff. Editing expands an inline labelled form: waybill, correction reason when replacing a value, Save and Cancel. Preserve entered text on errors, show stale-record errors clearly, disable duplicate submits and refresh the canonical record after save. Show FEZ's confirmed booking separately.

Returned parcel action belongs here, available only in the appropriate dispatched/exception lifecycle. Its compact form records the reason, parcel condition and explicit physical receipt confirmation. The existing Returned queue then supplies the receipt list. Audit history records who received it and when.

### New delivery screen

Entry point: one New delivery action in Logistics. It opens a focused page within the existing shell, with Back to Logistics.

Step 1: existing receipt/reference lookup. Step 2: read-only verified sale/customer/items plus missing destination fields and a walk-in/consultation origin. Step 3: Create delivery; show the linked existing record on repeat submissions. No editable price or payment fields and no duplicate checkout. Use existing area/route controls and validation. Implement only source types whose payment and identity contracts are verified.

### QC

Use existing Mark as QC / Pass QC controls. Printer-only is eligible; a picker sees a concise explanation that another person must check their work. Individual and bulk eligibility agree.

### Woo reflection

The Fulfillment card shows the most recent requested milestone as Pending, Updated or Needs attention. Operators should not repeat physical handover because source synchronization is pending. Place retry/review inside the existing detail context, not a separate queue framework. Normal customer messages remain owned by their existing notification path.

## Testing and affected systems

Worklist/waybill/QC changes are Cart-only. Purchase date changes touch Woo post-order payload and Cart ingest, preserving existing contracts. Return receipt changes Cart only; no automatic refund/restock. Existing-sale lookup may add a narrow Ymir read-only Odoo bridge. Woo reflection touches Woo statuses and may invoke external hooks; guard notification duplication and source-terminal states before activation.

Full existing suites remain required. Add tests in new files. Use synthetic local/staging fixtures and controlled transports. Production verification is read-only. FEZ's staging worker must stay disabled because staging contains real credentials.

## Progress and release evidence

Record each implementation commit, exact staged/production revision, full test totals, runtime health and visual checks here as batches complete. No historical parcel is rebooked merely to reconcile old statuses.

### Batch 1: worklists, waybills, purchase date and QC

Implemented CT-020.1–3. Only existing-test changes are the expressly approved QC assertion wording and test name. New regressions cover current carrier history, finance filtering, stale-waybill review, original purchase time, Lagos midnight in both PDF formats and queues, and picker independence after rework. Added pypdf to development dependencies solely to inspect generated PDFs.

Local full frontend: 113 passed and production build passed. All 18 standalone Woo test scripts passed on local PHP. Initial local API suite: 468 passed, 24 PostgreSQL skips, two Redis setup errors because no disposable Redis was configured; this is not an accepted release gate. Full CI with PostgreSQL/Redis is required before merge. Focused final API regressions: 15 passed. Standards/spec reviews caught finance filter and stale-form recovery inconsistencies; both corrected with regression coverage.

### Batch 2: physical carrier return receipts

Implemented CT-020.4 using the existing Returned queue and fulfillment events. Existing logistics status-update permission is required. Capture parcel condition, return reason and explicit physical receipt; server supplies actor/time. A completed carrier handover and return/exception state are mandatory. Matching retries record once; conflicting corrections require review. Provider updates cannot reopen a received return. The source-processing replay guard now preserves returned_complete and source ingest takes the same order lock to avoid racing physical actions. No payments, inventory, refunds, carrier bookings or notifications are created by receipt.

New tests cover receipt validation and roles, duplicate/racing submissions, commercial-fact preservation, source replay and form reset when changing parcel. Both review axes completed; the replay and form-reuse findings were fixed. Existing tests unchanged in this batch.
