# Cart logistics and order-processing note: current-state audit

Date: 19 October 2026. Evidence collected from 21:38 UTC onward.
Scope: the eight legible requests in `IMG_0288 2.HEIC`, including the handwritten test reference **527406**. The torn lower lines are not treated as requirements.

## Result

The note mixes working features, incomplete operator workflows, a deliberate QC restriction, and a real historical status disagreement. It is not evidence that the October simplification release broke all these functions.

| Request | Verified position | Operational implication | Smallest useful next step |
|---|---|---|---|
| A column for each logistics partner / assigning orders | **Assignment exists; carrier-specific grouping is incomplete.** Orders and Logistics show a single Logistics partner column. Selecting ready orders exposes compatible approved providers for bulk assignment. There is no dedicated provider filter or separate column per carrier. | Staff can assign orders, but cannot conveniently get a reliable server-filtered carrier worklist. | Add a provider filter and Unassigned option to the existing queue. Keep one provider field; avoid a separate workflow or hardcoded column for every carrier. |
| Delivery records for walk-in and consultation customers | **Missing for sales that never become a supported source order.** Current live records originate from WooCommerce or Shopify. There is no operator-facing manual shipment intake. Consultation purchases completed through Woo already enter the normal flow. | A POS/walk-in sale needing delivery can fall outside Cart, encouraging paper or spreadsheet tracking. | Add a small, source-linked delivery intake using the existing sale/receipt reference and existing fulfillment workflow. Do not recreate a POS, product catalogue, or payment ledger in Cart. |
| Attach a waybill number to a shipment | **Incomplete.** `ProviderAssignment.provider_reference` exists, but normal assignment input and UI do not capture it. All **5,758 live assignment rows** have an empty reference. FEZ booking references are stored separately; this does not mean FEZ has no booking references. | Staff cannot reliably save and later look up a standard carrier waybill against its shipment. A generic handover reference is not a dependable substitute. | Add an audited Save waybill action and display the value with the current assignment. Reuse the existing field and fulfillment audit history. A number does not require a document-upload subsystem. |
| Records for retrieved orders | **Meaning needs confirmation.** Customer collection already has a pickup workflow. Carrier return/retrieval has exception support but no complete physical return-receipt workflow. | A carrier reporting “returned” does not establish that BuyBetter physically received and checked the parcel. | If this means carrier returns, capture received-by, time, reason and parcel condition through a small return-receipt action. Keep any stock return/refund behind the existing Odoo/finance processes. |
| Show the date the customer placed the order | **Present in detail; absent from queue columns.** Detail shows Placed. The queue only shows Latest event, and its response does not expose `placed_at`. | Staff scanning the list can mistake a workflow event date for the purchase date or must open each order. | Add `placed_at` to the queue response and an explicitly labelled Order placed column. Retain Latest event where useful. |
| Everyone should be able to QC all | **QC access exists for processing roles, with independence restrictions.** The printer or picker is blocked from passing that order's QC. | A person who only printed the slip is also blocked even when someone else picked it. This can feel like missing permissions. Other departments do not automatically have QC permission. | Confirm who “everyone” means. If the intended rule is only “the picker cannot QC their own work,” remove the printer-only restriction consistently from individual and bulk checks, with tests. Do not silently enable self-QC or give every department broader authority. |
| Processed orders not reflecting correctly in Woo | **A real disagreement is confirmed for 527406; the obscured wording does not identify the originally expected Woo status.** Cart is Ready; Woo is Shipped. Normal Cart workflow actions do not provide a general outbound Woo status mirror. | Staff see different progress in the two systems. This order has no Cart carrier assignment/handover despite Woo saying Shipped. | Decide and document one authority for physical fulfillment. Add only the required one-way Woo status reflection at verified milestones, with duplicate-message prevention. Reconcile this old parcel from dispatch evidence before changing its operational state. |
| Printed date should be the order date | **Both current packing-slip formats already use saved `placed_at`.** Synthetic PDF checks passed. Thirty recent live orders match Woo's calendar purchase date. A delayed-first-ingest timestamp risk still exists. | The current template is not printing today's date as the order date. A bad stored date can still result in a bad printed date. | Preserve both templates. Make first ingest explicitly use the source purchase timestamp, preserve it on later events, and add a delayed-ingest test. Correct historical dates only against verified source dates. |

## Order 527406: evidence, not an assumed repair

Live Cart operation: `d8f7f835-1124-48ab-a249-0a70c487276a`.

| Fact | Evidence |
|---|---|
| Purchase time | Woo: **15 September 2026, 15:30:42 Lagos**. Cart Placed: **15:30:43 Lagos**, a one-second difference. |
| Cart printing | First print **15 September, 15:35:20 Lagos**; reprint **15:44:58**. |
| Cart picking | **15 September, 15:36:28 Lagos**. |
| Cart QC | Passed **15 September, 15:42:25 Lagos**. Cart remains **Ready**, payment cleared, actionable. |
| Woo history | Processing → On Hold by bulk edit **15 September, 15:59:54 Lagos**; On Hold → Completed **16 September, 09:36:28**; Completed → Shipped **16 September, 14:30:17**. |
| Cart dispatch evidence | **No provider assignment or handover event** in this order's recorded history. |
| Commercial value | Both sources report **₦42,912.70**. |

