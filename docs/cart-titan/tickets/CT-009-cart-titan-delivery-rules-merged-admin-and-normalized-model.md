# CT-009 Cart Titan delivery rules merged admin and normalized model

## Scope

- replace snippet-owned delivery rule truth with normalized `Cart Titan` rule records
- provide one merged admin surface for delivery rules
- keep pricing, fallback, same-day policy, and fulfillment eligibility distinct underneath
- preserve current TRR delivery outcomes before cleanup
- preserve rule history by retiring old records and creating successor records instead of deleting commercial truth

## Blocking Edges

- depends on `CT-002.1`
- depends on `CT-002.2`
- depends on `CT-002.3`
- depends on `CT-002.4`
- blocks `CT-009.1`
- blocks `CT-009.2`
- blocks `CT-009.3`
- blocks `CT-009.4`
- blocks `CT-009.5`

## TDD

- merged rules read-model tests first
- merged write-facade tests first
- quote parity tests first

## Success

- delivery rules are editable through one admin surface
- underlying rule truth is normalized without over-generalizing
- quote behavior no longer depends on live Woo snippet logic
- delivery-rule changes preserve historical pricing and policy records
