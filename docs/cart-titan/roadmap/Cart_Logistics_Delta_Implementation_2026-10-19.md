# Cart logistics delta: implementation and design

Status: all six tickets implemented and deployed live. Production acceptance passed. The external Odoo staging source-lookup proof remains blocked by the pre-existing unavailable staging hostname, detailed below. Original baseline main 8e8efe7. Parent CT-020.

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


### Verified releases: batches 1 and 2

Batch 1 PR #22: implementation 836a9793e8a4ffdec50aa274d6fa38a162de9eec, production a746f7d826bfe3917290616d49f6d0b36bc4e288. PR regression 39334247948, Woo compatibility 39334247842, staging 39334247805, production 39335739367: all successful. Public build identity verified.

Batch 2 PR #23: implementation 756756f6bd7da32a2380f60a723fedc36009b6af, production 1af4d92d03874b0bf885be5199fa3b45f8d1c095. PR regression 39335452837, staging 39335749421 and production 39337112467 all successful. Public build identity verified.

### Batch 3: existing-sale intake and verified Woo milestones

CT-020.5 adds one focused New delivery page using the normal shell, cards and form patterns. A read-only Ymir/Odoo lookup verifies an exact paid POS receipt and original amounts/items. Staff enter destination and purchase origin and confirm goods remain at BuyBetter. A source revision prevents creating from stale review; create-only ingestion plus the existing source uniqueness constraint prevents competing submissions from overwriting the first address. Unsupported refund, fractional quantity, negative adjustment or missing-SKU receipts require review before creation. International areas are excluded from this Nigeria-only form. Payment and inventory stay on the original source sale.

CT-020.6 persists one current Woo milestone per order with the physical action. The existing bounded handoff process relays after commit, retries lost acknowledgements, and uses leases and event identity to reject stale responses. Woo row locks protect against concurrent native cancellation/hold writes; amount and currency checks protect source facts. Woo completion stock hooks and reservation release are suppressed for reflection. Normal Woo hooks remain intact for unrelated actions. Cart detail polls active synchronization and shows a bounded retry action for failed handoffs. Verified FEZ collection uses the existing durable notification ledger for its feedback request, keeping one message owner.

The only new table is the per-order Woo acknowledgement record; no generic job framework, new carrier API, new payment flow, historical booking replay, or workflow replacement. Existing tests in this batch are unchanged. Added backend source/race/worker/FEZ notification coverage, a focused intake UI test file, and a standalone Woo contract test. Native Woo 11.2.1/PHP 8.2.34 checks used unsaved objects and an isolated temporary InnoDB table: direct and queued email suppressed, stock marker preserved, actual row-lock semantics verified, cancellation wins after lock release, and no live orders/products/messages changed. This verifies native hooks and locking with redirected persistence, not a real customer-order write.

Release order: Ymir candidate b6e81e12f4c5aac378b5826d6ea3b0912c6d7dd6 based on actual production 7e1ecb55fbe80cc0882e5aa37f39033c1fa05fba through staging and production; approved Woo 0.1.35 full versioned package; final Cart release through staging and production. PR #123 reviewed the bridge, and PR #126 integrated the refreshed release ancestry. The older 152df4a-based release was cancelled before deployment because it would omit newer Zoho/auth and CI changes. Cart staging's outbound Woo and FEZ workers remain disabled. All existing regression gates remain enabled. Final release identities are recorded below.


### Final candidate validation

Cart candidate 1b415373164c0f2dd677d4fed4b5c7db43f01575: full PR regression 39339137194, Woo compatibility 39339137112 and staging 39339152104 passed. API: 523 passed, one intentional SQLite-only race skip (the corresponding PostgreSQL case runs). Frontend: 118 passed; production build passed. All 19 Woo standalone scripts passed. The staging build-info endpoint reports the exact candidate and unchanged API contract cart-titan-2026-08-04.1. Browser checks used the deployed staging assets with intercepted synthetic API data at 1440px and 390px: no page errors or horizontal overflow. These checks do not claim a real order was created.

A fresh-schema migration failure caught by CI was fixed in production migration code, with a new upgrade/rollback/re-upgrade regression; no existing migration test was changed. Existing acknowledgement rows survive app rollback.

Ymir's current-live candidate passed 1,367 backend tests on a fresh local PostgreSQL database. Its normal hosted staging and production release gates subsequently passed. The Gaia CI controller failed before runner registration; documented GitHub-hosted routing was enabled with the identical checks. This does not repair the controller. See Ymir's infrastructure record for restoration requirements.

### Changed code and test integrity

Production changes are limited to Cart worklist/waybill/source-date/QC/return/intake/fulfillment services and corresponding routes, schemas and existing UI surfaces; one Woo acknowledgement model/migration; the existing notification worker and deploy flag; Woo purchase-date payload and guarded status-reflection endpoint; and Ymir's read-only POS lookup, fulfillment relay and notification ownership marker. No new checkout, carrier integration, stock or payment workflow was added.

