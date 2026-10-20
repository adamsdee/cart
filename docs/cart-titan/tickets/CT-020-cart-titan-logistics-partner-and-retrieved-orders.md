# CT-020 Complete the missing logistics workflows

User authorized implementation, tests, staging and production deployment on 19 October 2026. Start from main 8e8efe7; no hotfixes. Reuse existing workflows and UI patterns.

## Confirmed operating decisions

- Printing does not exclude QC. The picker must be checked by another person.
- Retrieved means parcels physically received back at BuyBetter from carriers.
- Verified Cart dispatch, delivery and collection should update Woo, with duplicate notifications prevented.
- Existing tests remain unchanged except exact edits the user explicitly approves; add new test files for new behavior.

## Tickets

| Ticket | Operational result | Priority | State |
|---|---|---|---|
| CT-020.1 | [Carrier worklists, order dates and waybills](CT-020.1-carrier-worklists-and-waybills.md) | P1 | Live |
| CT-020.2 | [Preserve the source purchase date on delayed ingestion](CT-020.2-source-purchase-date.md) | P2 | Live |
| CT-020.3 | [Allow slip printers to check work picked by another person](CT-020.3-qc-printer-policy.md) | P2 | Live |
| CT-020.4 | [Record parcels physically returned to BuyBetter](CT-020.4-receive-returned-parcels.md) | P2 | Live |
| CT-020.5 | [Create delivery work from an existing paid sale](CT-020.5-delivery-intake.md) | P2 | Live |
| CT-020.6 | [Reflect verified Cart fulfillment milestones in Woo](CT-020.6-woo-fulfillment-reflection.md) | P1 | Live |

## Release batches

1. Worklists, waybills, purchase date and QC: small changes to existing surfaces; original checkout/finance behavior remains covered.
2. Returned-parcel receipt: physical receipt with existing order states.
3. Existing-sale delivery intake and one-way Woo fulfillment reflection: verified source/status contracts, durable handoff and staged integration proof before production.

Work in vertical slices. A later slice must not hide required safety work from an earlier release. Every batch runs the full existing API/frontend/Woo checks and new tests, builds, deploys to staging, receives browser/API verification, then merges through the normal production workflow. No real customer actions or notifications are used as test fixtures.

## Design

See [the implementation and design record](../roadmap/Cart_Logistics_Delta_Implementation_2026-10-19.md). Keep data, permission and physical-process ownership explicit. The audit is in docs/audits/Cart_Logistics_Handwritten_Note_Audit_2026-10-19.md.

## Closeout

All six tickets are live through PRs #22–24. Production checks passed. Full test and exact release evidence is in the implementation record. The Odoo staging hostname remains unavailable (DNS 0.0.0.0); the staging source-lookup acceptance is an explicit external environment follow-up, not a passing check.
