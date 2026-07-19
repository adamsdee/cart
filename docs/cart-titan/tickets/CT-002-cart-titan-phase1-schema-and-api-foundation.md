# CT-002 Cart Titan Phase 1 Schema And API Foundation

## Purpose

Build the first backend foundation for `Cart Titan` in `cart-titan-api`, with `Ymir Core` only as the integration spine and shared DB host where applicable.

## Scope

- create the Phase 1 `cart_titan` operational tables
- add auth/RBAC bootstrap for Phase 1 internal users
- add repositories for queue/detail/timeline reads and writes
- add service-layer workflow for:
  - order-operation creation
  - route classification
  - payment-hold visibility vs actionability
- add first internal APIs for:
  - queue list
  - order detail
  - timeline

Do not:

- implement this as a feature module inside `ymir-api`
- introduce shared application packages between `Cart Titan` and `Ymir`

## Must Respect

- [Cart Titan Schema Dictionary](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Schema_Dictionary.md:1)
- [Cart Titan Operational Model Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Operational_Model_Spec.md:1)
- [Cart Titan DB And Logic Separation](/Users/kamsi/Downloads/odoo1/docs/cart-titan/references/Cart_Titan_DB_And_Logic_Separation.md:1)
- [Cart Titan Backend Feature Implementation](/Users/kamsi/Downloads/odoo1/cart-titan-backend-feature-implementation/SKILL.md:1)

## Blocking Edges

- blocks CT-003 frontend queue/detail UI
- blocks CT-004 QC workflow
- blocks CT-005 provider assignment/update seam

## TDD

- role bootstrap tests first
- repository tests first
- service tests for actionability and route classification
- API contract tests for queue/detail/timeline endpoints

## Success

- Phase 1 roles exist in the system and can be assigned deterministically
- initial internal users can be bootstrapped idempotently for staging and first deploy
- payment-hold orders can exist and be listed
- actionable orders are sorted by latest operational event
- order detail can show operational snapshot and timeline
- no direct route-level DB or adapter leakage
