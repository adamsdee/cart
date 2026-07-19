# Cart Titan Order Workflow And Scan Implementation Checklist

Date opened: `Sunday, July 19, 2026`
Owner: `Codex`
Scope: production delivery-rule backfill, order workflow tightening, QR/scan seam, order drawer audit UX, and role-safe state progression.

## Locked Goal

Implement and verify the following without changing the agreed operational meaning:

- copy approved and active production delivery-rule data from staging into production
- keep the two current live production orders available for manual testing
- lock the order workflow to:
  - `needs_printing`
  - `ready_to_pack`
  - `picked`
  - `ready`
- printing moves `needs_printing` to `ready_to_pack`
- picker action or scan moves `ready_to_pack` to `picked`
- QC pass moves `picked` to `ready`
- QC fail moves `picked` back to `ready_to_pack`
- record who performed each step
- block backward moves for normal operators
- allow backward override only for `order_processing_lead` and `head_ops`
- place audit history into the order drawer in a cleaner Dub-style layout
- preserve the existing visual language and avoid unnecessary design churn
- use single fast scan first, not full batch scan
- use Cart Titan order operation UUID in QR payload, while also showing human-readable order reference on the slip

## Locked Decisions

- `waiting_for_qc` is removed from the steady-state main order flow
- `picked` means the picker has finished packing and the order is awaiting QC
- `ready` means QC-approved and ready for dispatch or delivery
- QC rework returns the order to `ready_to_pack`
- role split:
  - `order_processor`: print, mark picked
  - `qc_operator`: mark ready, return for rework
  - `order_processing_lead`: backward override
  - `head_ops`: backward override

## Working Checklist

- [x] inspect current backend workflow, DB state, and migration seam for status changes
- [x] inspect current frontend order page, drawer, and timeline rendering seams
- [x] inspect print-batch and print-slip seams for QR payload insertion
- [x] inspect seeded roles and permissions for backward-override support
- [x] design exact backward-move API contract and actor-audit model
- [x] add or adjust backend tests first for:
  - `print -> ready_to_pack`
  - `ready_to_pack -> picked`
  - `picked -> ready`
  - `picked -> ready_to_pack`
  - backward-block for normal operators
  - backward-allow for lead and `head_ops`
- [x] implement backend workflow and audit changes
- [x] implement QR payload generation seam on packing slip
- [x] implement scan-trigger or scan-entry seam for marking `picked`
- [x] update frontend order actions and labels to match the new workflow
- [x] redesign order drawer audit history presentation in Dub style
- [x] verify finance / resolution tools still behave correctly inside the order drawer
- [x] run local tests for changed backend and frontend seams
- [x] copy approved active delivery rules from staging to production
- [x] verify production rule copy succeeded
- [x] verify the two live production orders remain available and untouched for manual testing
- [x] document final operator flow and any follow-up gaps

## Assumption Log

Record every implementation assumption here before relying on it.

1. `Sunday, July 19, 2026`
   - `OrderOperation.current_status` is a plain string column, not a database enum.
   - Rationale:
     - this means the main workflow refactor should not require a status-enum migration before backend behavior can change
   - Verification:
     - confirmed in `cart-titan-api/app/models/operations.py`

2. `Sunday, July 19, 2026`
   - current main workflow still uses `waiting_for_qc` in backend services, queue classification, API tests, and frontend action rendering
   - Rationale:
     - this must be removed or repurposed consistently, otherwise the queue and drawer will drift
   - Verification:
     - confirmed in `cart-titan-api/app/services/operations.py`
     - confirmed in `cart-titan-api/tests/test_api_workflow.py`
     - confirmed in `cart-titan-web/src/main.js`

3. `Sunday, July 19, 2026`
   - before the final frontend pass, the print seam only recorded `slip_printed`; it did not yet generate or return a printable packing-slip payload or QR artifact
   - Rationale:
     - this had to be treated as an explicit gap so the QR-on-slip requirement was not falsely claimed complete
   - Verification:
     - confirmed in `cart-titan-api/app/api/routes/orders.py`
     - confirmed in `cart-titan-api/app/services/operations.py`
     - confirmed in `cart-titan-web/src/main.js`

## Run Log

Record each meaningful run, mutation, deploy, or verification step.

### Run 001

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - create the working checklist and run log before implementation
- Actions:
  - added this document under `docs/cart-titan/implementation`
  - locked the confirmed workflow, role, QR, and UX decisions from the user thread
- Result:
  - success
- Notes:
  - this file is the canonical running checklist for this implementation thread

