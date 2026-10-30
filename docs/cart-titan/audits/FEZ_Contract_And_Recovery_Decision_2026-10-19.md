# FEZ contract and recovery decision — 19 October 2026

## Evidence and decision

The official [create contract](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/create) distinguishes client `uniqueID` from optional partner `waybillNumber` and returns provider order numbers. It does not establish duplicate/concurrent-create behavior, a reliable negative lookup after a timeout, or a minimum permitted declared value. The published [waybill lookup](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/search-via-waybill-number) cannot be treated as a lookup by `uniqueID`: the live read-only autopsy returned 404 for known-created order 542823 while [lookup by FEZ reference](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/get) found 28HA12102646.

Consequently this release uses the approved manual-unknown fallback: a create timeout, interruption, malformed response, provider error or missing reference is never automatically resent. An expired executor claim also becomes unknown. Authentication/prerequisite failures before create are blocked and can be checked again on a deliberate later trigger. A provider reference always suppresses another create, including after a later delivery failure.

Recovery uses a staff-supplied existing FEZ reference and a read-only provider lookup. The provider must return that exact reference and identify the exact Cart order through `uniqueID` or the existing `Cart Titan order …` marker. A customer name/phone match alone cannot link a parcel. The action records who reviewed it and why; it does not advance QC, deposit, delivery or collection. Missing evidence remains unresolved. It does not create a replacement parcel.

No new real FEZ parcel was created for this investigation. A usable isolated FEZ sandbox account has not been established. Free merchandise therefore remains blocked from real automated FEZ booking until declared-value acceptance is verified; its commercial approval and printing are separate. A value is never fabricated.

Webhook configuration/registration is not inferred from absent events. Existing `Delivered` normalization is retained, not newly asserted as proof of locker collection. The 19 October read-only audit confirmed webhook secrets are configured in production and staging. No events attributed to `fez_webhook` were found; provider registration/delivery and deposit-versus-collection semantics remain unverified. No speculative registration or polling job was added.

## Implementation and operational scope

The existing ProviderOrderSubmission is the ledger for QC, Woo completion and manual submission. Two nullable execution fields protect claims and acknowledgements. There is one bounded FEZ executor process using the API release image with 256 MiB limit and heartbeat. No new queue table, generic event framework or Ymir sender exists. Order and claim locks are released before HTTP; current payment, holds and payload are rechecked after authentication.

Staging worker execution is explicitly disabled because its existing FEZ credentials point to the real provider. Provider behavior is verified using isolated mocked transport and PostgreSQL concurrency tests. Production enables only new committed pending work. Migration quarantines historical pending rows without a reference instead of replaying them; confirmed references and other providers are preserved.

Rollback: stop the FEZ worker/disable its deployment gate while retaining the API safeguard and ledger. Do not roll back to the previous inline FEZ sender over pending/unknown records. Ship a reviewed forward correction through the normal staging/production pipeline. The migration downgrade deliberately retains evidence.

## Historical parcels

542823 has a verified FEZ reference and must not be recreated. User reported on 19 October that the remaining historical parcels were probably handled. Exact mapping for 541673 and candidate reference TP8R12102651/541399 is still unconfirmed, so this release performs no retrospective booking or speculative linkage. These are operational evidence items, not reasons to block the software safety fixes.
