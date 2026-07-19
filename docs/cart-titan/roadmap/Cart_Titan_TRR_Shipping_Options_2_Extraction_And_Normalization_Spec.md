# Cart Titan TRR Shipping Options 2 Extraction And Normalization Spec

Date: `2026-07-13`

## Purpose

Lock the exact extraction plan for the current TRR live Woo delivery logic before any ingest or migration script is written.

This document answers:

- what `TRR` snippet `shipping options 2` is actually doing today
- which parts of that behavior belong in normalized `Cart Titan` data
- which parts are just Woo display behavior and should not be preserved as business truth
- which fields from live Woo order records are useful to validate and backfill the migration

Primary references:

- [WooCommerce Checkout + Delivery Live Audit](/Users/kamsi/Downloads/odoo1/docs/commerce-audits/woocommerce_checkout_delivery_audit_2026-07-10.md:1)
- [WooCommerce Checkout Shipping Surgical Plan](/Users/kamsi/Downloads/odoo1/local/docs/working-notes/woocommerce-checkout-shipping-surgical-plan-2026-06-12.md:1)
- [BuyBetter Fez Locker Ops Playbook](/Users/kamsi/Downloads/odoo1/docs/fez-logistics-ops-playbook.md:1)
- captured snippet reference:
  - [shipping_options_2_hotfix_2026-06-12.php](/Users/kamsi/Downloads/odoo1/local/scripts/scratch/shipping_options_2_hotfix_2026-06-12.php:1)

## Current Live Source Of Truth

For TRR, the real live delivery logic is materially in:

- active Code Snippets row `id=30`
- snippet name: `shipping options 2`
- Woo hook: `woocommerce_package_rates`

This is the primary legacy rule source.

Not the source of truth:

- inactive fulfillment-switcher plugins
- theme rendering
- checkout confirmation modal snippets
- admin-only Fez helper plugin

## What Shipping Options 2 Really Owns Today

From the live audit, `shipping options 2` currently does four business-relevant things:

1. decides which delivery methods appear
2. applies Lagos locality-based delivery pricing
3. distinguishes route families:
   - `same_day`
   - `standard`
   - `extreme`
4. reorders pickup and non-pickup methods

The first three are migration-critical.

The fourth is only a display behavior.

## Exact Captured TRR Snippet Facts

The captured snippet shows these exact behaviors.

### Time-gated same-day rule

- same-day availability is not always on
- it is allowed only when:
  - day number is `1..6`
  - current time is not past `11:00`

Operationally:

- `same_day` is a time-gated service level
- that gating should become explicit backend quote logic
- it should not remain implicit snippet behavior

Lock the explicit policy fields:

- applicable weekdays:
  - Monday through Saturday
- cutoff time:
  - `11:00`
- timezone:
  - `Africa/Lagos`

Migration rule:

- reproduce the current snippet behavior precisely first
- then change commercial policy later only by explicit decision

### Target legacy rate IDs

The snippet mutates only these Woo flat-rate records:

- `flat_rate:71`
- `flat_rate:72`
- `flat_rate:73`

Observed meaning from the snippet:

- `flat_rate:71` = `same_day`
- `flat_rate:72` = `standard`
- `flat_rate:73` = `extreme`

### Location resolution behavior

The snippet resolves destination in this order:

1. exact city match
2. address line 1 substring match
3. address line 2 substring match

Important implication:

- the live system already uses alias-like free-text matching
- this should become explicit `delivery_area_alias` data, not hidden string scanning logic

## Extracted TRR Service-Level Matrix

### Dual-option areas

These areas allow:

- `same_day`
- `standard`

| Area | Same-day | Standard |
| --- | ---: | ---: |
| `lekki` | 3000 | 2500 |
| `lekki phase 1` | 3000 | 2500 |
| `lekki phase 2` | 3000 | 2500 |
| `ikoyi` | 3000 | 2500 |
| `victoria island` | 3000 | 2500 |
| `ikate` | 3000 | 2500 |
| `oniru` | 3000 | 2500 |
| `agungi` | 3000 | 2500 |
| `idado` | 3000 | 2500 |
| `osapa london` | 3000 | 2500 |
| `ilasan` | 3000 | 2500 |
| `lagos island` | 3000 | 2500 |
| `obalende` | 3000 | 2500 |
| `ikota` | 4000 | 4500 |
| `chevron` | 4000 | 4500 |
| `vgc` | 4000 | 4500 |
| `awoyaya` | 5000 | 5500 |
| `yaba` | 3500 | 3000 |
| `ebute metta` | 3500 | 3000 |
| `agboyi ketu` | 3500 | 3000 |
| `alapere` | 3500 | 3000 |
| `surulere` | 3500 | 3000 |
| `coker aguda` | 3500 | 3000 |
| `itire ikate` | 3500 | 3000 |
| `gbagada` | 3500 | 3000 |
| `oworonshoki` | 3500 | 3000 |
| `costain` | 3500 | 3000 |
| `iwaya` | 3500 | 3000 |
| `maryland` | 3500 | 3000 |
| `anthony village` | 3500 | 3000 |
| `oregun` | 3500 | 3000 |
| `ogudu` | 3500 | 3000 |
| `ketu` | 3500 | 3000 |
| `ojota` | 3500 | 3000 |
| `bariga` | 4000 | 3500 |
| `somolu` | 4000 | 3500 |
| `onipanu` | 4000 | 3500 |
| `ikeja` | 4000 | 3500 |
| `oshodi isolo` | 4500 | 4000 |
| `isolo` | 4500 | 4000 |
| `ajao estate` | 4500 | 4000 |
| `ilupeju` | 4500 | 4000 |
| `palmgrove` | 4500 | 4000 |
| `fadeyi` | 4500 | 4000 |
| `jibowu` | 4500 | 4000 |
| `mushin` | 4500 | 4000 |

