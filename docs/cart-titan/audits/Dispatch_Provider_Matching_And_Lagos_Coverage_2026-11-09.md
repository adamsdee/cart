# Optional provider matching and Lagos coverage correction

9 November 2026. Local implementation only; not deployed and no live orders changed.

## Result

Ready delivery orders show all active, approved, complete delivery providers with their required integrations configured. Service and coverage matches can optionally narrow the picker; they no longer reject manual delivery assignment or reblock the provider at handover. The existing permissions, order holds/readiness, duplicate-assignment protection, provider approval/completeness, required fulfilment methods, integration requirements and pickup workflow remain enforced.

The Logistics assignment form defaults “Matching providers only” off. For multiple orders, a matching provider must match every selected order. Toggling the filter resets the selected provider so a hidden choice cannot be submitted accidentally.

## Smallest complete change and reuse

The existing provider_supports_assignment function remains authoritative across options, single assignment, bulk eligibility/execution and handover. Its optional matching_only parameter controls only delivery service/coverage matching; pickup capabilities retain mandatory checks. Existing API response shapes gain a matches_order boolean. No new approval flow, settings framework, job service or database schema is introduced. External courier booking integrations retain their own contracts.

The duplicated incorrect interstate fallback in checkout quotes, ingestion, manual delivery mapping and the existing backfill now shares delivery_geography.delivery_coverage_code. Pricing groups dual_option/extreme_only are preserved as pricing groups. Known Lagos area codes resolve to their operational Mainland or Island/Lekki lane. Actual state is considered before correcting stale interstate ingestion metadata; a partial source update reuses the saved area without overwriting an existing state merely because that area was omitted. Unknown Lagos areas remain unresolved rather than being assigned a guessed side or Interstate.

## Existing-order repair

The existing CLI supports --repair-lagos; it remains dry-run unless --apply is supplied. It repairs confirmed Lagos/interstate contradictions only on pre-dispatch delivery orders with an active, unambiguous area mapping and no conflicting shipping state. Rows are locked through the transaction. It changes coverage only; existing prices, service, assignments and fulfilment history are preserved. Delivered, dispatched, cancelled and pickup records are excluded. Repeating a completed repair makes no further changes.

No repair has been applied to staging or production. At release, first run the native CLI dry-run against the actual target database, review unresolved/conflicting cases, then apply and read back the affected records. Do not use a cached planning preview as the live repair population.

## Verification

- The new exact-combination provider test fails against unchanged accepted source (zero options) and passes on this implementation for both native single and bulk assignment through handover.
- Final affected-path API suite:203 passed,1 skipped (optional PostgreSQL concurrency dependency). Later final geography/ingestion/backfill rerun:57 passed.
- Web suite:190 passed; final control rerun:15 passed. TypeScript and production build pass. Browser screenshots inspected at desktop and mobile sizes; new controls readable, no horizontal overflow or page errors. Browser used synthetic local API data and made no real assignment.
- Broad API run:763 passed,44 skipped,one old assertion expecting the incorrect Lagos/interstate behaviour failed, and two existing Redis-dependent setup checks errored. The incorrect assertion was corrected and its native ingestion/replay path subsequently passes. Both Redis setup errors reproduce on unchanged source because no disposable CT_TEST_REDIS_URL is configured; full cache-process verification remains unavailable here. No test was weakened/skipped to conceal this limitation.
- Cached 8 November ready-queue planning preview maps99 contradictory rows to Island and172 to Mainland;one Ologolo row lacks enough area-master evidence in that cached rules snapshot. This is not a live database dry-run or a completed271-order repair.

Detailed logs and local screenshots: /Users/kamsi/Downloads/odoo1/outputs/cart_provider_matching_20261109/README.md.
