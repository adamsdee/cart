# Checkout fulfillment recovery — 19 October 2026

A carrier's “terminal pickup” label could override the customer's saved delivery selection and classify the order as Lekki store pickup. Woo 0.1.30 introduced this behavior by carrying an old repository fallback into the then-current live package; 0.1.32 still contained it. Order 543285 also exposed two pre-existing Cart ingest weaknesses: obsolete pickup fields survived explicit delivery corrections, and a contradictory incoming route could overwrite the correction.

## Targeted change

Woo 0.1.33 reads the saved checkout mode, falling back to the saved quote when metadata is absent. Shipping titles recover only recognized legacy BuyBetter store/locker locations when there is no saved mode. A generic carrier “pickup” title never selects Lekki. Conflicting saved modes or a delivery choice accompanied by an explicit local-store shipping line require review.

Cart validates incoming mode, saved quote mode, recognized route and fulfillment method before mutating an existing order. Contradictory full envelopes return the existing validation response (HTTP 422). A new order explicitly flagged by the adapter for fulfillment review retains the existing non-actionable review queue behavior; an unflagged contradictory new envelope is rejected. Correct delivery updates clear obsolete pickup code/label. Explicitly empty optional address line 2/postcode clears those values; omitted fields in partial updates preserve existing values.

This is consistency validation, not a general timestamp/version system. Old envelopes without a saved mode or quote remain compatible. We do not claim to reject every stale payload or identify the exact historical request that overwrote 543285.

## Blast radius and retained behavior

Only Woo fulfillment serialization, Cart ingest validation/field merge, the plugin version, new regression files and an additional deployed-image check change. No database migration, payment calculation, inventory update, Odoo change, shipping-rate change, FEZ booking rewrite or notification rewrite is included.

FEZ Apo/Maitama recovery and conflict detection, legitimate Lekki/Surulere pickup, checkout price guards, free-goods evidence, real item serialization, durable booking/unknown-outcome safeguards and workflow progress remain covered by the unchanged existing tests. This release does not itself replay old orders or repair historical data.

## Regression proof

New files:
- `cart-titan-woo-plugin/tests/fulfillment-choice-precedence-test.php`: actual ingest payloads for carrier labels, saved mode/quote precedence, known legacy pickup, FEZ lockers, conflicting choices and preserved commercial facts.
- `cart-titan-api/tests/test_fulfillment_choice_recovery.py`: repeated corrections and contradictory replays through paid/completed/normalized contexts, new-order rejection, explicit empty versus omitted fields, preserved Ready/QC/payment/items/provider state, no notifications or bookings, and HTTP rejection/retry behavior.
- `deploy/hetzner/scripts/verify_fulfillment_runtime.py`: deployed image verification using only an in-memory database and blocked network. Added to the existing shared staging/production healthcheck.

All baseline test files and assertions remain unchanged. Before the implementation, the new PHP script reported 13 failures and seven of the initial eight API cases failed. The targeted implementation made those tests pass. Additional tests strengthen the boundary without relaxing any baseline assertions.

A final compatibility test reproduced the previous behavior for a new FEZ order explicitly flagged for mapping review: it must stay visible and non-actionable in `needs_reconciliation`. The initial strict validator rejected it outright. Restricted the exception to creation of explicitly flagged review orders and added a paired test proving that a flagged contradictory replay still cannot mutate an existing Ready order. There are 17 new API cases in the final candidate.

The existing Woo release gate already discovers every `*-test.php`; API CI already discovers every `test_*.py`. PR, staging and production workflows therefore run this coverage automatically. The added runtime check tests the running API image after deployment.

The candidate was also compared against 6,559 sanitized current Woo records using the actual PHP fulfillment method. Only 718 classifications changed: 715 carrier terminal-pickup orders now map to delivery, and three known contradictory checkout records require review. The 715 include 681 structured ABC orders and 34 legacy ABC orders without a saved mode; this is replay exposure, not 715 currently broken Cart records. All other classifications, including genuine store and FEZ locker orders, are unchanged. A separate 20-case controlled matrix passes.

## Release and operational follow-up

Start: current main `c0ff3efdac579a08bc705740dbe4410806eb2e7e`. Test-first commit: `768bd2f`.

Required release evidence: full PR suites with PostgreSQL/Redis, staging deployment and runtime checks, normal main promotion and production checks, full Woo 0.1.33 package hash verification and native Woo fixtures. No live-file patching.

After deployment, any operational repair must freshly re-read the 27 previously confirmed ABC candidates, preserve status/cancellation, prices, items, payment, provider references and existing QC/handover history, and record a mapping-only audit event. Do not bulk replay completed orders. Keep the 222 historical disagreements, three conflicting checkout records, 101 metadata-limited records and 11 financial discrepancies outside automatic repair.

Local evidence: `outputs/cart-fulfillment-repair-20261019/`. The separate read-only incident-depth report remains the source for the candidate population and historical attribution.

## Deployment namespace correction

The repository was transferred to `Buybetterltd` while the deployment workflows and runtime fallback image names still referred to `ghcr.io/adminbuybetter`. Staging run `39285192921` passed its API/web/Woo test jobs, then failed publishing the API image: `permission_denied: The requested installation does not exist`.

Updated the staging and production image tags, their expected-image checks, and the runtime compose fallback names to `ghcr.io/buybetterltd/cart-titan-{api,web}`. Existing image tag/SHA checks, full suites, worker settings and deployment sequence remain intact. This changes the registry destination for this repository; it does not change application behavior or other systems. Re-run staging on the new commit before production. No privileged token workaround or direct live patch is used.

GitHub also reported an Actions/Pages/Webhooks incident starting at 15:49 UTC on 19 October. Its API reports remain queued after runner jobs finish; preserve direct runner evidence and do not mistake the stale status for test execution failure. https://www.githubstatus.com/incidents/8tzbpcnl75jp
