# Cart simplification execution record

The purpose is to remove unnecessary work and misleading controls while preserving checkout charges, order identity, payment/QC/permission checks, carrier acceptance and financial ownership. This follows the 16 October complexity and blast-radius audits in the shared workspace.

## Release rules

- Start from current `main` and check running revisions before every batch. Production began at `4c767076a143ec09c2cadb5644d671f1f6c4448a`.
- Preserve existing test files unchanged. Add coverage in new files. Any necessary edit to an existing test requires stopping and explaining the exact change to the user first. Do not weaken assertions, skip checks or bypass failed checks.
- Run the full API suite with disposable PostgreSQL, the full frontend suite, TypeScript/build, and affected failure/compatibility checks. Update deployment checks when the changed behaviour needs live verification.
- Deploy with committed code and normal GitHub workflows. Validate staging before merging the production PR. No direct production code edits, bulk replays, test customer messages or carrier bookings.
- The initial staging-only Zoho pilot was subsequently superseded by the approved staff-access release on `main` (`db3970b`), with staging pilot enablement and production disablement controlled by environment. Every subsequent simplification candidate includes that release, its access-owner checks and migrations. Do not restore the older pilot tree or strip the new authentication behavior when promoting Cart changes.
- Compare health, quote options/amounts and affected staff endpoints after release. Check source revision and existing-test preservation before promotion. Record evidence and restore the previous compatible artifact if a release fails its checks; never use a database rollback to erase new orders.

## Batches

| Batch | Audit item | Operational purpose | Status |
|---|---|---|---|
| 1 | Baseline | Reconcile `main` with the latest live fixes | Complete: PR #3, `4c76707`, full checks and live verification passed |
| 2 | 3 | Clearly distinguish integration directory records from live controls | Complete: PR #5, `ceed5f4`; staging and production workflows passed |
| 3 | 1 | Prevent serving processes retaining stale delivery configuration | Released: PR #6, `eca9cdf`; 367 API/87 frontend tests and staging/live checks passed |
| 4 | 2 | Resolve prices and their references together; editable interstate rates separately | Released: provenance PR #9, `9972d31`; interstate PR #11, `baa9445`; staging/live and browser checks passed |
| 5 | 5 | Remove repeated initialization/query work from quotes while preserving fresh-install behavior | Released: PR #12, `5404cfb`; 394 API/89 frontend tests and staging/live checks passed |
| 6 | 6 | Consolidate workflow decisions when behavior needs to change | Explicitly deferred: no discrepancy reproduced that warrants a broad rewrite; existing workflow/concurrency protections retained |
| 7 | 4 | Save notification intent before Ymir acceptance | PR #14, `f91ceee`; 408 API/98 frontend tests and staging worker/browser checks passed; production and final browser/worker checks passed. FEZ remains contract-dependent |
| 8 | 8 | Reduce duplicated browser requests and remove proven unused styles | Released: PR #13, `b377921`; 394 API/94 frontend tests and staging/live checks passed, including the corrected pricing-category count |
| 9 | 7 | Document active controls and explicitly defer unnecessary table removal | Documented in Workflow_Control_Owners_2026-10-18.md; compatible tables retained |

Lower-priority structural changes must earn their complexity reduction. If the evidence supports retaining an existing safeguard or deferring physical schema deletion, record the reason and remaining work rather than calling unimplemented work complete.

## Batch 2: integration directory clarity

Scope: settings-screen labels and explanatory text, with new frontend coverage. The directory's saved status and recorded check time are administrative information. Saving or approving that record does not test a connection, change credentials, or enable/disable provider execution.

Blast radius: staff interpretation of the integrations directory and drawer. API payloads, mutation endpoints, approvals, provider configuration, quotes, Woo and Odoo remain compatible. Shared web deployment still requires login, navigation and build checks.

Verification: new tests will check the distinction is visible in the directory and drawer and that merely opening it performs no mutating request. Existing test files will remain unchanged. The full suites and build run before staging and production promotion.

Recovery: restore the preceding compatible web/API release through the normal workflow. There is no data migration or configuration change in this batch.

