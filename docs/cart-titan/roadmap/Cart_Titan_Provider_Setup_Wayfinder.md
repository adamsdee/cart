# Cart Titan Provider Setup Wayfinder

Date: `2026-07-13`

## Purpose

This is the shared map for the provider-setup chunk so it can be executed in thin slices without losing the target shape.

Target outcome:

- `Cart Titan` has a real provider directory
- seeded from current BuyBetter logistics reality
- gated by maker-checker approval
- aware of hybrid providers like `Fez`
- able to show backend integration readiness without exposing secrets
- able to block unusable providers at assignment time

## Decision Tickets / Slices

1. `CT-005.1.1` Provider master data and approval state
   - type: AFK
   - blocked by: `CT-002.1`
   - proves: the provider model is finally strong enough for real admin setup

2. `CT-005.1.2` Provider directory bootstrap and settings API
   - type: AFK
   - blocked by: `CT-005.1.1`
   - proves: current providers can exist as real seeded records with admin workflow

3. `CT-005.1.3` Provider settings UI and maker-checker workflow
   - type: AFK
   - blocked by: `CT-005.1.2`
   - proves: admin can actually manage providers in the product

4. `CT-005.1.4` Enforce approved-provider eligibility at assignment
   - type: AFK
   - blocked by: `CT-005.1.1`, `CT-005.1.2`
   - proves: provider approval affects the real dispatch lane, not just settings cosmetics

## Locked Decisions

- use separate `service_codes`, `coverage_codes`, and `fulfillment_method_codes`
- support hybrid providers in one record
- keep provider API secrets backend-only
- expose integration status only in admin UI
- only approved + active providers can be assigned
- incomplete seeded providers start as draft

## Risks To Watch

- overfitting the model to `Fez`
- storing UI-visible placeholder integration state with no backend authority
- allowing assignment logic to bypass approval state
- building provider upload UX before the document metadata seam is stable

## What This Chunk Deliberately Does Not Do Yet

- real object storage for contract uploads
- provider scoring
- cheapest-provider auto-routing
- live provider API client onboarding in the admin UI
- secret entry/rotation from the frontend

