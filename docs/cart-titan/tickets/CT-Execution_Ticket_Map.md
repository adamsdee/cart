# Cart Titan Phase 1 Execution Ticket Map

Date: `2026-07-13`

This file expands the `8` parent Cart Titan tickets into execution tickets.

The parent tickets remain the tracer-bullet workstreams.
The child tickets are the implementation units.

## Parent To Child Map

### `CT-001` Reflect checkout delivery charge and actual delivery cost into Odoo

- `CT-001.1` Odoo delivery charge / actual cost fields
  - status: done live on `2026-07-09`
- `CT-001.2` Ymir order-create seam for checkout delivery charge
  - status: done and live-proved on staging for native `Woo` and native `Shopify` on `2026-07-12`
- `CT-001.3` Ymir late actual-delivery-cost update seam
  - status: Ymir adapter seam done; Cart Titan provider-cost capture API done; final outbound call from Cart Titan to Ymir/Odoo still pending deployment integration

### `CT-002` Cart Titan Phase 1 Schema And API Foundation

- `CT-002.0` Auth, role, and initial-user bootstrap
  - status: done; Phase 1 roles now include order processing, QC, logistics, finance, and head ops lanes
- `CT-002.1` Cart Titan DB schema and migrations
  - status: done; Alembic scaffold and migration CLI added
- `CT-002.2` Repository layer for queue/detail/timeline
  - status: done; queue contexts batch related rows to avoid N+1 detail loading
- `CT-002.3` Workflow services and route classification
  - status: done; orders and deliveries classify into work queues rather than raw status tabs
- `CT-002.4` Queue/detail/timeline API surface
  - status: done; queue APIs include search, limit, offset, bucket counts, detail, and timeline

### `CT-003` Cart Titan Frontend Queue And Detail Foundation

- `CT-003.1` `cart-titan-web` app shell and local run path
  - status: done; Vite shell rebuilt in the locked Dub-led visual language
- `CT-003.2` `Orders` queue-rail workspace and `Deliveries` page scaffold with mock states
  - status: done; queue-rail pages use real API data instead of mock states
- `CT-003.3` Order detail page scaffold with mock timeline
  - status: done; detail drawer shows real order, payment, item, and timeline data
- `CT-003.4` Real API wiring for `Orders` / `Deliveries` / detail
  - status: done; login/auth, queues, detail, batch print, QC, dispatch, and resolution actions are API-backed
- `CT-003.5` Cart Titan role-shaped order and logistics queues
- `CT-003.6` Cart Titan overdue SLA overlay for ops queues
- `CT-003.7` Cart Titan workspace-scoped overdue counters
- `CT-003.8` Cart Titan single active overdue and detail history

### `CT-004` Cart Titan QC Workflow

- `CT-004.1` QC backend state rules and actions
  - status: done; send-to-QC, pass QC, and return-for-rework are state-checked
- `CT-004.2` QC frontend actions and blocked-state UX
  - status: done; QC actions are role/status visible in the detail drawer

### `CT-005` Cart Titan Provider Assignment And Status Updates

- `CT-005.1` Provider config and route eligibility
  - status: partial; provider/route tables exist and provider assignment is enforced, deeper eligibility policy can still be expanded
- `CT-005.1.1` Provider master data and approval state
- `CT-005.1.2` Provider directory bootstrap and settings API
- `CT-005.1.3` Provider settings UI and maker-checker workflow
- `CT-005.1.4` Enforce approved-provider eligibility at assignment
- `CT-005.2` Provider assignment and reassignment history
  - status: done for first assignment history
- `CT-005.3` Provider status update ingestion
  - status: done; provider/manual updates map to in-progress, delivered, exception, and returned statuses
- `CT-005.4` Actual delivery cost capture and Odoo reflection hookup
  - status: capture done; Odoo reflection call remains a deployment integration follow-up
- `CT-005.5` Real logistics dispatch and provider update UX
  - status: deployed on staging on `Monday, July 20, 2026`; drawer flow now uses approved provider options, handover, delivered/issue updates, and final-cost capture
- `CT-005.6` Cart Titan provider capability split and eligibility enforcement
- `CT-005.7` Cart Titan post-ready fulfillment branching
- `CT-005.8` Cart Titan post-ready permission and notification gating
- `CT-005.9` Cart Titan delivery start and pickup collection actions

