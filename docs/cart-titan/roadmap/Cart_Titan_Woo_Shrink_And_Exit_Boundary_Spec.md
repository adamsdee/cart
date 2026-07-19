# Cart Titan Woo Shrink And Exit Boundary Spec

Date: `2026-07-12`

## Purpose

Lock the operating boundary for reducing `WooCommerce` from a day-to-day business surface into a thinner storefront shell.

This exists to answer one concrete question:

- when we move away from working inside `WooCommerce`, what moves into `Cart Titan`, what stays in `Ymir`, and what remains in `Woo` for now?

## Core Recommendation

Use `Cart Titan` as the owned commerce-operations and checkout-decision product.

Keep `Ymir` as the integration spine.

Keep `WooCommerce` as a shrinking customer-facing shell until it can be replaced cleanly.

## Boundary Lock

### `WooCommerce` should own only:

- catalog/storefront presentation that still lives there
- cart state and checkout page rendering for the temporary lane
- payment-gateway execution
- order placement into the storefront source system
- thin plugin surfaces that call `Cart Titan`

### `Cart Titan` should own:

- fulfillment-intent collection rules where we control the customer journey
- delivery / pickup / locker quote decisions
- serviceability decisions
- route availability decisions
- wholesale threshold and quantity enforcement where it affects checkout behavior
- operator-facing order operations
- order holds, release actions, QC, dispatch, and provider follow-up
- the internal daily queue so staff stop living in `WooCommerce`

### `Ymir` should own:

- channel webhook intake
- channel payload normalization
- idempotent import / retry behavior
- order/event orchestration between channel, `Cart Titan`, and `Odoo`
- inventory / availability outward sync
- cross-system event history and replay-safe processing

### `Odoo` should own:

- stock truth
- reservation / deduction truth
- outbound delivery objects
- procurement and replenishment consequences
- accounting and ERP truth

## Non-Negotiable Rule

Do not move low-level channel-ingest machinery into `Cart Titan`.

If a concern is:

- webhook authenticity
- normalized event creation
- retry safety
- replay safety
- channel adapter mapping
- system-to-system sync

then it belongs in `Ymir`, not `Cart Titan`.

If a concern is:

- which option the customer should be allowed to choose
- whether a route should be offered
- whether a wholesale quantity is valid
- what staff should do with an order after placement

then it belongs in `Cart Titan`.

## Operational Reading

The business posture should become:

- staff work in `Cart Titan`
- stock and outbound execution happen in `Odoo`
- `Ymir` moves data safely between systems
- `WooCommerce` becomes progressively less important internally

That means:

- no one should need to open `WooCommerce` for normal order triage
- new delivery / fulfillment business rules should not be added as Woo snippets
- new checkout-decision logic should target `Cart Titan` contracts first
- channel-specific plumbing should target `Ymir` first

## What This Means For Woo Replacement

`WooCommerce` should be reduced in slices, not in one rewrite.

Recommended shrink order:

1. move quote / fulfillment-option logic out of snippets and into `Cart Titan`
2. keep Woo payment execution temporarily
3. send normalized order facts into `Ymir` and `Cart Titan`
4. move internal operational work fully into `Cart Titan`
5. retire Woo as an internal ops console
6. later decide whether storefront checkout itself should remain Woo or be replaced

## Decision Test

When a new requirement appears, use this check:

### Put it in `Cart Titan` if:

- staff would work with it daily
- it changes what the customer can choose at checkout
- it affects delivery/pickup/wholesale decisioning
- it belongs to the order-operations workbench

### Put it in `Ymir` if:

- it is channel-specific integration glue
- it needs retries, idempotency, or replay-safe ingestion
- it transforms raw channel payloads into normalized business events
- it publishes availability or status back to channels

### Leave it in `Woo` only if:

- it is temporary storefront rendering
- it is gateway execution
- it is unavoidable legacy checkout shell behavior during transition

## Specific Recommendation For The Current Concern

The desire to "do less on WooCommerce small by small" is correct.

The right move is not:

- make `Cart Titan` the webhook/integration hub

The right move is:

- make `Cart Titan` the business decision and internal operations hub
- make `Ymir` the system integration hub
- make `WooCommerce` the shrinking storefront shell

## Success Statement

This boundary is correct when:

- staff no longer need `WooCommerce` for day-to-day order work
- Woo delivery logic is thin and replaceable
- `Cart Titan` owns the operational and decision-heavy layer
- `Ymir` owns safe cross-system movement
- `Odoo` remains stock and outbound truth