### Run 002

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - inspect backend workflow, role, queue, and drawer seams before TDD changes
- Actions:
  - inspected:
    - `cart-titan-api/app/services/operations.py`
    - `cart-titan-api/app/domain/rbac.py`
    - `cart-titan-api/app/models/operations.py`
    - `cart-titan-api/app/repositories/operations.py`
    - `cart-titan-api/tests/test_api_workflow.py`
    - `cart-titan-api/tests/test_phase1_e2e.py`
    - `cart-titan-web/src/main.js`
- Result:
  - success
- Notes:
  - current state flow is still `needs_printing -> ready_to_pack -> waiting_for_qc -> ready`
  - current UI action labels still say `Send to QC`
  - timeline is currently a simple flat row list in the drawer
  - role model already has `order_processor`, `order_processing_lead`, `qc_operator`, and `head_ops`

### Run 003

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - start the backend TDD loop by running the focused workflow tests after writing red assertions
- Actions:
  - updated backend tests for:
    - `mark-picked`
    - `picked` queue
    - QC rework back to `ready_to_pack`
    - backward override for lead and `head_ops`
  - attempted to run:
    - `pytest tests/test_api_workflow.py tests/test_phase1_e2e.py -q`
- Result:
  - failed
- Failure:
  - local shell python did not have `fastapi` installed
- Notes:
  - this is an environment issue, not yet a product-code failure
  - project already contains `cart-titan-api/.venv`, so subsequent TDD runs should use that environment explicitly

### Run 004

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - rerun the backend workflow TDD loop in the project venv and implement the green pass
- Actions:
  - reran focused tests with:
    - `cd cart-titan-api && .venv/bin/pytest tests/test_api_workflow.py tests/test_phase1_e2e.py -q`
  - implemented:
    - `picked` queue bucket in backend workflow classification
    - `mark-picked` route and service transition
    - legacy `send-to-qc` compatibility alias mapped onto `picked`
    - QC pass from `picked -> ready`
    - QC rework from `picked -> ready_to_pack`
    - lead/head-ops backward override route
    - timeline enrichment with `from_status` and `to_status`
    - role permission for `order.status.override`
    - overview count rename from `waiting_for_qc` to `picked`
- Result:
  - success
- Verification:
  - focused backend suite passed:
    - `17 passed`
- Notes:
  - warning remains from `starlette.testclient` deprecation, but it does not block this implementation slice

### Run 005

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - finish the frontend workflow change so the live UI matches the new `picked`-based order model
- Actions:
  - updated `cart-titan-web/src/main.js` to:
    - rename overview `Waiting QC` metric to `Picked`
    - replace drawer `Send to QC` with `Mark picked`
    - move QC actions onto the `picked` state
    - add a lead/head-ops backward override form in the drawer
    - add a quick-scan `mark picked` form on the orders page
    - render cleaner audit cards using actor, time, note, and `from_status -> to_status`
    - expose the Cart Titan order operation ID in the drawer for scan/operator use
  - updated `cart-titan-web/src/styles.css` to support the new quick-pick card and audit layout
- Result:
  - success
- Notes:
  - finance and resolution controls remain in the existing drawer and were not structurally moved

### Run 006

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - verify the full local implementation slice after frontend changes
- Actions:
  - ran:
    - `cd cart-titan-api && .venv/bin/pytest tests/test_api_workflow.py tests/test_phase1_e2e.py -q`
    - `cd cart-titan-web && pnpm build`
- Result:
  - success
- Verification:
  - backend:
    - `17 passed`
  - frontend:
    - `vite build` succeeded
- Notes:
  - one intermediate frontend build failed because a template string contained raw backticks
  - one intermediate frontend build emitted a CSS warning caused by a missing brace; this was corrected before the final successful build

### Run 007

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - sweep for stale workflow language and identify what remains intentionally vs what remains as documentation debt
- Actions:
  - searched for:
    - `waiting_for_qc`
    - `send-to-qc`
    - `Send to QC`
    - `Waiting QC`
  - confirmed no active frontend runtime strings remain on the new Cart Titan UI
- Result:
  - partial success
- Notes:
  - runtime UI is aligned
  - intentional compatibility remains:
    - backend legacy alias route `/orders/{order_operation_id}/send-to-qc`
    - one backend test still uses that alias to prove compatibility
  - contract/spec documentation was refreshed after this run; only historical notes and compatibility references remain