### `CT-006` Cart Titan Woo Checkout And Fulfillment Adapter

- `CT-006.1` Woo quote endpoint
- `CT-006.2` Woo plugin scaffold and settings
- `CT-006.3` Woo checkout UI and session state
- `CT-006.3.1` Quote expiry, session persistence, and pre-place-order revalidation
- `CT-006.3.4` Cart Titan fulfillment SLA vocabulary and overdue thresholds
- `CT-006.4` Woo order meta persistence
- `CT-006.4.1` Immutable normalized quote facts on Woo order meta
- `CT-006.5` Woo post-order ingest
  - status: Cart Titan Ymir-normalized order ingest seam done; direct Woo replacement remains future CT-006 work
- `CT-006.5.1` Persist canonical service level on post-order ingest
  - status: deployed on staging on `Monday, July 20, 2026`; plugin payload, API persistence, and packing-slip read path aligned
- `CT-006.6` TRR / UBY parity and legacy snippet retirement
- `CT-006.6.1` Remove alternate plugin-side pricing and enforce fail-closed checkout behavior
- `CT-006.7` Live rollout guardrails and observability
- `CT-006.7.1` Add tech-only Quote Audits diagnostics workspace

### `CT-007` Cart Titan Woo shrink and exit boundary

- `CT-007.1` Lock day-to-day ops out of Woo
- `CT-007.2` Move checkout decision logic into Cart Titan
- `CT-007.3` Keep channel normalization and retry safety in Ymir
- `CT-007.4` Retire Woo as an internal ops surface
- `CT-007.5` Lock the storefront shell end-state

### `CT-008` Cart Titan post-order resolutions

- `CT-008.1` Resolution case schema and history
  - status: done
- `CT-008.2` Cancellation and refund operator workflow
  - status: done for internal case intake, finance approval, and recorded refund effect
- `CT-008.3` Ymir reversal bridge for cancellation and refund
  - status: contract modeled through execution effects; outbound Ymir bridge remains integration follow-up
- `CT-008.4` Like-for-like replacement and redelivery lane
  - status: schema supports follow-on operation references; dedicated UI/action lane remains follow-up
- `CT-008.5` Controlled exchange lane
  - status: approval authority modeled; dedicated exchange item UI remains follow-up
- `CT-008.6` Payment verification and refund-target identity
  - status: done; payment snapshots record provider, transaction ref, verification status, and refund target context

### `CT-009` Cart Titan delivery rules merged admin and normalized model

- `CT-009.1` Normalize delivery rule storage and import TRR truth
- `CT-009.2` Build merged delivery rules read and write API
- `CT-009.3` Add delivery rules table and inline editing UI
- `CT-009.4` Add fallback and same-day policy controls
- `CT-009.5` Switch quote resolution to normalized delivery rules with parity proof
- `CT-009.6` Lock canonical `store_code` rule scope and remove duplicate operator rule selectors
- `CT-009.1.1` Create normalized delivery rule tables
- `CT-009.1.2` Import TRR snippet truth as seed parity data
- `CT-009.2.1` Build merged delivery rules read model
- `CT-009.2.2` Build merged delivery rules write facade
- `CT-009.2.3` Expose delivery rules admin API

### `CT-014` Cart Titan pickup readiness and location transfer

- `CT-014.1` Lock pickup readiness policy vocabulary and route config
  - status: planned; defines `immediate`, `arrival_required`, and `deposit_required`
- `CT-014.2` Persist selected pickup location as operational truth
  - status: planned; keeps the customer-selected pickup point stable from quote/order meta through ingest and detail
- `CT-014.3` Add pickup availability gate and location-arrival events
  - status: planned; keeps `ready` as QC-complete while adding pickup availability by policy
- `CT-014.4` Gate pickup notifications and collection by availability
  - status: planned; prevents Surulere pickup emails or collection before physical arrival
- `CT-014.5` Update pickup operations UI for transfer-required locations
  - status: planned; shows the correct next action for Lekki, Surulere, and locker pickup
- `CT-009.3.1` Add delivery rules page and table scaffold
- `CT-009.3.2` Add inline editing for merged delivery rule rows
- `CT-009.4.1` Add fallback rule controls
- `CT-009.4.2` Add same-day policy controls
- `CT-009.5.1` Run dual-read quote parity check against TRR truth
- `CT-009.5.2` Cut over quote resolution and add mismatch observability
- `CT-009.6.1` Lock canonical `store_code` vocabulary and rule scope
- `CT-009.6.2` Remove operator-facing channel/store duplication from settings