### Extreme-only areas

These areas allow:

- `extreme` only

| Area | Extreme |
| --- | ---: |
| `ajah` | 5000 |
| `abraham adesanya` | 5000 |
| `sangotedo` | 5000 |
| `lakowe` | 5000 |
| `bogije` | 5000 |
| `epe` | 5000 |
| `ibeju lekki` | 5000 |
| `eleko` | 5000 |
| `eputu` | 5000 |
| `agege` | 5000 |
| `maroko` | 5000 |
| `eti osa` | 5000 |
| `agbado oke odo` | 5000 |
| `abijo` | 5000 |
| `ijanikin` | 5000 |
| `agbara` | 5000 |
| `seme` | 5000 |
| `badagry` | 5000 |
| `mowo` | 5000 |
| `igbo elerin` | 5000 |
| `lasu` | 5000 |
| `ojo` | 5000 |
| `iyana era` | 5000 |
| `iyana oba` | 5000 |
| `iba` | 5000 |
| `okokomaiko` | 4500 |
| `mile 2` | 4500 |
| `lagos mainland` | 4500 |
| `ogba` | 4500 |
| `ifako ijaye` | 4500 |
| `oke ira` | 4500 |
| `kosofe` | 4500 |
| `isheri osun` | 4500 |
| `ikorodu` | 4500 |
| `akute` | 4500 |
| `ajuwon akute` | 4500 |
| `iyana ipaja` | 4500 |
| `ajegunle` | 4500 |
| `ajeromi ifelodun` | 4500 |
| `shomolu` | 4500 |
| `ayobo` | 4500 |
| `ayobo ipaja` | 4500 |
| `command` | 4500 |
| `abule egba` | 4500 |
| `apapa` | 4500 |
| `ilasamaja` | 4500 |
| `okota` | 4500 |
| `festac town` | 4500 |
| `amuwo odofin` | 4500 |
| `iju ishaga` | 4500 |
| `ijaiye` | 4500 |
| `ojokoro` | 4500 |
| `ojodu berger` | 4500 |
| `ojodu` | 4500 |
| `trade fair` | 4500 |
| `aspamda` | 4500 |
| `mazaza` | 4500 |
| `idimu` | 4500 |
| `egbe idimu` | 4500 |
| `alimosho` | 4500 |
| `meiran` | 4500 |
| `ejigbo` | 4500 |
| `egbeda` | 4500 |
| `ipaja` | 4500 |
| `ikotun` | 4500 |
| `igando` | 4500 |
| `egan` | 4500 |
| `abule ado` | 4500 |
| `alagbado` | 4500 |
| `obawole` | 4500 |
| `satellite town` | 4500 |
| `fagba` | 4500 |
| `isheri berger` | 4500 |
| `magodo` | 4500 |
| `olowoora` | 4500 |
| `alakuko` | 4500 |
| `ajangbadi` | 4500 |

## Extracted TRR Fallback Matrix

If no explicit area resolves but state is Lagos, the snippet falls back to these prices:

| Legacy rate id | Service level | Fallback charge |
| --- | --- | ---: |
| `flat_rate:71` | `same_day` | 3500 |
| `flat_rate:72` | `standard` | 3000 |
| `flat_rate:73` | `extreme` | 4500 |

Important:

- fallback `same_day` still respects the `before 11:00` time gate
- fallback behavior is Lagos-only
- fallback is a rule, not a fake delivery area

## Locked Eligibility Resolution Order

Resolve fulfillment eligibility in this order:

1. resolve canonical area
2. if unresolved, resolve an exact non-ambiguous alias
3. if an area resolves, apply that area's eligibility and price rules
4. if no area resolves and state is Lagos, apply Lagos fallback
5. otherwise continue into non-Lagos shipping policy

