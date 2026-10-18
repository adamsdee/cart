# Delivery quotes explain the rule that supplied the charge

## Operational change

A delivery quote previously selected its amount in the normalized resolver, then independently selected four explanatory rule references from the storefront snapshot. Those selection paths could disagree: the explanation's zone fallback did not match the customer's zone, and the snapshot's channel filtering differed from the amount resolver's existing store-based selection. A correct charge could therefore name the wrong rule or omit its actual rule.

The normalized resolver now returns the outcome and the references it actually used. Woo quote construction consumes both together. Its four duplicate rule selectors and an unused service-level helper are removed. Existing internal callers retain the same `QuoteOutcome` interface through a thin wrapper. This is a small consolidation in the existing resolver, without a new pricing engine.

## Scope and boundaries

Only `delivery_quote_parity.py`, `storefront_woo_quotes.py`, a new regression file and this record change. Customer prices, channel precedence, cutoff eligibility, service codes, option codes, free-delivery rules, interstate amounts and saved orders retain their existing behavior. Quote metadata keeps the same four reference keys; their values now identify the rules that actually supplied the decision. No schema, tax, booking, notification, Odoo posting or Woo payment behavior changes.

This is the first pricing-consolidation slice. Making interstate rates editable remains separate; it must not be described as completed by this change. Channel precedence is also deliberately preserved, including the resolver's established cross-channel fallback; changing that policy requires its own business decision and coverage.

## Evidence and release gates

All three new regressions fail against the preceding implementation: zone fallback, an existing cross-channel price, and the same-day policy reference. They pass after consolidation, together with the existing delivery parity, Woo quote and interstate regression suites (51 cases total). The same-day case also verifies that crossing the cutoff still makes the option unavailable.

Run the full API suite with real PostgreSQL and Redis, frontend tests/build and Woo compatibility checks before promotion. Deploy to staging first, compare the same quote destinations and persisted locker rates, and verify staff access/ingest checks. Compare amounts and options separately from the intentionally corrected rule-reference values. The cache release and Woo changed-price guard were live before production promotion.

Recovery is the preceding compatible application artifact. Keep configured rates, order snapshots and saved orders; do not rewind the database. Stop promotion if any amount, available option, staff permission or downstream order charge differs unexpectedly.

Release evidence: PR #9, `9972d312cc9c3e62ace138384972312d725e0ec4`. CI passed 370 API tests, 87 frontend tests/build and Woo compatibility. Staging `39164136836` and production `39165052070` passed. Cache and Woo prerequisites were live before promotion. Interstate editing was implemented separately in PR #11.
