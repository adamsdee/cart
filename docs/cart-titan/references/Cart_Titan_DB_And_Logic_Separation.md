# Cart Titan DB And Logic Separation

This file is a backend pattern reference for `Cart Titan`.

`Cart Titan` is a separate application boundary.
It is not implemented inside the `Ymir` application codebase.

It may use the same operational database server in Phase 1, but that does not change the app boundary.

## Locked Runtime Split

- `Cart Titan` frontend = operator-facing workflow UI in `cart-titan-web/`
- `Cart Titan` backend = APIs, workflow engine, provider/runtime adapters, and operational persistence in `cart-titan-api/`
- `Ymir Core` = integration/orchestration spine between channels, `Odoo`, and `Cart Titan`
- `Odoo` = stock and outbound execution truth

## Locked Package Boundary

- no shared-auth package
- no shared-ui package
- no shared-types package
- no shared-runtime package
- no shared business-logic package between `Cart Titan` and `Ymir`

Shared infrastructure is acceptable.
Shared application code is not.

## Locked Backend Separation

### `cart-titan-api/app/api/routes/**`

Use for:

- request parsing
- auth and permission checks
- transport-level response shaping

Do not use for:

- queue decisions
- assignment rules
- status-transition rules
- direct DB joins

### `cart-titan-api/app/services/**`

Use for:

- order-operation orchestration
- route classification
- workflow transitions
- QC pass/fail rules
- provider assignment flow
- provider status ingestion normalization
- outward `Odoo`/channel sync decisions

### `cart-titan-api/app/repositories/**`

Use for:

- `cart_titan` table reads/writes
- queue queries
- timeline/event queries
- current assignment lookup
- proof/history persistence

Repositories should not:

- decide workflow legality
- decide provider mappings
- decide role permissions

### `cart-titan-api/app/adapters/**`

Use for:

- `Odoo` outward reflection
- `WooCommerce`/`Shopify` outward status sync
- provider API/webhook clients

Adapters should not:

- invent Cart Titan status rules
- own QC or queue transitions
- hardcode provider-specific workflow into shared services

## Locked DB Posture

`Cart Titan` operational truth lives in the operational DB under dedicated `cart_titan` tables.

That means:

- keep Cart Titan tables grouped conceptually as their own domain
- do not spread their writes across unrelated legacy tables
- keep append-only history where the schema requires it

## Tables That Must Stay First-Class

- `order_operation`
- `order_operation_line`
- `fulfillment_route`
- `provider`
- `provider_allowed_route`
- `route_proof_policy`
- `fulfillment_event`
- `quality_check`
- `provider_assignment`
- `provider_status_update`
- `handover_record`
- `fulfillment_proof`
- `print_batch`

## TDD Rule

When changing Cart Titan backend behavior, prefer tests at these seams:

- API route tests for auth/permission and response shape
- service tests for workflow/state rules
- repository tests for queue ordering and persistence behavior
- adapter tests for provider/channel/`Odoo` mapping behavior

## Practical Rule

If a change needs both:

- a new operational record, and
- a new operator-facing action

then the implementation order should be:

1. schema contract
2. repository persistence
3. service workflow rule
4. API surface
5. frontend action

not the other way around
