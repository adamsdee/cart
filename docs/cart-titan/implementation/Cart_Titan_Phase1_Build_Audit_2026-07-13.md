# Cart Titan Phase 1 Build Audit

Date: `2026-07-13`

## Scope Completed

- Implemented `cart-titan-api` Phase 1 persistence with SQLAlchemy models for auth, queues, fulfillment operations, provider assignments, print batches, QC checks, payment snapshots, and resolution cases.
- Added Alembic migration scaffold and `cart-titan-migrate` CLI.
- Added role-based API surface for auth, overview, order queues, delivery queues, order detail, timeline, print batches, QC, provider assignment, handover, provider updates, actual delivery cost, payment snapshots, resolution approvals, and resolution effects.
- Added Ymir-normalized order ingest endpoint at `POST /ingest/ymir/orders`.
- Rebuilt `cart-titan-web` as a Dub-style operational UI: login, sidebar navigation, queue rail, search, table states, order detail drawer, batch print, QC, dispatch, and finance/resolution actions.

## Assumptions Locked During Autonomous Build

- Cart Titan receives normalized order payloads from Ymir; it does not scrape Woo/Shopify directly in Phase 1.
- Ymir remains the integration owner for channel normalization, Odoo sale-order creation, retry safety, and channel-facing sync.
- Cart Titan owns internal operational workflow after an order becomes actionable.
- Payment evidence can be recorded from Ymir/Woo/Paystack relay data or by finance-visible back-office action.
- Refund execution is recorded as a traceable effect first; direct Paystack refund automation remains a later adapter decision.
- Provider assignment starts with manual/provider-linked style flows, especially Fez-style delivery updates.
- Replacement/exchange schema support is present, but a full dedicated exchange item UI is a follow-up beyond the first usable operator lane.

## Performance And Reliability Posture

- Queue APIs return bucket counts and bounded rows with `limit` / `offset`.
- Repository loading batches related rows for queue contexts to avoid row-by-row detail queries.
- Ingest is idempotent by `storefront_code + external_order_ref`.
- Print batching records explicit batch/item links, not a simple boolean.
- Resolution approval and execution are separate records so finance-sensitive actions are audit-friendly.
- In-memory SQLite tests use a static pool only in test-style URLs; production DB behavior is unchanged.

## Test Evidence

- `cart-titan-api`: `python3 -m pytest -q`
  - result: `16 passed`
- `cart-titan-api`: temporary DB migration proof
  - command: `CART_TITAN_DATABASE_URL=sqlite:///tmp.db python3 -m app.cli.migrate`
  - result: Alembic upgraded to `20260713_0001`
- `cart-titan-web`: `pnpm build`
  - result: Vite production build completed successfully

## Live Deployment Evidence

- Cart Titan deployed as its own live stack on `internal-tools-app-01`
  - `cart-titan-postgres`
  - `cart-titan-api`
  - `cart-titan-web`
- Cart Titan API health
  - `http://127.0.0.1:18100/health -> {"status":"ok"}`
- Cart Titan private-network ingest health
  - `http://10.20.0.6:18100/health -> {"status":"ok"}`
- Cart Titan auth bootstrap
  - seeded `admin@buybetter.ng`
  - role `head_ops`
  - live login verified against `POST /auth/login`
- Ymir prod and staging were updated with:
  - `MIDDLEWARE_CART_TITAN_INGEST_URL=http://10.20.0.6:18100/ingest/ymir/orders`
  - `MIDDLEWARE_CART_TITAN_INGEST_SECRET=<live secret>`
  - `MIDDLEWARE_CART_TITAN_INGEST_TIMEOUT_SECONDS=10`

## Live Real-Data Proof

- real Woo order pulled through Ymir's live Woo credentials:
  - order `324065`
- Ymir prod normalized that Woo order and relayed it into Cart Titan using the live relay seam.
- Cart Titan Postgres persisted:
  - `external_order_ref=324065`
  - `storefront_code=woocommerce`
  - `channel_code=WOO_ECOM`
  - `current_status=needs_printing`
  - `customer_name_snapshot=Olaitan Aboyade`
  - `checkout_delivery_charge_amount=2500.00`
- Cart Titan line items persisted:
  - SKU `61132`, quantity `1`, unit price `15200.00`
  - SKU `303160228551`, quantity `1`, unit price `14000.00`

## E2E Coverage

The explicit Phase 1 E2E test starts at Cart Titan's Ymir ingest boundary and proves:

- normalized Woo/Ymir order payload creates an operational order packet
- print batch moves order to packing
- packed order moves to QC
- QC can mark the order ready
- dispatch assigns provider
- dispatch records handover
- provider/tracker update marks delivered
- finance records verified Paystack-style payment evidence
- processor opens cancellation/refund case
- finance approves refund-required case
- finance records refund execution effect
- order moves to closed

## Known Remaining Integration Work

- Connect Cart Titan actual-delivery-cost capture to Ymir's Odoo update seam.
- Connect resolution execution effects to Ymir reversal/refund bridge when that bridge is ready.
- Add deeper provider-route eligibility rules if multiple providers/routes become active.
- Build the dedicated replacement/exchange item UI if exchanges become part of the first operator rollout.
- Replace local token storage with the eventual production auth/session standard when deployment is hardened.
- Add the public DNS record for `orders.buybetter.ng -> 91.98.195.7`.
- Add the public DNS record for `orders-staging.buybetter.ng -> 167.233.146.52`.