New Cart API test files: test_logistics_worklist.py, test_qc_printer_eligibility.py, test_source_purchase_date.py, test_return_receipt.py, test_delivery_intake.py, test_woo_fulfillment_sync.py and test_woo_sync_migration.py. New frontend files: carrier-worklist.test.tsx, Waybill.test.tsx, ReturnReceipt.test.tsx and NewDeliveryPage.test.tsx. New Woo scripts: order-purchase-date-test.php and fulfillment-reflection-test.php. New Ymir files: test_delivery_sale_lookup.py and test_cart_fulfillment_bridge.py.

Existing test files modified: only the expressly approved QC error wording in test_api_workflow.py and test_bulk_workflow.py and the approved first test rename. No other baseline test was modified, removed or weakened.


Ymir release b6e81e12f4c5aac378b5826d6ea3b0912c6d7dd6 is now live: staging 39340026921 and production 39340904203 both passed all gates, including full regression, deployed image identity, remote health and Woo stock protection. The public source-lookup routes on staging and production reject unauthenticated requests. Pre-promotion runtime inventory 39340562881 confirmed the preserved baseline. Strapi, evidence workers and the Ymir web image are outside this backend-only deployment.


Woo 0.1.35 was installed as the qualified full package after both Ymir release gates passed. The installer verified all 14 runtime file hashes and preserved shipping/total/currency/quote values on the six sampled existing Woo orders. Package SHA-256: 04f8e13d07402f3a1cd31730600dbe68fe41928f032721113d39307af959772d. No customer order status or carrier booking was changed as a smoke test.

Exact source changes: [Cart implementation diff](https://github.com/Buybetterltd/cart-titan/compare/8e8efe7b494d4c1dedbc15d73f4b4d23a30a91f5...d0512c8ecb2b5dcfdd3ed7a6352ece75dff7cda7) and [Ymir bridge diff against preserved production](https://github.com/Buybetterltd/ymir/compare/7e1ecb55fbe80cc0882e5aa37f39033c1fa05fba...b6e81e12f4c5aac378b5826d6ea3b0912c6d7dd6).


### Final live release and acceptance

Cart PR #24 deployed d0512c8ecb2b5dcfdd3ed7a6352ece75dff7cda7 through normal production run [39341893195](https://github.com/Buybetterltd/cart-titan/actions/runs/39341893195). Full API/frontend regressions, builds, image verification and public smoke checks passed. The public build-info endpoint matches the revision; the API contract remains cart-titan-2026-08-04.1. Production desktop/mobile checks of the deployed assets passed with synthetic receipt responses, no page errors or horizontal overflow.

Ymir post-release inventory [39341955340](https://github.com/Buybetterltd/ymir/actions/runs/39341955340) verified all seven expected backend containers on b6e81e1. The six checked web, Strapi and enrichment containers retained their prior identities. Woo remains active at 0.1.35 with the qualified package hash above.

Read-only audit PRs #25 and #26 add actual worker-setting and Cart-to-Ymir-to-Odoo connection checks. Full regression runs 39342026625 and 39343013178 passed. The first audit attempt 39342820377 did not execute the added checks because Docker consumed the SSH shell input; it is explicitly **not acceptance evidence** for those checks. The corrected workflow redirects stdin for commands that do not need it.

Corrected audit [39343031167](https://github.com/Buybetterltd/cart-titan/actions/runs/39343031167): production passed, with Woo and FEZ workers enabled and the read-only source lookup returning the expected not-found response from Odoo. Staging verified both workers disabled, then failed the external source lookup. No assertion was removed or weakened to make this green.

### Outstanding environment limitation

Ymir staging still targets the previously confirmed Odoo hostname adminbuybetter-odoo-develop-35367031.dev.odoo.com. Runtime inventory [39343632814](https://github.com/Buybetterltd/ymir/actions/runs/39343632814) confirms DNS resolves to 0.0.0.0 and TCP is refused. This same outage was documented on 18/19 October in Ymir_Architecture_Execution_2026-10-18.md, before this release. Staging source-lookup acceptance must be rerun after that Odoo environment is restored. Production connectivity does not substitute for this missing staging proof; staging was not pointed at production to bypass it.

The separate Gaia controller failure remains unresolved; Ymir's documented GitHub-hosted fallback runs the unchanged regression/deployment gates. No controller permissions or ownership checks were bypassed. Restore Gaia routing only after its service is repaired and qualified.

Runtime evidence, native Woo proof, installed package manifest, release JSON, browser screenshots and logs are under outputs/cart-logistics-delta-20261019/. Historical parcels are not rebooked or bulk-rewritten as part of this release; Woo reflection follows new verified physical actions.
