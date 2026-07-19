# Cart Titan API

Separate backend application boundary for Cart Titan Phase 1.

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
