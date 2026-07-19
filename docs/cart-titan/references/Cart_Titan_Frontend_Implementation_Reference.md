# Cart Titan Frontend Implementation Reference

Use this file as a frontend implementation reference when building `Cart Titan` pages in `cart-titan-web/`.

Primary source of truth:

- [Cart_Titan_Dashboard_Style_Guide.md](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md:1)

## Locked Rule

`Cart Titan` does **not** inherit generic `Ymir Ops UI` screen patterns by default.

It is a different operator product:

- queue-heavy
- logistics-heavy
- QC-heavy
- plain-language first

So when implementing `Cart Titan` frontend pages:

- use the `Cart Titan` design guide first
- do not assume shared frontend packages with `Ymir`
- do not let backend model names leak into UI copy

## Frontend Posture

- border-first light layout
- dense but readable tables
- sticky headers where useful
- operator-facing copy
- route/status/provider vocabulary in user language

## Required Runtime States

Every data-backed `Cart Titan` screen should have:

- loading state
- error state
- empty state
- role-appropriate blocked state

## Required Acceptance Criteria

Every frontend ticket for `Cart Titan` should include:

- UX/copy acceptance criteria
- queue scanning and action-flow acceptance criteria
- role-based UI visibility criteria
- route-level tests where behavior matters