This order already passed QC. All 13 currently active QC-capable accounts receive “Requires picked” for another QC action because the order is already Ready. That is expected status gating, not evidence that 13 people lost permission.

The divergence dates to September, before the October 18–19 simplification and fulfillment recovery releases. The current evidence cannot identify who physically dispatched the parcel, whether it has since been delivered, or the actor behind the two later Woo status edits. Do not invent these facts or create a new carrier booking to make the screens agree.

Current code explains why a disagreement can persist: the Woo plugin hooks checkout, payment, processing and completed events; it does not hook the custom Shipped event. General source ingest does not turn every Woo operational label into a Cart handover. The maintenance function `sync_woo_needs_printing_statuses` only selects Cart orders still in Needs Printing; 527406 is Ready. No general Cart → Woo operational status mirror was found in the audited Cart release.

## QC: permission versus policy

Live role membership at inspection:

- Order Processor: **8 active accounts**, QC permission present.
- Order Processing Lead: **1 active account**, QC permission present.
- Head Ops: **4 active accounts**, QC permission present.
- Dedicated QC Operator: permission exists, **0 active accounts** currently assigned.
- Logistics, customer service and finance roles do not independently grant QC.

There are **13 distinct active QC-capable accounts**. Role permission is not a guarantee that every account can sign in or is eligible on every order; an account-specific login incident would need that person's identity and error.

The independence check looks at any recorded print batch and any historical pick event for the actor. It therefore also catches reprints and earlier attempts. An isolated API reproduction confirmed: processor prints → lead picks → processor tries QC → **409**; an independent QC actor succeeds. This is the deployed policy, not a missing button caused by a stripped role.

No orders were in Picked at the live snapshot, so the audit does not claim a current count of staff blocked by printer-only history. The synthetic reproduction establishes the behavior without advancing a real order.

Two text clarifications were requested during the audit: whether retrieved means carrier returns or customer collections, and whether QC should permit checking one's own picked work. Findings above remain conditional where those answers are needed.

## Return and waybill details

An isolated assignment request carrying `provider_reference` returns success, but that extra field is not in the accepted request model and the saved assignment reference remains null. This is stronger evidence than simply finding an unused database column.

The bulk handover form captures “Receiving provider / handover reference”; the individual handover button uses the provider code as its handover-party reference. Neither creates a standardized editable waybill on the assignment.

For a carrier return, an isolated provider status update with internal status `returned` puts the parcel into Needs attention. The Returned queue selects `returned_complete`; the same parcel does not appear there. The provider portal maps a reported return to `delivery_exception`. Those exception states can be reasonable while receipt is unresolved, but the audited code does not offer the physical receipt/closure action needed to finish the process. There were zero `returned_complete` records live at inspection. Do not simply rename all return exceptions to complete.

If retrieved means collected by a customer, the existing pickup arrival/readiness/collection workflow is the relevant feature. It should not be replaced with a carrier-return flow.

## Date verification and its limit

- A read-only comparison of the **30 newest Cart Woo records by Cart creation time** found purchase-time differences of **1–5 seconds**, no differences exceeding one minute, and no different UTC calendar dates. This is a recent sample, not a population-wide claim.
- Order 527406 also matches the source date, within one second.
- Both letter and 4×6 synthetic PDFs print **15/09/2026** when the order was placed that day, even when Cart record creation is set to **19/10/2026**.
- The current direct Woo payload uses `gmdate('c')` as the ingest envelope timestamp. Cart uses the first accepted timestamp as `placed_at`. An isolated ingest/replay probe confirmed that a later payload carrying an older original date does not correct the first stored date. Thus a delayed first delivery of the order can save an event date rather than purchase date. No wrong-day live record was established by this audit.

## Priority and affected systems

P1 means the next focused operational batch; it does not mean a checkout outage was established. P2 means the following scoped work. P3 is a usability improvement.