### `CT-010` Cart Titan finance review cross-order index

- `CT-010.1` Finance review route and cross-order table
- `CT-010.2` Finance sidebar slices and filter counts
- `CT-010.3` Shared finance detail entry from `Orders` and `Finance Review`
- `CT-010.4` Finance review actions and note flow
- `CT-010.4.1` Finance page batch selection and export
  - status: done in UI on `2026-07-15`; low-risk page-scoped finance selection and CSV export added
- `CT-010.4.2` Finance drawer sensitive actions
  - status: done in first slice on `2026-07-15`; finance note capture and drawer-level payment review added, while refund approval/effect reuse the existing drawer-only seams
- `CT-010.5` Cart Titan dispatch cost hints and manual choice guardrails

### `CT-011` Cart Titan serviceable location coverage and checkout vocabulary

- `CT-011.1` Add storefront areas endpoint and Woo city override
- `CT-011.2` Add reference geography ingest and LGA coverage mapping
- `CT-011.3` Add coverage settings page and frontend visibility
- `CT-011.4` Add zone fallback resolution
- `CT-011.5` Fix channel-scoped storefront cache and add coverage observability

### `CT-012` Cart Titan workspace boundary hardening

- status: ready

Child tickets:

- `CT-012.1` Lock final workspace visibility rule
- `CT-012.2` Harden workspace page gates and bucket visibility
- `CT-012.3` Add route-specific delivery-ready and dispatch messaging
- `CT-012.4` Harden export access boundary

### `CT-013` Cart Titan free delivery threshold enforcement

- status: implemented locally on `2026-08-07`; pending deployment and live cache invalidation
- [CT-013 Cart Titan free delivery threshold enforcement](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013-cart-titan-free-delivery-threshold-enforcement.md:1)
- [CT-013.1 Apply free delivery in storefront quote output](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.1-apply-free-delivery-in-storefront-quote-output.md:1)
- [CT-013.2 Harden Woo checkout revalidation and order meta](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.2-harden-woo-checkout-revalidation-and-order-meta.md:1)
- [CT-013.3 Add ingest audit for zero delivery charge anomalies](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-013.3-add-ingest-audit-for-zero-delivery-charge-anomalies.md:1)

### `CT-017` Cart Titan handover readiness and CS operating surface

- status: planned on `2026-08-22`; first implementation slice should start with commercial reconciliation holds
- [CT-017 Cart Titan handover readiness and CS operating surface](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017-cart-titan-handover-readiness-and-cs-operating-surface.md:1)
- [CT-017.1 Add commercial reconciliation hold for bad source-order shells](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.1-add-commercial-reconciliation-hold-for-bad-source-order-shells.md:1)
  - status: implemented locally on `2026-08-22`; bad shells now persist as `needs_reconciliation` with durable block reasons
- [CT-017.2 Add automatic source reconciliation from Woo through Ymir](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.2-add-automatic-source-reconciliation-from-woo-through-ymir.md:1)
- [CT-017.3 Add CS manual Reconcile from Woo action](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.3-add-cs-manual-reconcile-from-woo-action.md:1)
- [CT-017.4 Add Ops and Finance zero-value exception approval](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.4-add-ops-and-finance-zero-value-exception-approval.md:1)
- [CT-017.5 Add Woo to Cart Titan parity monitor](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.5-add-woo-to-cart-titan-parity-monitor.md:1)
  - status: implemented locally on `2026-08-22`; live diagnostics endpoint compares recent paid Woo orders against Cart Titan operations and auto-replays missing Cart Titan relay jobs by default
- [CT-017.6 Repair customer comms retry and replay bridge](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.6-repair-customer-comms-retry-and-replay-bridge.md:1)
- [CT-017.7 Add customer-service order summary surface](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-017.7-add-customer-service-order-summary-surface.md:1)

### `CT-018` Cart Titan operational handover hardening

