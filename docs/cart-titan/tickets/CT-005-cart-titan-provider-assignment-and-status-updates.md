# CT-005 Cart Titan Provider Assignment And Status Updates

## Purpose

Build the first logistics/provider seam for `Cart Titan`, using `Fez` as the first reference seam without making the model `Fez`-specific.

## Scope

- provider config and provider-route eligibility
- provider assignment
- provider status update history
- update source attribution:
  - internal manual
  - provider form
  - provider API/webhook
- actual delivery cost capture

## Must Respect

- `Fez` is the first seam only
- provider model stays generic
- history is append-only

## Blocking Edges

- depends on CT-002 and CT-003
- depends partly on Odoo delivery-cost reflection seam already captured in CT-001

## TDD

- service tests for assignment and reassignment
- service tests for status-update normalization
- API tests for provider form/manual update ingestion
- repository tests for append-only history

## Success

- provider can be assigned from configured allowed providers
- provider or staff updates can land with explicit source attribution
- actual delivery cost can be recorded without corrupting checkout delivery charge
