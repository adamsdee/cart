# FEZ repair implementation and release log — 19 October 2026

## Batch 1 — locker recovery and Woo booking visibility

Baseline: main `ba464aa886c226388ce96b34dc062e60c917a0be`; production API `f91ceeedd20fd08751420683816741fdda8d139c`; staging API `206e073c199f00d8260c114745abcede461865c3`. Their application source trees matched before implementation. Woo release moves from 0.1.30 to 0.1.31 through a complete versioned package.

Implementation: shared approved-locker resolver recovers Apo/Maitama from saved metadata, canonical quote option, or the exact approved shipping title. Conflicts and unknown locations are held visibly for review. Existing FEZ route/locker identity cannot be overwritten by an incomplete relay. The existing Woo summary uses the same resolver. Provider API envelope `Success` is excluded from carrier progress. Reference-less success is unknown, lookup outage is unavailable, and absent booking shows its hold or pending trigger.

Scope: Woo order relay/admin display and Cart ingest/status response only. Checkout prices, payment handlers, Odoo and Ymir are unchanged. No data migration, retrospective booking, or new provider request is triggered by installation. No existing test file was edited. Two new PHP files and one new API file cover recovery, saved-session loss, replay, ambiguous mapping, existing booking preservation and truthful status.

Verification in progress: the new Maitama test failed on the baseline before implementation. All 15 Woo test scripts and 15 targeted API tests pass locally. Full CI, staging, production and installed-package evidence will be appended before this batch is marked released.

## Remaining work

CT-022.3 approval, CT-022.4 Cart detail, CT-022.5 provider contract and CT-022.6 durable booking remain separate work. CT-022.1 historical parcel identity remains unresolved for 541673 and 541399; no speculative rebooking.

## Batch 2 — durable booking and exact-reference recovery

Implementation candidate: reuse the submission ledger; queue with QC/Woo transactions; claim/commit before HTTP; preserve the manual endpoint through the same executor; quarantine uncertainty without blind retries; verify a supplied existing reference against the exact order marker before linking. Cart detail shows the outcome and provides permission-controlled request/verification actions. No raw carrier collection codes are stored in new booking receipts.

User approved the exact two-test additions in `outputs/fez-implementation-20261019/proposed-existing-test-additions.patch`. Those additions were applied exactly: pending/no-HTTP checks and a committed-work drain before original assertions. All original assertions remain. Newly added tests from this implementation were extended for queued execution. Local validation: 40 targeted API tests including PostgreSQL concurrency/crash/migration checks; 103 web tests and production build. Full CI and deployed-image checks remain required.
