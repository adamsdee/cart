# Regional delivery offers

Owner-approved design: [Cart Titan / Settings, 06E–06I](https://app.paper.design/file/01M6YFCA1QAYD19HEPG96MZCCT/p-7-0).

Implementation branch: `codex/delivery-offers-20261122`, based on production `31a36c43c4ec7400af6aa1bda00485f4baa7b6dd`. This is a local implementation; no staging/live deployment or real campaign configuration is included.

## Result

Settings → **Free delivery** keeps its existing navigation and now supports both free and percentage-discounted delivery. Each saved offer has a delivery area, minimum goods value, percentage, dates and On/Off status. Lagos and outside-Lagos offers coexist. A conflicting enabled offer for the same area/channel/window blocks Save instead of silently retiring another campaign.

The existing Cart policy, Settings drawer, save permissions, carrier quote builders, cache invalidation, native Woo shipping calculation and final payment checks remain the owners. No goods coupon, extra settings tab or separate promotion engine was introduced.

## Agreed campaign to configure after qualification and authorized release

| Field | Lagos | Outside Lagos |
|---|---|---|
| Delivery area | Lagos | Outside Lagos |
| Offer type | Free delivery | Percentage off delivery |
| Delivery discount | 100% | 30% |
| Minimum goods value | ₦100,000 | ₦150,000 |
| Starts, Lagos time | 23 November 2026, 00:00 | 23 November 2026, 00:00 |
| Ends, Lagos time | 1 December 2026, 00:00 | 1 December 2026, 00:00 |

The end is excluded, so the offer includes all eight days from Monday 23 through Monday 30 November. Normal delivery fees resume at midnight on 1 December. New campaigns initially default Off. Enabling them schedules the saved window; it does not require an agent to turn them on at midnight.

The owner approved the design's **goods value after product discounts**, excluding delivery and fees. The Woo caller supplies its native net merchandise total, excluding tax. Missing discounted-goods context fails closed for new offers; it is never substituted with the larger original subtotal. Store pickup and locker pickup are excluded. ABC terminal collection remains a delivery option and receives the delivery discount, alongside eligible FEZ/GIG quotes. Unknown/foreign destinations do not qualify.

## Safeguards and compatibility

- Carrier rate cards and carrier costs remain unchanged. The eligible customer charge is calculated once, rounded to kobo using decimal arithmetic, and carried into the normal shipping/payment path.
- The original charge, final charge, applied percentage, saving, policy identity and quote snapshot remain available in native order evidence. Existing order prices are not recalculated.
- Migration `20261122_0047` adds destination and percentage, plus explicit subtotal/end semantics. Existing policies default to Lagos/100%, their previous optional-subtotal fallback and inclusive end. Their original IDs, dates, thresholds and enabled state are not backfilled or rewritten.
- New policies require net goods context and use an exclusive end; editing an existing policy preserves its semantics and untouched timestamp precision.
- PostgreSQL policy writers acquire a transaction-scoped lock per store before checking overlap, including when no policy exists. Channel-wide policies overlap matching channel-specific policies. Same-area adjacent exclusive windows are allowed.
- A versioned cache key prevents older serialized policies from being mistaken for the expanded schema. Normal save invalidation remains authoritative.
- Quote expiry is capped at the next campaign transition. Woo still requests a fresh quote before order placement and rejects a changed shipping amount pending customer review.
- The Woo plugin is prepared as **0.1.42**. The backend alone cannot establish after-discount website behavior: qualify and release the matching plugin before enabling new offers.

## Verification and release limits

Focused tests cover both thresholds and adjacent values, all 36 non-Lagos state/FCT destinations, country/mode exclusions, absent discounted subtotal, start/end boundaries, repeated calculation, kobo rounding, independent regions, same-area overlap, edits/disable, native carrier quotes including configured GIG and generic ABC/FEZ fallback, quote expiry, legacy schema upgrade/downgrade preservation and native order-ingestion replay.

Frontend tests cover independent scheduled cards, exact save fields, original policy identity/dates, percentage validation, overlapping dates, failed-save retention and read-only access. The actual local application is separately exercised at desktop/mobile widths with synthetic API fixtures and no live business writes. Paper JSX/styles, not screenshot measurements, informed the implementation; global shell/styles and other Settings tabs are preserved.

Full check results and screenshots are retained in the central workspace under `outputs/cart_delivery_offer_design_20261122/`. Passing local tests does not establish staging/production deployment, actual provider/gateway behavior or connected Odoo/refund qualification. PostgreSQL lock/concurrent-writer behavior still needs native release-environment qualification; local policy tests use SQLite.

Final local evidence:

- 67 feature checks pass, including the added native ingestion/replay case and timezone serialization.
- The full backend run recorded 928 passes and 46 environment-dependent skips. Its two setup errors required a disposable Redis instance; all eight cache checks subsequently passed against isolated local Redis. Across the full run and bounded feature/cache follow-ups, 931 unique cases pass and 46 remain skipped. This is not a claim that the initial full command exited successfully.
- The final frontend run passes all 285 checks in 50 files with one worker and unchanged assertion timeouts. Earlier timing-failure logs and matched unchanged-source/feature comparisons are retained.
- All 25 native PHP scripts pass; the quote payload test explicitly checks the lower, post-product-discount goods amount.
- TypeScript and the production frontend build pass; the existing large-bundle advisory remains.
- Actual local desktop/mobile walkthroughs verify the two offers, correct fee example, contained drawer/footer, failed-save retention, overlap blocking and unchanged shell. Their API responses and writes are synthetic; there are no real customer or campaign writes.
- Exact-source comparisons separately verify unchanged shell/global styling, API client, settings permissions/repository, interstate rate owner and existing order ingestion.

Before a future authorized release, use the existing complete checks and staging qualification. Confirm matching Woo/Cart/Ymir/Odoo shipping/tax/payment amounts and native refund behavior, then configure/read back the two dated offers through normal Settings. Log each actual deployment separately after verification. To roll back, disable the new offers through Settings before returning to an older application; do not drop regional policy fields or silently reinterpret them as Lagos free delivery.