The fallback must never override a resolved area.

## Extracted TRR Review Decisions

These are now explicit from the captured snippet and should be reviewed as data, not code:

### Locked canonical fulfillment methods

Lock:

- `delivery`
- `store_pickup`
- `provider_pickup`
- `locker_pickup`

### Canonical service levels

- `same_day`
- `standard`
- `extreme`

These remain delivery service levels only.
Do not apply them to pickup methods unless a later business policy explicitly introduces pickup service tiers.

### Locked SLA configuration shape

Store SLA timing separately from the service-level code.

Recommended baseline:

- `same_day`
  - `estimated_min_days = 0`
  - `estimated_max_days = 0`
- `standard`
  - `estimated_min_days = 2`
  - `estimated_max_days = 3`
- `extreme`
  - `estimated_min_days = 3`
  - `estimated_max_days = 5`

### Canonical fulfillment methods needed in the destination model

- `delivery`
- `store_pickup`
- `provider_pickup`
- `locker_pickup`

### Canonical area-classification groups

- `dual_option`
- `extreme_only`
- `lagos_fallback`

Clarification:

- `dual_option` areas allow only:
  - `same_day`
  - `standard`
- `extreme_only` areas allow only:
  - `extreme`

Do not assign an `extreme` price to `dual_option` rows unless live parity evidence later proves that behavior.

## Area Naming And Alias Rules

The destination model should support:

- canonical code
- human-readable label
- aliases stored separately
- exact canonical match first
- exact non-ambiguous alias match second
- partial matching only as a suggestion, never silent final resolution

Recommended alias status field:

- `alias_type`
  - `exact`
  - `legacy`
  - `ambiguous`
  - `deprecated`

Ambiguous aliases must not silently select final pricing.
They should trigger customer choice or operational review.

Examples of likely ambiguous terms:

- `isheri`
- `berger`
- `lekki`
- `ikate`

Broad labels that should be preserved for parity but flagged `review_required = true`:

- `lagos mainland`
- `eti osa`
- `kosofe`
- `shomolu`
- `somolu`
- `maroko`

Do not merge or remove these during parity migration.

## Merchant / Order Record Fields To Cross-Check Against This Matrix

For TRR Woo orders, use these to validate the extracted matrix before ingest:

- `shipping_lines[].method_id`
- `shipping_lines[].method_title`
- `shipping_lines[].total`
- `shipping_total`
- `shipping.city`
- `shipping.state`
- `billing.city`
- `billing.state`
- `_ct_*` meta if later plugin-generated rows exist
- any Fez locker meta if applicable

The point of this cross-check is:

- confirm the captured snippet lines up with real order outcomes
- catch any live drift between snippet intent and what customers were actually charged

## What Still Remains Open Before Ingest

Even with the captured snippet body, these still need human review:

1. whether each area label should remain exactly as-is or be renamed into canonical internal codes
2. whether `lagos mainland` should remain a real area or be treated as a fallback alias only
3. whether `maroko`, `eti osa`, and other broad labels should be split further
4. whether `Fez` and other provider-hosted pickup flows need new area/location rows separate from delivery areas
5. whether TRR `pickup` methods should map to:
   - `store_pickup`
   - `locker_pickup`
   - `provider_pickup`

Current recommendation:

- `Lekki Pick up` -> `store_pickup`
- `Surulere Lagos pickup` -> `store_pickup`
- `Lekki Smart Locker pickup (FREE)` -> `locker_pickup` if it is a true locker flow
- future provider-owned staffed collection points -> `provider_pickup`

One live-review question remains:

- confirm whether `Lekki Smart Locker pickup` is:
  - a real locker flow with access code and expiry lifecycle, or
  - only a branded pickup point

## Legacy Logic We Must Extract

### A. Fulfillment route families

The snippet implicitly relies on these customer-facing service families:

- `same_day`
- `standard`
- `extreme`
- `pickup`

For migration, `pickup` must be split operationally into:

- `store_pickup`
- `provider_pickup`
- `locker_pickup`

That split is required because `Fez` already proves a provider can offer a pickup-style fulfillment path without it being BuyBetter store pickup.

Operational ownership rule:

- `store_pickup`
  - BuyBetter owns the collection location and handover process
- `provider_pickup`
  - a third-party provider owns the staffed collection point
- `locker_pickup`
  - collection happens through a locker flow with its own access and expiry lifecycle

Do not infer pickup type from a label containing `pickup` alone.
Infer it from who owns the collection location and how collection is completed.

### B. Delivery-area eligibility groups

The snippet is described as distinguishing:

- dual-option cities
- extreme-only cities
- Lagos fallback

That means the legacy system already has an implicit area eligibility model.

This should be normalized into:

- canonical delivery areas
- delivery-area aliases
- service-level eligibility rules by area