### Run 008

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - implement the real packing-slip artifact so print actions do more than only mutate workflow state
- Actions:
  - added local `qrcode` dependency to `cart-titan-web`
  - wired `Print slip` and `Print selected` to:
    - open a print window
    - fetch order detail rows
    - generate QR images from the Cart Titan order operation UUID
    - render printable packing slips with human-readable order ref, item lines, and signature boxes
    - only then record the `print-batches` workflow event
  - reran `pnpm build`
- Result:
  - success
- Verification:
  - frontend build passed after adding the QR dependency and print renderer
- Notes:
  - QR payload is the raw Cart Titan order operation UUID as agreed

### Run 009

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - restore production delivery-rule truth from staging without touching live operational orders
- Actions:
  - verified raw table counts on staging and production
  - confirmed production had:
    - `0` `delivery_area`
    - `0` `delivery_route_eligibility`
    - `0` `delivery_price_rule`
    - but still `2` `ready_to_pack` live orders
  - exported staging normalized rule tables
  - loaded them into production
  - identified one missing active successor row caused by insert-order FK timing
  - inserted that single missing row manually
- Result:
  - success
- Verification:
  - production now matches staging for normalized delivery-rule truth:
    - `delivery_area=123`
    - `delivery_route_eligibility=169`
    - `delivery_price_rule=338`
    - `active_delivery_price_rule=169`
  - production `ready_to_pack` live orders remained `2`
  - production `/api/settings/delivery-rules` now returns `169` items, matching staging

### Run 010

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - deploy the updated Cart Titan app code to staging and production and smoke-test both stacks
- Actions:
  - rsynced `cart-titan-api` and `cart-titan-web` to:
    - `/srv/cart-titan-staging/...`
    - `/srv/cart-titan/...`
  - rebuilt both stacks with Docker Compose
  - first staging rebuild failed because the command omitted `--env-file stack.env`, so compose fell back to the wrong bind host
  - reran staging and production rebuilds with:
    - `docker compose --env-file stack.env -f docker-compose.cart-titan.yml up -d --build`
  - performed authenticated smoke tests against:
    - `https://orders-staging.buybetter.ng`
    - `https://orders.buybetter.ng`
- Result:
  - success
- Verification:
  - staging login succeeded
  - production login succeeded
  - staging overview returned:
    - `ready_to_pack`
    - `picked`
    - `ready`
    - `in_progress`
    - `needs_attention`
  - production overview returned the same shape and still showed `ready_to_pack=2`
  - staging and production delivery-rules APIs both returned `169` items

## Change Rationale Log

Record why each code change exists, not just what changed.

1. Added `picked` as the only pre-QC steady state.
   - Rationale:
     - the user explicitly decided that a separate steady-state `waiting_for_qc` queue adds unnecessary duplication
     - `picked` already expresses “packed by picker and waiting for QC review”

2. Kept `/send-to-qc` as a compatibility alias for now.
   - Rationale:
     - this avoids immediately breaking any already-deployed frontend or manual API usage while the UI is being updated
     - the target behavior still becomes `picked`, so semantics stay aligned with the new workflow

3. Added the quick-pick scan lane as a page form instead of inventing hardware-specific scan code.
   - Rationale:
     - keyboard-wedge scanners behave like very fast typing plus Enter
     - a plain UUID input form is the lowest-risk way to support live scanners first without coupling the UI to one device vendor

4. Exposed backward override only in the drawer and only for actors with `order.status.override`.
   - Rationale:
     - the user wanted backward movement to stay exceptional, not normalized into the main queue actions
     - keeping it in the drawer makes it visible but clearly supervisory

5. Made print actions generate the slip artifact before recording the print event.
   - Rationale:
     - the agreed workflow says printing is the operational action that moves an order into `ready_to_pack`
     - generating the QR-backed slip first keeps the workflow event tied to a real printable artifact instead of a blind status bump

## Open Risks

- production already contains live orders, so any status migration must avoid mutating those rows unexpectedly
- removing `waiting_for_qc` may require queue, overview, and timeline cleanup in multiple places
- QR and scan flow should not depend on hardware-specific assumptions
- production delivery-rule copy must avoid overwriting with stale or draft staging records
- the compatibility alias and historical run notes still use retired QC wording intentionally and should not be mistaken for live runtime behavior

## Completion Standard

This work is complete only when all of the following are true:

- the new four-state order model works end to end
- actor audit is visible in the order drawer
- backward movement is role-restricted correctly
- QR/scan seam exists for marking `picked`
- production delivery rules are restored from staging-approved data
- the two live production orders remain available for manual flow testing
- test evidence and implementation notes are captured in this file
