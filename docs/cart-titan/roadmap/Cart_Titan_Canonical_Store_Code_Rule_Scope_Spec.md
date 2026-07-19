# Cart Titan Canonical Store Code Rule Scope Spec

Date: `2026-07-17`

## Problem Statement

The current rule-scope discussion has mixed together three different concepts:

- business identity
- commerce surface identity
- platform/channel identity

That ambiguity is already showing up in the rule model and operator workflow.

Today:

- `UBY` is being used as if it means both the business and the live `WooCommerce` surface
- `channel_code` has started to appear as a second rule dimension beside `store_code`
- the combination creates redundant and potentially invalid rule rows such as “`UBY` + `Shopify`”
- the operator-facing forms risk asking users to choose fields that do not represent two independent business choices

The operational need is:

- one canonical scope for delivery rules
- one vocabulary that clearly identifies the commerce surface the rule belongs to
- one operator workflow that does not ask for duplicate or contradictory scope fields
- one durable path for future `Shopify` support without overfitting the rule model to today’s temporary assumptions

## Solution

Use `store_code` as the single canonical scope for delivery and fulfillment rules.

`store_code` must mean the actual commerce surface, not the brand and not a duplicate of channel.

Examples of the intended shape:

- `trr`
- `uby`
- `buybetter_shopify`

In this model:

- rules are scoped by `store_code`
- `channel_code` is not an operator-entered rule dimension
- `channel` may still exist elsewhere as metadata on the commerce surface or connection, but it should not be a second selector on every rule
- the current live mapping is:
  - `trr` = `TRR Woo`
  - `uby` = `UBY Woo`
  - `buybetter_shopify` = `BuyBetter Shopify`

For the current first slice:

- operator-facing settings for the live `Woo` flow should hide the store field where the surface is already known
- the backend should still persist the canonical `store_code`
- future `Shopify` onboarding should introduce its own explicit `store_code`, not reuse `uby`

## User Stories

1. As a head ops user, I want one clear scope field for a delivery rule, so that I do not have to guess whether the rule belongs to a store, brand, or channel.
2. As a settings operator, I want the rule form to avoid duplicate scope fields, so that I cannot create contradictory combinations.
3. As a settings operator, I want the current `Woo` flow to default silently to the live `UBY Woo` surface, so that I am not forced to choose an internal field that has only one valid value today.
4. As a product owner, I want the rule vocabulary to support future `Shopify` onboarding cleanly, so that we do not fake a universal `UBY` scope that only really means `Woo`.
5. As a backend maintainer, I want rule matching to key off one canonical identifier, so that the quote engine and cache logic remain simple and deterministic.
6. As a backend maintainer, I want `channel_code` removed from the operator-facing rule model, so that the system does not carry two overlapping axes for one business decision.
7. As a reviewer, I want canonical `store_code` values such as `uby` and `buybetter_shopify` to be explicit, so that rule truth remains legible in audits and troubleshooting.
8. As a future implementer, I want `Shopify` to onboard through a new explicit `store_code`, so that its rules do not depend on hidden coupling to the `Woo` surface.
9. As a diagnostics user, I want quote audits and cache behavior to reflect the canonical store scope, so that I can tell exactly which commerce surface produced a rule decision.
10. As an architect, I want the rule model to stay narrow, so that delivery rule administration does not become a generic multidimensional rules engine.

## Implementation Decisions

- `store_code` remains the canonical rule scope.
- `store_code` must be interpreted as commerce surface identity.
- Canonical `store_code` values are locked for the current surfaces as:
  - `trr`
  - `uby`
  - `buybetter_shopify`
- `channel_code` should not remain an operator-entered dimension for:
  - fulfillment rules
  - pricing rules
  - delivery rules
  - fallback rules
  - same-day policy
- If `channel` remains in the wider system, it should live on the commerce surface/integration metadata side, not as a second rule selector.
- The current live `Woo` flow should use a known canonical store code by default in operator-facing create/edit flows.
- The current `Woo` operator flow should hide the store selector if there is only one valid live surface for that workflow.
- Admin tables may still display a derived/store label column for audit clarity, but the operator should not be forced to choose duplicate scope fields.
- Quote resolution and any storefront rule cache should key off canonical `store_code`.
- Existing channel-scoped work should be treated as a temporary branch that must be reconciled back to canonical `store_code` scope before further surface expansion.
- The current `Shopify` surface is represented by `buybetter_shopify`, not by pairing `uby` with `shopify`.
- This change is a vocabulary and scope correction, not a new generic storefront abstraction layer.

## Testing Decisions

- Good tests should verify external behavior and vocabulary-level outcomes, not private implementation details.
- Service tests should prove:
  - rule reads and writes use canonical `store_code`
  - quote resolution keys off `store_code`
  - ambiguous brand shorthand is not required in operator-facing paths
- API tests should prove:
  - operator-facing rule payloads do not require `channel_code`
  - create and update flows default or preserve the canonical `store_code` correctly for the current `Woo` surface
  - rule detail and list responses remain legible after the scope cleanup
- UI tests should prove:
  - the current `Woo` rule forms do not show both store and channel selectors
  - the current `Woo` rule forms default to the canonical live surface
  - rule tables can still show the surface clearly for review
- Regression tests should prove:
  - the same quote request still resolves the same live rule truth after the scope cleanup
  - cache or diagnostics filtering remains aligned to the canonical surface identity

## Out Of Scope

- building a broad storefront registry product
- redesigning provider assignment or finance workflows
- solving multi-business tenancy beyond the immediate `Cart Titan` rule scope
- implementing `Shopify` storefront logic itself in this slice
- retrofitting every historical ticket to the new vocabulary beyond the local clarifying updates needed now

## Further Notes

- This is primarily a model-clarity and operator-clarity decision.
- The main correction is not “add more fields”; it is “stop pretending one ambiguous field and one duplicate field together make a good model”.
- The least-regret path is:
  - canonical `store_code`
  - explicit surface-specific values
  - hidden/defaulted store field where only one live surface exists today
  - no operator-facing `channel_code` in rule administration
