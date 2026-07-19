# CT-003 Cart Titan Frontend Queue And Detail Foundation

## Purpose

Build the first operator-facing `Cart Titan` UI in `cart-titan-web/`.

## Scope

- `Orders` page
- `Deliveries` page
- order detail page
- role-aware default queue surface
- Dub-style `Orders` queue rail
- bulk row selection and batch-print posture
- understandable labels, statuses, and error states

## Must Respect

- [Cart Titan Dashboard Style Guide](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md:1)
- [Cart Titan Frontend Implementation Reference](/Users/kamsi/Downloads/odoo1/docs/cart-titan/references/Cart_Titan_Frontend_Implementation_Reference.md:1)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)

## Blocking Edges

- depends on CT-002
- blocks QC and logistics action surfaces

## TDD

- route tests for loading/error/empty states
- role-aware queue visibility tests
- queue mapping tests for `Needs Printing`, `Ready to Pack`, `Waiting for QC`, `Ready`, `Needs Resolution`, and `Closed`
- batch-selection visibility tests
- copy/blocked-state tests

## Success

- operators can scan `Orders` and `Deliveries` in plain language
- `Orders` behaves like a work inbox, not a dumping-ground table
- detail surfaces show the order, route, status, and timeline clearly
- UI uses border-first light design and non-technical wording