- status: implemented locally on `2026-10-08`; packing-slip QR now targets protected Cart Titan order detail URLs and the existing PDF endpoint supports explicit Letter or Brother QL-1110NWB 4x6 output
- [Cart Titan Packing Slip QR And Thermal Label Wayfinder](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/roadmap/Cart_Titan_Packing_Slip_QR_And_Thermal_Label_Wayfinder_2026-10-07.md:1)
- [CT-018 Cart Titan operational handover hardening](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-018-cart-titan-operational-handover-hardening.md:1)
- [CT-018.7 Lock packing-slip QR order-detail contract](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-018.7-lock-packing-slip-qr-order-detail-contract.md:1)
- [CT-018.8 Generate protected order-detail QR URLs on packing slips](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-018.8-generate-protected-order-detail-qr-urls-on-packing-slips.md:1)
- [CT-018.9 Add Brother QL-1110NWB 4x6 packing-slip mode](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-018.9-add-brother-ql-1110nwb-4x6-packing-slip-mode.md:1)
- [CT-018.10 Prove QR scan auth and thermal print fit](/Users/kamsi/Downloads/odoo1/cart-titan/docs/cart-titan/tickets/CT-018.10-prove-qr-scan-auth-and-thermal-print-fit.md:1)

### `CT-019` Cart Titan settlement review workspace

- status: implemented locally on `2026-09-14`; Ymir APIs, Cart Titan Finance workspace, audited exception resolution, clean post-to-Odoo trigger, audit/report views, and Finance operating docs pass focused tests/builds
- [Cart Titan Settlement Review Workspace Wayfinder](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/roadmap/Cart_Titan_Settlement_Review_Workspace_Wayfinder_2026-09-13.md:1)
- [CT-019 Cart Titan settlement review workspace](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019-cart-titan-settlement-review-workspace.md:1)
- [CT-019.1 Add Ymir-backed settlement review read workspace](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019.1-add-ymir-backed-settlement-review-read-workspace.md:1)
  - status: implemented locally on `2026-09-13`; API bridge, Finance route, payout list, detail panel, exception drawer, RBAC, and regression tests pass locally
- [CT-019.2 Add audited settlement exception resolution actions](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019.2-add-audited-settlement-exception-resolution-actions.md:1)
  - status: implemented locally on `2026-09-13`; Finance can choose a resolution action, enter a required note, and Cart Titan relays it to Ymir for audited exception closure
- [CT-019.3 Add clean settlement close and post-to-Odoo action](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019.3-add-clean-settlement-close-and-post-to-odoo-action.md:1)
  - status: implemented locally on `2026-09-14`; clean settlements can trigger Ymir close-control/posting through Cart Titan, while open-exception settlements remain blocked
- [CT-019.4 Add settlement audit log and reports](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019.4-add-settlement-audit-log-and-reports.md:1)
  - status: implemented locally on `2026-09-14`; settlement detail shows audit history and the workspace has a provider/status report drawer from loaded Ymir data
- [CT-019.5 Add Finance operating docs and screenshots](/Users/kamsi/Downloads/odoo1/cart-titan-live-local/docs/cart-titan/tickets/CT-019.5-add-finance-operating-docs-and-screenshots.md:1)
  - status: implemented locally on `2026-09-14`; Docusaurus Finance docs now include a settlement review operating tutorial and build successfully, with production screenshots left for deployment verification

Important Phase 1 resolution posture:

- customer cancellation/exchange requests start outside the system and are opened internally by staff
- `order_processor` is the default intake role
- `order_processing_lead` gates simple pre-handover cancellation decisions
- `finance_lead` owns refund authority by default
- full physical returns/RMA is still outside the first slice

## Blocking Flow

Recommended execution order:

