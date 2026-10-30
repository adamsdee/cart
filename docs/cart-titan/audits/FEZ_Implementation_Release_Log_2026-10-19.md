# FEZ implementation and release record — 19 October 2026

Status: all three software batches deployed and verified in staging/production; Woo 0.1.32 installed. External evidence limits are listed below.

## Delivered behavior

1. **Preserve Abuja locker selections.** One shared Woo resolver uses saved approved metadata, quote/option or exact Apo/Maitama labels. Conflicting or unknown destinations remain in review. Cart rejects relays that conflict with an existing FEZ destination. The existing Woo summary uses the same facts.
2. **Show the real booking outcome.** Woo and Cart distinguish pending, blocked, unknown, confirmed and unavailable. A provider API envelope saying `Success` is not parcel delivery. A missing reference never establishes booking success. The existing Cart detail offers authorized request and exact-reference verification actions.
3. **Save intent before contacting FEZ.** QC, Woo completion and manual submission reuse the existing provider ledger. Claims commit before HTTP; current holds and payment are rechecked. Timeout, lost response, interrupted claim, malformed response or missing reference becomes unknown without blind resubmission. Verified existing references prevent another create.
4. **Approve legitimate free goods with paid delivery.** Reuse the existing permission, reason, note and audit. Actual source shipping/fees/tax must explain the full paid total. Missing price/payment evidence, unpaid charges, invalid items and business holds remain blocked. An unchanged replay preserves approval and packing progress; material changes revoke approval. Printing/picking/QC reject stale approved facts. No merchandise price or payment state is invented.

The Woo relay also normalizes saved item-ID keys into a JSON list so Cart receives actual line items. Native Woo verification caught the key shape while checking the free-goods fixture.

## Release evidence

| Batch | Reviewed candidate / PR | Staging run | Production run | Result |
|---|---|---|---|---|
| Mapping + Woo status | `891108c` / [16](https://github.com/adminbuybetter/cart-titan/pull/16) | [39177525488](https://github.com/adminbuybetter/cart-titan/actions/runs/39177525488) | [39177990806](https://github.com/adminbuybetter/cart-titan/actions/runs/39177990806) | Released; Woo 0.1.31 installed |
| Durable booking + Cart status/recovery | `246ef5b` / [17](https://github.com/adminbuybetter/cart-titan/pull/17) | [39179074767](https://github.com/adminbuybetter/cart-titan/actions/runs/39179074767) | [39180756123](https://github.com/adminbuybetter/cart-titan/actions/runs/39180756123) | Released |
| Free goods + source charges | `66fd6de` / [18](https://github.com/adminbuybetter/cart-titan/pull/18) | [39181740871](https://github.com/adminbuybetter/cart-titan/actions/runs/39181740871) | [39199966994](https://github.com/adminbuybetter/cart-titan/actions/runs/39199966994) | Released; Woo 0.1.32 installed |

Final PR, staging and production verification: **467 API tests, 109 frontend tests and 16 Woo regression scripts passed**, plus frontend production build. PostgreSQL and Redis checks ran in CI without skips. Migrations were tested against isolated SQLite and PostgreSQL. Staging repeated the complete suites and checked the deployed image using in-memory fixtures with external network disabled.

Coverage includes approved/unknown/conflicting locker mapping, normal checkout controls, preserved source identity, commit/rollback, real PostgreSQL concurrency, no database lock during HTTP, timeout/crash/expired claim, stale acknowledgement, exact-reference recovery, paid/unpaid free goods, changed item/payment facts, unchanged replay and preserved workflow progress. Existing notification behavior and independent QC tests remain in the full suite.

Only the exact user-approved additions to two existing FEZ tests were applied: check saved pending intent/no outbound request, then drain the saved work before every original success assertion. Original assertions remain. All other regressions in these batches are new files or extensions of tests authored during this implementation. No application hotfix was made on a live server.

Woo packages are complete versioned ZIPs built from committed source. Native checks use WooCommerce 11.2.1/PHP 8.2.34 with unsaved order objects and external requests disabled. Both lockers and the ₦2,637.50 free-goods/charges fixture passed. Installation verifies runtime hashes and compares the same six existing orders' totals, shipping, currency and quote identifiers. Woo 0.1.32 is active: all 13 runtime file hashes match the committed package and all six existing-order snapshots remain unchanged. Package SHA-256: `1902c593f3dc59f843612a40d19f31a3f8e6772f1a74c53b37e2be1da30c2eda`.

## Runtime and compatibility

Final production API/web release: `12ac6923a5c448fb18eecd6775f83f04347b490e`; staged candidate: `66fd6de6c60fdfa4f8bc91c71465cc9cb3adf805`. Production post-deployment health, pricing/checkout regressions, FEZ uncertainty fixture and free-goods approval/replay/revocation fixture all passed.

Application source trees of staged candidates and merged release commits were compared; merge SHAs differ without application changes. API package remains `0.1.0`, API contract `cart-titan-2026-08-04.1`, OpenAPI 3.1, Woo REST `wc/v3` and Store API `wc/store/v1`. WordPress 7.1.3 and WooCommerce 11.2.1 were not upgraded. New response/payload fields are additive.

Migrations 0035/0036 add two execution fields to the existing submission ledger and two evidence fields to existing orders. No new queue or approval table, general provider framework or Ymir sender. One FEZ worker uses the same API image, a 256 MiB limit and heartbeat. Existing notification worker remains independent.

[Read-only runtime audit](https://github.com/adminbuybetter/cart-titan/actions/runs/39199927217) found both workers healthy, zero restarts/OOMs, correct release images and no expired FEZ claims. FEZ execution is enabled in production and disabled in staging because staging has real provider credentials. Production had 110 succeeded and 9 historical failed submissions; no automatic historical replay was performed.

Both environments have a configured callback secret. No `fez_webhook`-attributed events were found. Provider-side registration, delivery guarantees and the distinction between locker delivery and customer collection remain unverified; absent events do not prove a callback outage. No live callback registration was changed.

## Operational limits and historical parcels

Free goods can now pass the audited commercial approval/printing path, but **real FEZ submission for zero declared merchandise value remains blocked** until FEZ acceptance is verified. No fake value is substituted. Provider duplicate/negative-lookup guarantees are also unverified, so uncertain creates remain manual review. See the [contract decision](FEZ_Contract_And_Recovery_Decision_2026-10-19.md).

- **542823:** existing reference `28HA12102646` preserved; no recreation.
- **541673:** historical Cart row remains ordinary delivery/no reference. The user thinks the physical parcel was handled; exact current waybill evidence is still missing. The software fix does not rewrite or rebook history.
- **541399:** historical free-goods hold remains; candidate `TP8R12102651` is not linked without exact order proof. No speculative recovery.

No customer/staff/provider messages, real test bookings, Odoo application changes or Ymir application changes were made.

## Recovery and audit files

Stop FEZ worker claims if a release problem arises; retain ledger history and the API's uncertainty guard. Do not restore the old synchronous creator over pending/unknown work. Migrations retain evidence on downgrade; reviewed forward correction uses the normal pipelines. Woo rollback uses the preceding complete package.

Local evidence: `outputs/fez-implementation-20261019/` contains source-equivalence checks, build-info snapshots, CI summaries, package manifests/hashes, native runtime results and sanitized runtime audit JSON. The temporary local PostgreSQL test server was stopped. Temporary read-only verification branches are not merged into application main.