Validation evidence: 299 local API tests passed with PostgreSQL and no skips; 78 frontend tests and the production build passed. PR #5 checks and staging workflow [39157785608](https://github.com/adminbuybetter/cart-titan/actions/runs/39157785608) passed. Staging `6e72182` retained the Zoho pilot; the two changed application/test files exactly matched candidate `4dc61b7`. Authenticated desktop and mobile navigation showed the directory and drawer wording, with zero browser errors and zero mutating requests. All 42 pre-existing API/frontend test files were byte-identical to `4c76707`.

## Batch 3: configuration cache freshness

Operational guarantee: after a successful settings save, a subsequent Cart configuration read uses the new store generation, including another serving process and a restarted process. A request already in flight before that save may finish with its previous snapshot. Woo's separate display cache remains valid for up to its existing 15-minute quote lifetime; placement requests a fresh quote. This batch does not change prices, Woo code, existing orders, carrier costs or Odoo.

Changes:

- Remove the process-wide configuration cache when Redis is configured. Each read checks shared Redis; its expiry can no longer be hidden by an indefinitely retained process snapshot.
- Advance one generation key per store on save. A slow reader can finish filling only the old generation. Readers never create or replace the generation, avoiding a cold-start race with a writer.
- Invalidate all overlapping channel snapshots for the affected store, including channel-less diagnostics, without deleting another store whose code shares the same prefix.
- Without Redis, reuse a snapshot only within the same database transaction. New requests and transactions read current database state. This preserves existing repeat-read behavior without cross-request staleness.
- On Redis read/write-cache outage, quote reads fall back to the database with one-second Redis socket timeouts. If a settings write commits but invalidation fails, return an explicit 503 saying the setting was saved but refresh failed and to retry saving. Do not claim that an incompletely propagated save succeeded. Until retry or existing Redis TTL expiry, recovered Redis may still hold the old entry after such a failed save.
- Provide disposable Redis in all CI paths and PostgreSQL in PR checks as well as release checks. Add Woo's existing PHP checks and a new open-checkout revalidation check to predeployment gates. Test containers have no production data or credentials; PHP tests run with networking disabled.

New coverage in `test_storefront_cache_freshness.py` checks successful saves, overlapping channels, an in-flight old fill, outage/failure reporting, exact store scope, transaction reuse, two independent long-lived processes, process restart and real Redis expiry. Against the previous release, six of the eight new cases fail, including stale cross-process prices and expiry. Existing tests are not edited. The new Woo check proves that an unexpired cached selection still triggers a fresh placement quote, and that unavailable options or upstream failures produce checkout errors; it does not establish payment-total parity after a mid-checkout rate change, which remains a release gate for pricing changes.

Blast radius: Cart configuration reads and settings-save error reporting. No schema/API response-shape/option-code change, no provider submission or message sending. Redis adds one generation lookup per configuration read in exchange for removing stale process state. A Redis outage intentionally increases database reads. Existing deployed quote/queue checks still compare public checkout charges to stored rates after every release.

Recovery: deploy the previous compatible images through the normal workflow, which clears storefront cache entries. No database migration or price rollback is needed. Old cache generations are unreachable and expire at the existing Redis TTL; one small generation key remains per store.

Batch 3 local results: **307 API tests passed, no failures or skips**, including real PostgreSQL concurrency and disposable Redis across independent processes. All eight Woo PHP test scripts passed. All 49 pre-existing API, frontend and Woo test files remain byte-identical to baseline `4c76707`. Production batch 2 workflow [39158652015](https://github.com/adminbuybetter/cart-titan/actions/runs/39158652015) passed all test, build, deployment and live regression gates.

## Subsequent release evidence

The earlier local counts above describe the point at which those batches were first tested. Later releases include the approved staff-access work and new regression coverage. The [release record](Cart_Titan_Simplification_Release_Log_2026-10-18.md) distinguishes tested candidates, staging and live releases, and records source hashes and CI runs. It also records the two explicitly approved existing-test edits. No original assertion was removed or weakened.

Woo 0.1.30 was released from a versioned package after an isolated WordPress/Woo checkout proved that a changed price rejects the first placement without creating an order, then accepts a reviewed total. Six existing order totals and all installed runtime hashes were checked around the release. The existing birthday-picker browser error was observed before and after; it was not introduced by the plugin change.
