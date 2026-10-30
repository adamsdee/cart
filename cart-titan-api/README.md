# Cart Titan API

Separate backend application boundary for Cart Titan Phase 1.

## Full regression checks

Install `.[dev]`, then run `python -m pytest` from this directory. Set
`CT_TEST_POSTGRES_URL` to a disposable PostgreSQL 16 database and
`CT_TEST_REDIS_URL` to a disposable Redis 7 instance. The PostgreSQL checks
exercise competing order actions; Redis checks exercise independent serving
processes, cache expiry and restart. Do not use production services for tests.
PR, staging and production workflows provide both services and also run the
frontend suite/build and Woo plugin compatibility tests before deployment.

Current first slice:

- auth tables
- role and permission bootstrap
- initial internal-user bootstrap

## Delivery Rule Backfill

Use the existing workbook importer to backfill the normalized delivery-rule tables from a Woo pricing workbook.

Example:

```bash
cart-titan-import-delivery-rules /path/to/delivery_rules.xlsx --store-code uby --imported-by ops_backfill
```

Notes:

- `--store-code uby` forces every workbook row into the current canonical `UBY Woo` surface.
- This is the safe path when the workbook still carries legacy `trr` row labels but the target live surface is `uby`.
- Leave Shopify unseeded unless a real `buybetter_shopify` surface is being onboarded.

After import, verify the live shape with:

```bash
cart-titan-verify-storefront-rules --store-code uby --sample-area-code agungi --sample-area-code lekki_phase_1
```

This prints counts plus normalized quote outcomes for the sampled areas and unresolved-area fallback.