1. `CT-001.1`
2. `CT-001.2`
3. `CT-001.3`
4. `CT-002.0`
5. extend `CT-002.0` role bootstrap to include `order_processing_lead`, `finance_officer`, and `finance_lead`
6. `CT-002.1`
7. `CT-002.2`
8. `CT-002.3`
9. `CT-002.4`
10. lock finance-aware queue/API visibility alongside the base API shape
11. `CT-003.1`
12. `CT-003.2`
13. `CT-003.3`
14. `CT-003.4`
15. `CT-004.1`
16. `CT-004.2`
17. `CT-005.1`
18. `CT-005.2`
19. `CT-005.3`
20. `CT-005.4`
21. `CT-006.1`
22. `CT-006.2`
23. `CT-006.3`
24. `CT-006.4`
25. `CT-006.5`
26. `CT-006.6`
27. `CT-006.7`
28. `CT-007.1`
29. `CT-007.2`
30. `CT-007.3`
31. `CT-007.4`
32. `CT-007.5`
33. `CT-008.1`
34. `CT-008.2`
35. `CT-008.6`
36. `CT-008.3`
37. `CT-008.4`
38. `CT-008.5`
39. `CT-009`
40. `CT-009.1`
41. `CT-009.1.1`
42. `CT-009.1.2`
43. `CT-009.2`
44. `CT-009.2.1`
45. `CT-009.2.2`
46. `CT-009.2.3`
47. `CT-009.3`
48. `CT-009.3.1`
49. `CT-009.3.2`
50. `CT-009.4`
51. `CT-009.4.1`
52. `CT-009.4.2`
53. `CT-009.5`
54. `CT-009.5.1`
55. `CT-009.5.2`
56. `CT-010`
57. `CT-010.1`
58. `CT-010.2`
59. `CT-010.3`
60. `CT-010.4`
61. `CT-012`
62. `CT-012.1`
63. `CT-012.2`
64. `CT-012.3`
65. `CT-012.4`

## When You First Get A Localhost URL

You do **not** need to wait for live integration to see the frontend.

The first point where you should be able to open and test a local Cart Titan UI is:

- after `CT-003.1`

At that point you should have:

- a running `cart-titan-web`
- a localhost URL
- a real Dub-led app shell start point
- bootstrap-ready role/auth shape
- route scaffolding
- empty/loading/error states

The first point where the UI becomes meaningfully clickable for page review is:

- after `CT-003.2`
- and even better after `CT-003.3`

Important correction:

- the earlier fake Ymir-style mocked dashboard shell has been intentionally removed
- `CT-003` should now rebuild the frontend directly against the locked `Dub` style contract
- do not reintroduce a fake workflow shell that looks real before the IA and visual contract are honored
- `Orders` should prove the inbox/queue-rail model early, not a crowded status-tab table

Expected progression:

### After `CT-003.1`

You can test:

- Dub-led app shell
- route boot
- auth gate shape
- base layout
- empty/loading/error placeholders

### After `CT-003.2`

You can test:

- `Orders` page scaffold
- `Deliveries` page scaffold
- queue rail / queue mapping / copy / filters
- bulk-selection and `Print Selected` posture
- empty, loading, and controlled sample-state layouts aligned to the locked design language

### After `CT-003.3`

You can test:

- order detail scaffold
- timeline panel
- route / status / proof sections
- mock detail states

### After `CT-003.4`

You can test:

- real `Orders` data
- real `Deliveries` data
- real order detail data
- backend-driven queue buckets
- API-backed loading/error/blocked states

So the answer is:

- yes, before any live rollout
- and the first usable localhost checkpoint is `CT-003.1`

## Live Rollout Rule

No live rollout should happen before:

- `CT-002.4`
- `CT-003.4`
- `CT-004.2`
- `CT-005.4`
- `CT-006.7`
- `CT-008.3` if cancellation/refund handling is expected in the first real operator lane
- `CT-008.6` if finance-aware payment verification / settlement visibility is expected in that same lane

because before those are done, the system is still missing one or more of:

- real persistence
- real APIs
- operator UI
- QC gate
- provider/update seam
- actual delivery-cost reflection
- storefront adapter replacement and rollout guardrails
- safe operator-facing cancellation/refund execution if post-order corrections are in scope
- finance-visible payment evidence and refund-target identity if money-changing cases are in scope

## Queue-aware bulk workflow (CT-021)

[Parent ticket](CT-021-cart-titan-queue-aware-bulk-workflow.md) — implements normal queue progression with per-order eligibility, outcomes, and guarded retries.

### `CT-022` FEZ booking repair and reliability

- status: scope reviewed and tickets prepared on `2026-10-19`; implementation not started
- [Wayfinder](../roadmap/Cart_Titan_FEZ_Booking_Repair_And_Reliability_Wayfinder_2026-10-19.md)
- [Parent and six execution tickets](CT-022-fez-booking-repair-and-reliability.md)
- P0: reconcile existing parcels without duplicate booking.
- P1: approved locker mapping, free merchandise with paid shipping, and existing booking-status display.
- Start FEZ contract discovery alongside those repairs; gate durable uncertain-outcome recovery on the resulting evidence.
