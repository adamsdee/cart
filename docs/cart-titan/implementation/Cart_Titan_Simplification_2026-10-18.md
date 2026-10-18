# Cart simplification execution record

The purpose is to remove unnecessary work and misleading controls while preserving checkout charges, order identity, payment/QC/permission checks, carrier acceptance and financial ownership. This follows the 16 October complexity and blast-radius audits in the shared workspace.

## Release rules

- Start from current `main` and check running revisions before every batch. Production began at `4c767076a143ec09c2cadb5644d671f1f6c4448a`.
- Preserve existing test files unchanged. Add coverage in new files. Any necessary edit to an existing test requires stopping and explaining the exact change to the user first. Do not weaken assertions, skip checks or bypass failed checks.
- Run the full API suite with disposable PostgreSQL, the full frontend suite, TypeScript/build, and affected failure/compatibility checks. Update deployment checks when the changed behaviour needs live verification.
- Deploy with committed code and normal GitHub workflows. Validate staging before merging the production PR. No direct production code edits, bulk replays, test customer messages or carrier bookings.
- Existing staging is a separate, unmerged Zoho pilot (`ddf8d29`). Preserve it on a staging integration branch: merge each reviewed Cart candidate there, run its complete suite and normal staging deployment, then promote only the Cart candidate to `main`. The staging tree includes additional pilot authentication code; compare the actual Cart delta and changed file contents explicitly. Keep Zoho outside production cleanup releases. Its migration and session behavior must remain intact on staging.
- Compare health, quote options/amounts and affected staff endpoints after release. Check source revision and existing-test preservation before promotion. Record evidence and restore the previous compatible artifact if a release fails its checks; never use a database rollback to erase new orders.

## Batches

| Batch | Audit item | Operational purpose | Status |
|---|---|---|---|
| 1 | Baseline | Reconcile `main` with the latest live fixes | Complete: PR #3, `4c76707`, full checks and live verification passed |
| 2 | 3 | Clearly distinguish integration directory records from live controls | In progress |
| 3 | 1 | Prevent serving processes retaining stale delivery configuration | Pending |
| 4 | 2 | Consolidate pricing calculation with unchanged outputs; make interstate rates explicit data separately | Pending |
| 5 | 5 | Remove repeated initialization/query work from quotes while preserving fresh-install behavior | Pending |
| 6 | 6 | Extract cohesive workflow decisions and prove queue/action parity | Pending |
| 7 | 4 | Separate saved staff decisions from external work, with one durable booking/notification owner | Pending dependency/retry design check |
| 8 | 8 | Reduce duplicated browser requests and remove proven unused styles separately | Pending; coordinate with staged authentication work |
| 9 | 7 | Document active controls and explicitly defer unnecessary table removal | Pending documentation |

Lower-priority structural changes must earn their complexity reduction. If the evidence supports retaining an existing safeguard or deferring physical schema deletion, record the reason and remaining work rather than calling unimplemented work complete.

## Batch 2: integration directory clarity

Scope: settings-screen labels and explanatory text, with new frontend coverage. The directory's saved status and recorded check time are administrative information. Saving or approving that record does not test a connection, change credentials, or enable/disable provider execution.

Blast radius: staff interpretation of the integrations directory and drawer. API payloads, mutation endpoints, approvals, provider configuration, quotes, Woo and Odoo remain compatible. Shared web deployment still requires login, navigation and build checks.

Verification: new tests will check the distinction is visible in the directory and drawer and that merely opening it performs no mutating request. Existing test files will remain unchanged. The full suites and build run before staging and production promotion.

Recovery: restore the preceding compatible web/API release through the normal workflow. There is no data migration or configuration change in this batch.