| Priority | Work | Cart effect | Woo / checkout effect | Ymir / Odoo effect | Acceptance evidence required |
|---|---|---|---|---|---|
| **P1** | Resolve status ownership and 527406's historical dispatch discrepancy | Reliable fulfillment status; evidence-based correction only | A future outbound mirror can trigger Woo emails/webhooks; test exact custom statuses and prevent loops/duplicate notifications. No checkout pricing work. | Use the existing integration boundary if required; no assumed inventory or accounting correction | Verified dispatch reference for historical change; dispatch, collection, failed/retried mirror and duplicate-event tests |
| **P1** | Capture and display carrier waybills | Existing assignment field + audited operator action | None required | None required | Save/readback, permission, correction history, current-assignment and unchanged-handover tests |
| **P2** | Manual delivery intake for POS/walk-in sales | New entry into existing fulfillment workflow | No second Woo checkout required | Source sale/receipt verification may touch Odoo or Ymir; must not duplicate stock deduction, revenue or payment | Existing-sale linkage, duplicate intake, source totals/items and ordinary assignment/handover tests |
| **P2** | Carrier parcel receipt, if this is the intended “retrieved” meaning | Finish existing return exception flow with physical receipt evidence | No automatic refund/status mutation merely because a parcel is received | Any stock return or refund remains a separately controlled existing action | Return reported versus physically received, duplicate receipt, actor/time and unchanged finance/stock tests |
| **P2, policy-dependent** | Adjust QC eligibility if the printer-only rule is unwanted | Same decision in individual and bulk actions | None | None | Printer-only allowed if approved; own-picker blocked unless explicitly permitted; independent checker allowed; rework/reprint and race cases |
| **P2, small preventive fix** | Use source purchase time on first ingest | Correct stored date and date-based queues/SLA | Woo post-order ingest payload only; preserve checkout and fulfillment-choice fields | Preserve the normalized source timestamp contract | Delayed payment/import, midnight in Lagos, repeat ingest, and both print formats |
| **P3, low-risk quick wins** | Provider filter and Order placed queue column | Easier carrier worklists and date visibility | None | None | Filter counts/pagination and selection clearing; correct original date display |

Do not build separate queues, a new universal status engine, a second customer/order catalogue, or carrier-specific columns to solve these requests. Extend the existing assignment, order timestamp, fulfillment event and resolution mechanisms where they meet the need.

## Verification record

Audited production API: **623b5bec0d8770f6a88267b140b767850fb44f46**. The actual running container image is `ghcr.io/buybetterltd/cart-titan-api:prod-623b5bec0d8770f6a88267b140b767850fb44f46`. Public build-info agrees. API contract remains `cart-titan-2026-08-04.1`.

Latest fetched main: **8e8efe7b494d4c1dedbc15d73f4b4d23a30a91f5**. The audit checkout's tree matches main; changes after the deployed application SHA are the previous release's documentation closeout. The Woo code inspected is the released **0.1.33** source. This audit did not reinstall or recheck every Woo runtime file; the preceding release's manifest verification is recorded in `Cart_Fulfillment_Recovery_2026-10-19.md`.

Current audit checks:

- **18 existing backend checks passed**, covering QC, reprint, packing-slip and delivery assignment behavior.
- **50 existing frontend checks passed**, covering route rendering and bulk workflow behavior.
- **6 new isolated audit probes passed**, demonstrating printer-only QC exclusion, missing waybill capture, return-exception/receipt distinction, first-ingest timestamp persistence, and both PDF formats. These characterize current behavior; they are not acceptance tests declaring the gaps fixed.
- The frontend initially lacked local dependencies. Installing the exact frozen lockfile from the local package cache using pinned pnpm 9.0.0 resolved the environment issue; no dependency manifest or lockfile changed.
- All live SQL ran in a read-only transaction with a statement timeout and rollback. Woo requests were GET only. Synthetic probes used in-memory SQLite and blocked outbound HTTP.
- No customer order, role, provider, payment, inventory, notification or live configuration was changed. No deployment was performed. Existing test files are unchanged. No authenticated walkthrough of the original reporting staff member's session was performed.

Evidence directory: `outputs/cart-logistics-note-audit-20261019/` in the parent workspace:

- `cart-live.json`, `woo-527406.json`, `woo-527406-status-notes.json`
- `date-comparison.json`
- `api-audit-tests.xml`, `frontend-tests.json`, `note-probes.xml`
- `test_note_probes.py` and the read-only collection scripts
- `synthetic-packing-slip-letter.pdf`, `synthetic-packing-slip-thermal_4x6.pdf`

## Code anchors

Paths below are relative to the audited Cart repository under `.deploy-worktrees/cart-fulfillment-regression-20261019/`.

- Queue columns and filters: `cart-titan-web/src/routes/orders/OperationalQueueRoute.tsx:371`; queue schema: `cart-titan-api/app/schemas/operations.py:26`.
- Bulk provider selection / handover inputs: `cart-titan-web/src/shared/orders/BulkWorkflowControls.tsx:85`.
- Assignment request contract: `cart-titan-api/app/schemas/operations.py:534`; assignment service: `cart-titan-api/app/services/operations.py:2236`.
- QC roles: `cart-titan-api/app/domain/rbac.py:62`; independent-QC check: `cart-titan-api/app/services/operations.py:1808`; bulk eligibility: `cart-titan-api/app/services/bulk_workflow.py:74`.
- Return queue predicate: `cart-titan-api/app/services/operations.py:454`; provider return handling: `cart-titan-api/app/services/operations.py:1031` and `:2422`.
- Source synchronization selection: `cart-titan-api/app/services/woo_print_queue_sync.py:62`; Woo hooks: `cart-titan-woo-plugin/includes/class-ct-woo-order-ingest.php:22`.
- Purchase date in detail: `cart-titan-web/src/routes/orders/OrderDetailPanel.tsx:897`; PDFs: `cart-titan-api/app/services/packing_slips.py:149` and `:274`.
- Ingest timestamp: `cart-titan-woo-plugin/includes/class-ct-woo-order-ingest.php:133`; first date storage: `cart-titan-api/app/services/ymir_ingest.py:126`.
