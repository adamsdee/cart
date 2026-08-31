# Cart Titan Staging/Live Release Tracker - 2026-08-31

## Scope

Release the current Cart Titan changes without losing live behavior:

- Routed Cart Titan visual updates across overview, orders, logistics, productivity, and settings.
- Productivity KPI endpoint/page integration.
- Lagos-only free delivery threshold enforcement.
- Abuja FEZ locker pickup availability and Woo/Cart Titan ingestion behavior.
- Preserve staging storefront API routing.

## Branch/Environment Facts

- Local release base: `origin/main` at `cf965f4`.
- Latest successful production deploy observed: `cf965f4`.
- Latest staging branch observed: `origin/staging` at `54ba8d5`.
- Staging-only patch preserved here: `4f5e4b1`, direct `/api/v1/storefront/*` route in `Caddyfile.cart-titan-staging`.
- Production deploy workflow currently runs on push to `main`; `main` promotion must only happen after staging verification.

## Verification Checklist

- [x] Carry staging-only Caddy route into release branch.
- [x] Frontend route render tests pass.
- [x] Frontend production build passes.
- [x] API targeted productivity tests pass.
- [x] API storefront interstate/free-delivery regression tests pass.
- [x] Woo plugin contract tests pass where local PHP test runner is available.
- [x] Full API suite passes.
- [x] Full frontend test suite passes.
- [ ] Push release to `staging`.
- [ ] Staging deploy workflow completes successfully.
- [ ] Public staging health endpoint returns OK.
- [ ] Public staging web shell returns the app root.
- [ ] Staging smoke: login/auth works.
- [ ] Staging smoke: orders list and order detail still render.
- [ ] Staging smoke: logistics list and bulk selection render.
- [ ] Staging smoke: settings tabs/drawers render.
- [ ] Staging smoke: productivity page renders and uses API endpoints.
- [ ] Staging smoke: Lagos free delivery applies only above `120000`.
- [ ] Staging smoke: Abuja FEZ locker pickup is available at `2500`.
- [ ] Staging smoke: outside Lagos provider delivery options still appear.
- [ ] Promote exact staged SHA to `main` only after the staging checks above are clean.
- [ ] Production deploy workflow completes successfully.
- [ ] Public live health endpoint returns OK.
- [ ] Public live web shell returns the app root.

## Notes

- Do not overwrite staging from `main` without the storefront Caddy route.
- Do not treat `main` merge as harmless; the production workflow still has a push trigger.

## 2026-09-01 Follow-up

- [x] Disable UBY WooCommerce free delivery policy in production.
- [x] Disable UBY WooCommerce free delivery policy in staging.
- [x] Confirm both maintenance workflow runs wrote `is_enabled=false`.
- [x] Fix orders/logistics queue changes so search-param updates do not remount the whole route.
- [x] Add animated table refresh state for queue fetches.
- [x] Add frontend regression coverage for bucket switching.
- [x] Frontend route render tests pass.
- [x] Frontend production build passes.
- [x] Full frontend test suite passes.
