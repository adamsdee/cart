# Cart Titan Phase 1 TDD Plan

Date: 2026-07-12

Related docs:

- [Cart Titan Operational Model Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Operational_Model_Spec.md:1)
- [Cart Titan Schema Dictionary](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Schema_Dictionary.md:1)
- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)
- [Cart Titan Dashboard Style Guide](/Users/kamsi/Downloads/odoo1/docs/cart-titan/design/Cart_Titan_Dashboard_Style_Guide.md:1)
- [Cart Titan Phase 1 E2E Acceptance Matrix](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Phase1_E2E_Acceptance_Matrix.md:1)

## Purpose

This file defines the test-first plan for `Cart Titan` Phase 1.

The goal is to make sure we do not build:

- the schema without workflow protection
- the APIs without role guards
- the UI without operator-facing acceptance criteria

## Test Layers

### 1. Backend schema/repository tests

Prove:

- append-only history behavior
- one-active-attempt constraints where applicable
- queue ordering by operational recency
- provider assignment history is not overwritten
- provider status updates preserve source attribution

### 2. Backend service tests

Prove:

- payment-hold orders are visible but not actionable
- QC gate blocks handover progression
- route classification produces expected route code
- provider drawer/API/internal updates normalize correctly
- delivered vs completed distinction holds
- actual delivery cost and checkout delivery charge stay separate

### 3. Backend API tests

Prove:

- role-based access control for queue/actions
- response contracts for queue/detail/timeline endpoints
- queue-bucket response contracts and count metadata for the `Orders` queue rail
- provider submission seam validation
- internal logistics actions stay permission-gated

### 4. Frontend route/component tests

Prove:

- queues show correct rows for each role
- `Orders` queue rail shows the correct queue buckets and counts
- plain-language statuses and error messages render
- blocked actions explain what the operator should do next
- detail pages show proof, assignment, and timeline clearly

### 5. End-to-end scenario tests

Prove:

- order processor -> QC -> handover -> logistics tracking
- provider-linked update lands in timeline correctly
- final delivery cost lands without corrupting prior history
- role-based visibility and blocked actions behave correctly

## Suggested Red-Green Order

1. schema and repository tests
2. service workflow tests
3. API route tests
4. frontend queue/detail tests
5. end-to-end happy/blocked path tests

## Phase 1 Critical Scenarios

### Scenario A. Payment hold is visible but blocked

- order exists
- queue can display it
- operator cannot progress it
- UI tells operator why

### Scenario B. QC gate

- order sent to QC
- QC fail blocks handover
- QC pass allows handover

### Scenario C. Provider assignment history

- provider A assigned
- reassigned to provider B
- old assignment remains historical truth
- current assignment resolves to provider B

### Scenario D. Provider update source attribution

- internal update lands
- provider-linked update lands
- provider API/webhook update lands
- timeline preserves update source

### Scenario E. Delivery cost separation

- checkout delivery charge exists on order
- provider actual delivery cost lands later
- both remain visible and distinct
- Odoo reflection seam can use the actual cost without rewriting checkout charge truth

## Frontend Acceptance Test Posture

Every frontend slice should include tests for:

- visible labels/statuses in user language
- role-specific queue/default views
- queue-rail placement and active-state behavior where relevant
- actionable error/help copy
- non-technical operator comprehension

## Done Definition

A slice is not done when only the backend passes.

A slice is done when:

- backend tests pass
- API contract tests pass
- frontend route tests pass
- operator copy is understandable
- the slice meets the design guide and RBAC contract

For flow-changing tickets, it is also not done until the affected E2E scenarios in the acceptance matrix have been rerun.
