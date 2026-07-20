# Cart Titan Logistics Dispatch And Provider Update Checklist

Date opened: `Sunday, July 19, 2026`
Owner: `Codex`
Scope: make the post-QC logistics flow usable from the Cart Titan UI without touching WooCommerce, while preserving the existing provider approval and role model.

## Locked Goal

Implement and verify the following:

- keep WooCommerce untouched for this slice
- treat `Cart Titan` as the operational surface after an order reaches `ready`
- allow only `ready` orders to enter provider assignment
- expose approved and compatible provider choices in the UI instead of hardcoded demo buttons
- keep assignment gated by provider approval and fulfillment-method compatibility
- let logistics record handover from the UI
- let in-flight delivery users record:
  - delivered
  - issue / exception
  - final actual delivery cost
- ensure delivered orders land in the `completed` delivery bucket automatically
- keep the experience inside the established drawer and Dub-style patterns

## Locked Decisions

- provider assignment begins only after QC moves the order to `ready`
- assignment choices should come from a delivery-specific endpoint, not from the admin settings directory
- only approved and assignment-compatible providers should be shown
- `delivery_exception` is the operational “issue reported” state
- final provider cost can be recorded as part of the delivery update flow
- this slice remains internal-ops first; no external provider portal is introduced yet

## Assumption Log

1. `Sunday, July 19, 2026`
   - the backend already contains the main delivery-state machine skeleton:
     - `ready`
     - `in_progress`
     - `delivery_exception`
     - `delivered`
   - Rationale:
     - this means the missing work is productization and operator usability, not inventing a brand-new workflow
   - Verification:
     - confirmed in `cart-titan-api/app/services/operations.py`
     - confirmed in `cart-titan-api/tests/test_api_workflow.py`

2. `Sunday, July 19, 2026`
   - the frontend logistics drawer was still a hardcoded demo:
     - `Assign Fez`
     - fixed handover payload
     - fixed delivered / exception payloads
   - Rationale:
     - this had to be removed so operators are not forced into one fake provider path
   - Verification:
     - confirmed in `cart-titan-web/src/main.js`

3. `Sunday, July 19, 2026`
   - provider approval and compatibility rules already existed in backend assignment logic
   - Rationale:
     - the correct next step was to surface those rules in a clean endpoint rather than bypass them in frontend code
   - Verification:
     - confirmed in `cart-titan-api/app/services/provider_directory.py`
     - confirmed in `cart-titan-api/app/services/operations.py`

## Run Log

### Run 001

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - inspect existing delivery assignment, handover, and provider-status seams before changing UI or contracts
- Actions:
  - inspected:
    - `cart-titan-api/app/services/operations.py`
    - `cart-titan-api/app/api/routes/deliveries.py`
    - `cart-titan-api/app/domain/rbac.py`
    - `cart-titan-web/src/main.js`
    - `docs/cart-titan/implementation/Cart_Titan_Order_Workflow_Operator_Flow_2026-07-19.md`
- Result:
  - success
- Notes:
  - backend flow existed
  - frontend flow was still hardcoded and not operator-safe

### Run 002

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - define the delivery-specific backend seam for provider selection and final-cost persistence
- Actions:
  - added delivery assignment option response models
  - added `GET /deliveries/{order_operation_id}/assignment-options`
  - added backend service logic to return only approved, compatible providers
  - updated provider status update handling so `actual_delivery_cost_amount` also updates the assignment record when supplied
- Result:
  - success
- Notes:
  - this keeps logistics out of admin settings while preserving approval rules

### Run 003

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - lock the backend behavior with tests before frontend wiring
- Actions:
  - extended `test_api_workflow.py` to verify:
    - assignment options only return the valid provider for the seeded ready order
    - delivered status updates can also persist the final assignment cost
  - ran:
    - `source .venv/bin/activate && pytest tests/test_api_workflow.py`
- Result:
  - success
- Verification:
  - `20 passed`

### Run 004

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - replace the logistics demo buttons with real operator forms in the drawer
- Actions:
  - added drawer state for delivery assignment options
  - loaded assignment options alongside ready-order detail
  - replaced hardcoded actions with:
    - provider assignment form
    - handover form
    - in-flight delivery update form
  - kept the role split intact:
    - coordinator sees assignment and handover
    - tracker sees in-flight updates and final cost
    - lead can do both through permission combination
- Result:
  - success
- Notes:
  - no WooCommerce mutation or code dependency was introduced

### Run 005

- Date:
  - `Sunday, July 19, 2026`
- Goal:
  - ensure the new logistics workspace still matches the established UI language
- Actions:
  - added missing CSS hooks for:
    - stacked inline logistics panel
    - chip row
    - form action span
  - built frontend with:
    - `pnpm build`
- Result:
  - success
- Verification:
  - `vite build` succeeded

### Run 006

- Date:
  - `Monday, July 20, 2026`
- Goal:
  - deploy the logistics dispatch slice to staging and prove the live read paths without mutating the existing sample Woo-backed order
- Actions:
  - pushed commit `cff10c6` to `origin/staging`
  - pulled `origin/staging` on `ymir-staging-app-01` under:
    - `/srv/cart-titan-staging`
  - rebuilt the staging stack with:
    - `docker compose --env-file deploy/hetzner/stack.env -f deploy/hetzner/docker-compose.cart-titan.yml up -d --build`
  - ran the new Alembic migration:
    - `20260719_0009_order_operation_service_level`
  - seeded one staging-only provider and one staging-only order to make the dispatch lane testable without touching WooCommerce:
    - provider:
      - `staging_fez`
    - order:
      - `STG-LOG-001`
  - advanced the staging-only order through:
    - `needs_printing`
    - `ready_to_pack`
    - `picked`
    - `ready`
- Result:
  - success
- Verification:
  - `GET /api/orders?bucket=ready` returned `STG-LOG-001`
  - `GET /api/deliveries/{order_id}/assignment-options` returned `staging_fez`
  - `GET /api/orders/{order_id}/timeline` showed:
    - `slip_printed`
    - `order_picked`
    - `qc_passed`
  - `POST /api/orders/packing-slips/pdf` returned:
    - `200 OK`
    - `content-type: application/pdf`
    - `x-cart-titan-packing-slip-count: 1`
    - `x-cart-titan-packing-slip-generation-ms`
- Notes:
  - the existing staging sample order `324065` was left untouched
  - the staging-only dispatch demo order exists specifically so the user can open a `ready` drawer immediately and test assignment / handover / delivery updates

## Outcome

The logistics drawer now supports a usable internal dispatch flow:

1. QC moves order to `ready`
2. logistics chooses an approved provider
3. logistics records handover
4. tracker or lead records delivered or issue
5. final provider cost is captured in the operational record
6. delivered work lands in `completed`

## Follow-Up Gaps

- no external provider portal exists yet
- no provider-specific slim auth surface exists yet
- no proof-of-delivery attachment UX has been added in this slice
- no Odoo writeback is implemented here; this slice only locks the operational Cart Titan path