### C. Delivery pricing maps

The snippet applies locality pricing by city / area.

That should be extracted into normalized price rules, not hardcoded snippet branches.

### D. Pickup suppression / ordering

The snippet reorders non-pickup before `local_pickup`.

We should not preserve that as business truth.
In the new model:

- fulfillment mode is explicit
- pickup and delivery are separate option families
- ordering is a UI concern only

## What Goes Into Fulfillment Logic

The following should become `Cart Titan` fulfillment-logic records:

- `store_code`
  - `trr`
  - later `uby`
- `fulfillment_method_code`
  - `delivery`
  - `store_pickup`
  - `provider_pickup`
  - `locker_pickup`
- `service_level_code`
  - `same_day`
  - `standard`
  - `extreme`
- `delivery_area_code`
- `delivery_area_alias`
- `route_eligibility_rule`
  - which service levels are allowed for which area
- `pickup_location_code`
- `locker_location_code`
- `provider_capability`
  - which providers can fulfill which methods and service levels

## What Goes Into Delivery Pricing

The following should become normalized pricing records:

- `store_code`
- `delivery_area_code`
- `fulfillment_method_code`
- `service_level_code`
- `customer_charge_amount`
- `currency_code`
- `priority`
- `effective_from`
- `effective_to`
- optional `provider_cost_basis`
- optional `free_delivery_threshold_amount`

Phase 1 minimum:

- flat customer-facing delivery charge by area + service level

Later:

- threshold rules
- band pricing
- provider cost overlays

## What From Woo Order Records Is Useful

Woo order records are not the rule source.
They are the evidence source.

Useful fields for validating and backfilling `Fulfillment logic`:

- order source / store identity
- shipping method id
- shipping method title
- shipping city
- shipping state
- billing city/state when shipping is absent
- any pickup meta already written
- any locker/location meta already written
- any Fez-specific locker or provider reference meta

Useful fields for validating and backfilling `Delivery pricing`:

- `shipping_total`
- `shipping_lines[].method_id`
- `shipping_lines[].method_title`
- `shipping_lines[].total`
- cart subtotal
- order total
- any stored selected service level meta

Useful but secondary:

- created timestamp
- item count
- line-item weights if present

## What From Woo Order Records Is Not Canonical For This Slice

Do not use these as delivery business truth:

- display-only labels after snippet rewrites
- DOM order of shipping methods
- theme-specific checkout wording
- confirmation modal behavior
- payment merchant reference for route pricing

Important distinction:

- `merchant_reference` is useful for payment verification, refunds, and reconciliation
- it is not a core field for fulfillment eligibility or delivery pricing normalization

## Fez-Specific Normalization Rule

`Fez` proves that provider pickup is a distinct fulfillment path.

That means the normalized model must not collapse everything into:

- `delivery`
- `pickup`

Instead it must support:

- `store_pickup`
- `provider_pickup`
- `locker_pickup`

The Fez admin/helper layer is not the storefront rule source, but it is still evidence that:

- locker location identity matters
- provider-side pickup status is a separate lifecycle
- provider pickup may later require backend-only integration state

## Extraction Output We Should Produce

Before any ingest, the extraction should produce four reviewable artifacts.

### 1. Fulfillment methods list

Expected TRR baseline:

- `delivery`
- `store_pickup`
- `provider_pickup`
- `locker_pickup`

### 2. Service-level list

Expected TRR baseline:

- `same_day`
- `standard`
- `extreme`

### 3. Delivery-area matrix

For each known TRR area:

- canonical area code
- display label
- known aliases
- allowed service levels

### 4. Delivery-price matrix

For each area + service level combination:

- customer charge amount
- source snippet branch
- fallback behavior if no exact area match

## Normalization Precedence Rules

During migration, use this precedence order:

1. extract legacy rule intent from `shipping options 2`
2. validate against real Woo order/shipping records
3. normalize into explicit `Cart Titan` config records
4. preserve source reference in notes/audit fields
5. do not preserve snippet code structure as product structure

## Locked Non-Goals For This Slice

This extraction should not yet do:

- live snippet retirement
- live checkout cutover
- automatic UBY parity assumption
- payment/reconciliation normalization
- provider API secret management

## Review Gate Before Ingest

Do not ingest until these are reviewed:

1. canonical fulfillment methods
2. canonical service level codes
3. TRR delivery-area naming and alias rules
4. TRR area-to-service eligibility matrix
5. TRR area-to-price matrix
6. whether any Woo pickup methods should map to:
   - `store_pickup`
   - `provider_pickup`
   - `locker_pickup`

## Recommended Next Step

After approval of this document:

1. create the extraction note from `shipping options 2`
2. create the destination schema/config rows for:
   - fulfillment logic
   - delivery pricing
3. compare against live Woo order evidence
4. only then write the importer/seed script
