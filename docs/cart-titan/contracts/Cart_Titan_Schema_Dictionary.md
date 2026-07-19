# Cart Titan Schema Dictionary

Date: `2026-07-12`

## Purpose

This document defines the proposed operational schema for `Cart Titan`.

It is written for:

- implementation planning
- schema review before coding
- API and UI alignment
- future ticket breakdown

This is not the warehouse schema.
This is the proposed transactional/operational data layer that powers Cart Titan.

## Legend

| Field | Meaning |
| --- | --- |
| `Source` | Which system or workflow originates the field |
| `Meaning` | What the field means operationally |
| `Grain` | The exact unit of one row in the table |
| `Type` | Recommended logical type, not final ORM syntax |

## Recommended Schema

Suggested schema namespace inside the operational DB:

- `cart_titan`

Code boundary note:

- schema may live on the same operational database server as `Ymir` in Phase 1
- that does not imply shared application code
- `Cart Titan` still owns its own API app, web app, DTOs, runtime wiring, and tests

Suggested table families:

- core order-operation records
- route/provider config records
- event/history records
- QC records
- handover/provider records
- proof records
- print/work packet records

## Core Tables

### `order_operation`

**Purpose**

Primary operational record for one business order’s active internal fulfillment workflow.

**Grain**

One row per normalized business order per operational fulfillment attempt.

**Locked interpretation**

- this is not one forever-row per business order
- it is one operational work cycle / fulfillment attempt
- only one active `order_operation` should normally exist per order per route at a time
- retries or failed fulfillment recovery should create a new attempt rather than overwrite history

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | Cart Titan / Ymir-generated | Stable primary identifier for the operational record |
| `external_order_ref` | `text` | Channel order payload | Native storefront order identifier |
| `storefront_code` | `text` | Ymir storefront mapping | Storefront/source identifier such as WooCommerce or Shopify store code |
| `channel_code` | `text` | Ymir channel mapping | Commercial channel identity such as ecommerce or wholesale |
| `route_code` | `text` | Ymir route classification | Operational route type such as `pickup_lekki` or `standard_delivery` |
| `current_status` | `text` | Cart Titan workflow | Current operator-facing workflow status |
| `payment_state` | `text` | Channel payment + Ymir normalization | Operational payment condition such as `hold`, `cleared`, `failed` |
| `is_actionable` | `boolean` | Derived workflow rule | Whether the order belongs in the working queue |
| `customer_ref` | `text` | Channel/Ymir normalized customer identity | Stable customer reference for this order |
| `customer_name_snapshot` | `text` | Channel order payload | Customer name as seen at order time |
| `currency_code` | `text` | Channel order payload | Order currency |
| `order_total_amount` | `numeric(12,2)` | Channel order payload | Final commercial order total |
| `checkout_delivery_charge_amount` | `numeric(12,2)` | Channel checkout/order payload | Delivery amount shown to and charged from the customer at checkout |
| `placed_at` | `timestamp` | Channel order payload | When the customer placed the order |
| `payment_cleared_at` | `timestamp` | Ymir payment normalization | When the order became payment-cleared/actionable |
| `latest_operational_event_at` | `timestamp` | Derived from fulfillment events | Most recent workflow event time for queue sorting |
| `odoo_sale_order_ref` | `text` | Odoo sync result | Linked Odoo sale order reference when created |
| `odoo_delivery_ref` | `text` | Odoo sync result | Linked outbound/delivery record when relevant |
| `created_at` | `timestamp` | System-generated | Row creation time |
| `updated_at` | `timestamp` | System-generated | Row last mutation time |

**Locked rules**

- `current_status` is operator-facing state, not the only history source
- `latest_operational_event_at` should drive queue sort, not raw storefront order numbering
- `is_actionable = false` while payment is unresolved

### `order_operation_line`

**Purpose**

Operational line-item snapshot used for printed slips, QC, and handover integrity.

**Grain**

One row per order line per `order_operation`.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | Cart Titan / Ymir-generated | Stable primary key for the line snapshot |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `external_line_ref` | `text` | Channel line payload | Native storefront line identifier when available |
| `product_ref` | `text` | Ymir product identity mapping | Stable product/variant reference |
| `sku` | `text` | Channel/Ymir product snapshot | SKU snapshot used operationally |
| `product_name_snapshot` | `text` | Channel line payload | Product title at time of order |
| `variant_name_snapshot` | `text` | Channel line payload | Variant label at time of order |
| `quantity_ordered` | `integer` | Channel line payload | Ordered quantity |
| `unit_price_amount` | `numeric(12,2)` | Channel line payload | Unit price snapshot |
| `line_total_amount` | `numeric(12,2)` | Channel line payload | Extended line total snapshot |
| `requires_qc_attention` | `boolean` | Derived or operator-updated | Whether the line is flagged during QC |
| `created_at` | `timestamp` | System-generated | Row creation time |

### `fulfillment_route`

**Purpose**

Reference/config table for operational route types.

**Grain**

One row per route code.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `route_code` | `text` | Config | Stable route identifier |
| `route_name` | `text` | Config | Human-readable route name |
| `handover_mode` | `text` | Config | High-level handover family such as `pickup`, `locker`, `provider_dispatch` |
| `requires_provider_assignment` | `boolean` | Config | Whether a provider assignment is needed before handover |
| `requires_pickup_proof` | `boolean` | Config | Whether pickup/collection proof is mandatory |
| `requires_dispatch_proof` | `boolean` | Config | Whether dispatch proof is mandatory |
| `is_active` | `boolean` | Config | Whether the route is currently active |

### `provider`

**Purpose**

Reference/config table for logistics providers and operator-selectable handover targets.

**Grain**

One row per provider.

**Locked interpretation**

- `Fez` may be the first live provider seam
- but this table is intentionally provider-agnostic
- assignment and status-update flows must depend on configured providers, not hardcoded provider branches

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `provider_code` | `text` | System-generated at create, then locked | Stable provider identifier |
| `provider_name` | `text` | Config | Human-readable provider name |
| `provider_mode` | `text` | Controlled config | `manual_update`, `sheet_update`, `provider_form`, `api`, `in_house` |
| `is_active` | `boolean` | Config | Whether the provider can currently be assigned |
| `supports_api` | `boolean` | Config | Whether provider-originated updates can arrive by API/webhook |
| `requires_manual_update` | `boolean` | Config | Whether internal follow-up is expected after handover |
| `default_cost_policy` | `text` | Controlled config | How estimated cost is determined, such as `provider_quote`, `rate_card`, `customer_checkout` |
| `notes` | `text` | Config | Optional operational note about the provider |

### `provider_allowed_route`

**Purpose**

Join table for which providers may serve which operational routes.

**Grain**

One row per provider per allowed route.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `provider_code` | `text` | Config | Foreign key to `provider` |
| `route_code` | `text` | Config | Foreign key to `fulfillment_route` |

### `route_proof_policy`

**Purpose**

Config table defining what proof types are required or optional for a route.

**Grain**

One row per route proof policy.

**Locked interpretation**

- proof is configurable by route/location
- this table should define the minimum proof rule instead of hardcoding one global proof style

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `route_code` | `text` | Config | Foreign key to `fulfillment_route` |
| `required_proof_types` | `jsonb` | Config | Required proof types such as `collector_identity`, `staff_confirmation`, `signature` |
| `optional_proof_types` | `jsonb` | Config | Optional proof types such as `photo`, `qr_scan`, `provider_pod` |
| `minimum_required_count` | `integer` | Config | Minimum number of proof items that must be satisfied |
| `is_active` | `boolean` | Config | Whether this proof policy is currently active |

## Checkout Delivery Configuration Tables

These tables exist so legacy Woo snippet logic can be converted into explicit backend-owned configuration.

The first migration source is:

- TRR active snippet `shipping options 2`

Reference:

- [Cart Titan TRR Shipping Options 2 Extraction And Normalization Spec](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_TRR_Shipping_Options_2_Extraction_And_Normalization_Spec.md:1)

### `fulfillment_method`

**Purpose**

Reference/config table for customer-facing fulfillment method families.

**Grain**

One row per fulfillment method code.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `fulfillment_method_code` | `text` | Config | Stable method code such as `delivery`, `store_pickup`, `provider_pickup`, `locker_pickup` |
| `display_name` | `text` | Config | Human-readable name |
| `is_active` | `boolean` | Config | Whether the method can currently be offered |
| `selection_group` | `text` | Config | Optional grouping such as `pickup` or `delivery` |

### `service_level`

**Purpose**

Reference/config table for delivery service tiers.

**Grain**

One row per service level code.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `service_level_code` | `text` | Config | Stable code such as `same_day`, `standard`, `extended` |
| `display_name` | `text` | Config | Customer-facing display name |
| `sort_order` | `integer` | Config | UI sort hint |
| `is_active` | `boolean` | Config | Whether the tier can currently be quoted |

Important:

- these service levels apply to `delivery`
- they do not automatically apply to pickup methods

### `service_level_sla_policy`

**Purpose**

Explicit SLA configuration for a delivery service level without baking timing into the code itself.

**Grain**

One row per service level policy window.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable SLA policy row id |
| `service_level_code` | `text` | Config | Parent service level |
| `estimated_min_days` | `integer` | Config | Lowest published ETA in days |
| `estimated_max_days` | `integer` | Config | Highest published ETA in days |
| `effective_from` | `timestamp` | Config | Optional start time |
| `effective_to` | `timestamp` | Config | Optional end time |

### `delivery_area`

**Purpose**

Canonical destination-area table used for route eligibility and delivery pricing.

**Grain**

One row per canonical delivery area per store.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `delivery_area_code` | `text` | Config | Stable area code |
| `store_code` | `text` | Config | Storefront scope such as `trr` or `uby` |
| `state_code` | `text` | Config | State scope such as `LA` |
| `city_label` | `text` | Config | Canonical city/area display label |
| `zone_group_code` | `text` | Config | Optional grouping such as `lagos_mainland` or `lagos_island` |
| `is_active` | `boolean` | Config | Whether area is currently serviceable |

### `delivery_area_alias`

**Purpose**

Alias table for matching free-text Woo/customer locality inputs to canonical delivery areas.

**Grain**

One row per alias per canonical delivery area.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable alias row id |
| `delivery_area_code` | `text` | Config | Parent canonical area |
| `alias_text` | `text` | Legacy snippet / config | Allowed matching alias such as `vi` or `ajao` |
| `alias_type` | `text` | Config | `exact`, `legacy`, `ambiguous`, `deprecated` |
| `is_active` | `boolean` | Config | Whether alias remains valid |

Important:

- ambiguous aliases must not silently finalize delivery pricing
- they may only produce customer choice suggestions or operational review

### `delivery_route_eligibility`

**Purpose**

Explicit rule table for which fulfillment/service combinations are allowed for a destination area.

**Grain**

One row per store + area + fulfillment method + service level combination.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable eligibility row id |
| `store_code` | `text` | Config | Storefront scope |
| `delivery_area_code` | `text` | Config | Canonical destination area |
| `fulfillment_method_code` | `text` | Config | Delivery, store pickup, provider pickup, or locker pickup |
| `service_level_code` | `text` | Config | Service tier when relevant; nullable for non-delivery methods |
| `is_allowed` | `boolean` | Config | Whether this path may be quoted |
| `source_note` | `text` | Migration note | Legacy snippet/source hint during migration |

Important:

- `lagos_fallback` should not be modeled as a fake delivery area row
- fallback behavior should be stored as a rule layer applied only when no canonical or exact non-ambiguous alias resolves

### `delivery_fallback_rule`

**Purpose**

Explicit fallback behavior when no delivery area resolves but a broader destination rule still allows quoting.

**Grain**

One row per store + state + fulfillment method + service level fallback.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable fallback rule id |
| `store_code` | `text` | Config | Storefront scope |
| `state_code` | `text` | Config | State scope such as `LA` |
| `fulfillment_method_code` | `text` | Config | Usually `delivery` |
| `service_level_code` | `text` | Config | Fallback service level |
| `customer_charge_amount` | `numeric(12,2)` | Config | Fallback delivery charge |
| `currency_code` | `text` | Config | Usually `NGN` |
| `requires_unresolved_area` | `boolean` | Config | Safety guard so fallback cannot override a resolved area |
| `source_note` | `text` | Migration note | Legacy snippet/source hint during migration |

### `same_day_eligibility_policy`

**Purpose**

Explicit policy record for time-gated same-day availability.

**Grain**

One row per store or service-level policy scope.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable policy id |
| `store_code` | `text` | Config | Storefront scope |
| `service_level_code` | `text` | Config | Usually `same_day` |
| `timezone_name` | `text` | Config | Timezone such as `Africa/Lagos` |
| `weekday_numbers` | `jsonb` | Config | Allowed ISO weekday numbers |
| `cutoff_time_local` | `text` | Config | Local cutoff such as `11:00` |
| `effective_from` | `timestamp` | Config | Optional start time |
| `effective_to` | `timestamp` | Config | Optional end time |

### `delivery_price_rule`

**Purpose**

Explicit customer-facing delivery charge table.

**Grain**

One row per store + area + fulfillment method + service level + pricing window.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable pricing rule id |
| `store_code` | `text` | Config | Storefront scope |
| `delivery_area_code` | `text` | Config | Canonical destination area |
| `fulfillment_method_code` | `text` | Config | Fulfillment method scope |
| `service_level_code` | `text` | Config | Nullable for pickup modes without service tiers |
| `customer_charge_amount` | `numeric(12,2)` | Config | Checkout delivery charge shown to the customer |
| `currency_code` | `text` | Config | Usually `NGN` |
| `priority` | `integer` | Config | Rule precedence when multiple rules could match |
| `effective_from` | `timestamp` | Config | Optional start time |
| `effective_to` | `timestamp` | Config | Optional end time |
| `source_note` | `text` | Migration note | Legacy snippet/source hint during migration |

Important:

- one row represents one allowed area + fulfillment method + service level price
- do not model this as one row with nullable price columns for every service level

## Event And Workflow Tables

### `fulfillment_event`

**Purpose**

Append-friendly operational history for every meaningful transition or action.

**Grain**

One row per workflow event.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable event identifier |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `event_type` | `text` | Cart Titan / Ymir workflow | Machine-readable event code |
| `from_status` | `text` | Workflow engine | Previous operator-facing status when relevant |
| `to_status` | `text` | Workflow engine | New operator-facing status when relevant |
| `actor_type` | `text` | User/system context | `user`, `system`, `provider`, `channel`, `odoo` |
| `actor_ref` | `text` | User/system context | User id or system/provider reference |
| `note` | `text` | User/system | Optional contextual note |
| `occurred_at` | `timestamp` | Event creation | When the event happened |

**Examples**

- `payment_cleared`
- `routed`
- `slip_printed`
- `sent_to_qc`
- `qc_rework_requested`
- `ready`
- `provider_assigned`
- `dispatched`
- `pickup_completed`
- `delivery_exception`
- `completed`

**Status distinction**

- `delivered` or `pickup_completed` should mean a real final fulfillment outcome
- `completed` should be treated only as a derived business-close state when the route outcome is final
- channel statuses such as WooCommerce `completed` must not be copied blindly as proof of delivery truth

## QC Tables

### `quality_check`

**Purpose**

First-class QC record attached to an operational order.

**Grain**

One row per QC attempt.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable QC record identifier |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `qc_result` | `text` | QC workflow | `passed`, `failed`, `hold` |
| `qc_reason_code` | `text` | QC operator | Structured reason such as `wrong_item` or `packaging_issue` |
| `qc_note` | `text` | QC operator | Human explanation of the QC outcome |
| `checked_by` | `text` | User identity | QC operator reference |
| `checked_at` | `timestamp` | QC workflow | QC completion time |
| `resolved_at` | `timestamp` | Workflow update | Resolution time if a failed/held QC later clears |

## Provider And Handover Tables

### `provider_assignment`

**Purpose**

Operational record of who was assigned to carry or fulfill the order handover.

**Grain**

One row per provider assignment attempt.

**Locked interpretation**

- this table is append-only history
- reassignment creates a new row
- current active assignment is derived, not achieved by overwriting the old assignment row
- `provider_code` must remain provider-agnostic and config-backed
- the schema must not be `Fez`-shaped even if `Fez` is the first live reference seam

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable provider assignment id |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `provider_code` | `text` | Provider config | Assigned provider identifier |
| `provider_mode` | `text` | Provider config | Mirrors provider config such as `manual_update`, `sheet_update`, `provider_form`, `api`, `in_house` |
| `assignment_status` | `text` | Workflow | `assigned`, `accepted`, `rejected`, `reassigned`, `cancelled` |
| `assigned_by` | `text` | User identity | Internal operator who made the assignment |
| `assigned_at` | `timestamp` | Workflow | Assignment time |
| `provider_reference` | `text` | Provider runtime / manual input | Native provider job/tracking reference |
| `estimated_delivery_cost_amount` | `numeric(12,2)` | Provider quote / ops input | Estimated internal provider-side delivery cost at assignment time |
| `actual_delivery_cost_amount` | `numeric(12,2)` | Provider callback / ops confirmation | Final internal provider-side delivery cost once confirmed |
| `actual_delivery_cost_confirmed_at` | `timestamp` | Provider callback / ops confirmation | When the actual delivery cost became confirmed |
| `note` | `text` | Operator/system | Assignment note or exception context |

### `provider_status_update`

**Purpose**

Append-only history of provider-side delivery-status updates, regardless of whether the update came from:

- provider API
- provider form submission
- internal staff manual update

**Grain**

One row per delivery-status update event.

**Locked interpretation**

- this table is append-only history
- it preserves source-of-update explicitly
- it is not replaced by overwriting the parent `provider_assignment`
- current delivery state can be derived from the latest valid update plus internal workflow rules
- it is the generalized successor to the older Fez pattern of:
  - provider status
  - status source
  - provider order/reference id
  - manual fallback after missing webhook updates
- `Fez` is only the first adapter/reference seam
- later providers must fit this same table without schema branching

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable provider status update identifier |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `provider_assignment_id` | `uuid` | Foreign key to `provider_assignment` | Related provider assignment |
| `provider_code` | `text` | Provider config / assignment | Provider identity at time of update |
| `update_source_type` | `text` | Workflow/system | `provider_api`, `provider_form`, `internal_manual` |
| `submitted_by_ref` | `text` | Provider/system/user | Provider reference, user id, or system actor identifier |
| `submitted_by_display` | `text` | Provider/system/user | Human-readable actor name where available |
| `provider_status_code` | `text` | Provider/manual input | Raw provider-side status such as `picked_up`, `in_transit`, `delivered`, `failed_attempt`, `returned` |
| `mapped_internal_status` | `text` | Mapping rule | Normalized internal state such as `assigned_to_provider`, `dispatched`, `delivered`, `delivery_exception`, `returned` |
| `status_note` | `text` | Provider/manual input | Human explanation or exception note |
| `actual_delivery_cost_amount` | `numeric(12,2)` | Provider/manual input | Actual delivery cost if this update confirms it |
| `submitted_at` | `timestamp` | Workflow/system | When the update was submitted/received |
| `ingested_at` | `timestamp` | System | When BuyBetter accepted the update into the system |

Reference seam:

- [buybetter-fez-admin-tools.php](/Users/kamsi/Downloads/odoo1/buybetter-fez-admin-tools/buybetter-fez-admin-tools.php:16)
- [fez-logistics-ops-playbook.md](/Users/kamsi/Downloads/odoo1/docs/fez-logistics-ops-playbook.md:30)

### `handover_record`

**Purpose**

Explicit custody-transfer record between BuyBetter and the next party.

**Grain**

One row per handover event.

**Locked interpretation**

- this table records the custody-transfer moment
- it is intentionally separate from proof capture
- one handover may have one or more linked proof records

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable handover identifier |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `handover_mode` | `text` | Workflow | `pickup`, `locker`, `provider_dispatch` |
| `handover_party_type` | `text` | Workflow/config | `customer`, `provider`, `store_staff`, `locker_agent` |
| `handover_party_ref` | `text` | Workflow/provider/manual input | Identity or reference for the receiving party |
| `handover_status` | `text` | Workflow | `ready`, `completed`, `failed`, `reversed` |
| `handed_over_by` | `text` | User identity | Internal user who completed the handover |
| `handed_over_at` | `timestamp` | Workflow | Handover completion time |
| `note` | `text` | Operator | Optional handover note |

## Proof Tables

### `fulfillment_proof`

**Purpose**

Typed proof record for pickup, dispatch, locker, or delivery events.

**Grain**

One row per proof artifact or confirmation.

**Locked interpretation**

- proof is typed and configurable by route/location
- pickup proof is mandatory in Phase 1
- every pickup must include collector identity, staff confirmation, timestamp, and one proof method such as signature, OTP, or QR

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable proof identifier |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Parent operational order |
| `handover_record_id` | `uuid` | Optional foreign key to `handover_record` | Related handover when applicable |
| `proof_type` | `text` | Workflow/config | `signature`, `otp`, `qr_scan`, `photo`, `manifest_ack`, `staff_confirmation` |
| `proof_status` | `text` | Workflow | `pending`, `captured`, `invalidated` |
| `proof_value_text` | `text` | Workflow/manual input | Text proof payload such as OTP code or signer name |
| `proof_asset_url` | `text` | Storage seam | Attachment reference when proof is an image/file |
| `captured_by` | `text` | User/system/provider | Who captured the proof |
| `captured_at` | `timestamp` | Workflow | When proof was captured |
| `note` | `text` | Operator/system | Optional proof note |

## Printing Tables

### `print_batch`

**Purpose**

Traceable record of printed work packets and manifests.

**Grain**

One row per print batch action.

**Locked interpretation**

- printing is first-class Phase 1 operational behavior
- this table exists because printed packets/manifests are part of the real daily workflow
- reprints should remain traceable rather than invisible
- queue-driven batch printing should be supported from `Needs Printing`

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `id` | `uuid` | System-generated | Stable print batch identifier |
| `batch_type` | `text` | Workflow | `daily_slip_run`, `route_slip_run`, `provider_manifest`, `single_order_slip`, `reprint_run` |
| `route_code` | `text` | Optional route context | Route grouping when relevant |
| `provider_code` | `text` | Optional provider context | Provider grouping when relevant |
| `printed_by` | `text` | User identity | Operator who triggered the print |
| `printed_at` | `timestamp` | Workflow | When the batch was printed |
| `document_count` | `integer` | Derived | Number of printed order documents/manifests |
| `note` | `text` | Operator | Optional print note |

### `queue_bucket_membership`

**Purpose**

Optional derived/read-model shape that explains which work queue an order belongs to for the operator UI.

**Grain**

One derived row per active `order_operation` per visible queue bucket.

**Locked interpretation**

- this should usually be a derived view or API projection, not a manually edited source-of-truth table
- queue buckets are work buckets, not raw statuses
- multiple internal statuses may map into one queue bucket

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `order_operation_id` | `uuid` | Derived from workflow state | Operational order shown in a queue |
| `queue_bucket` | `text` | Derived mapping rule | `needs_printing`, `ready_to_pack`, `picked`, `ready`, `needs_resolution`, `closed`, `finance_review` |
| `sort_at` | `timestamp` | Derived | Sort key, usually based on latest operational recency or queue-specific event time |
| `is_visible_for_role` | `boolean` | RBAC-aware derivation | Whether the bucket should be exposed for the requesting role |

### `print_batch_item`

**Purpose**

Link table for which operational orders were included in a print batch.

**Grain**

One row per included order per print batch.

| Column | Type | Source | Meaning |
| --- | --- | --- | --- |
| `print_batch_id` | `uuid` | Foreign key to `print_batch` | Parent print batch |
| `order_operation_id` | `uuid` | Foreign key to `order_operation` | Included operational order |

## Derived Views And Rules

These should be derived, not treated as primary data tables:

- default actionable queue
- queue bucket membership for `Orders`
- route-specific queue views
- overdue/exception queues
- customer-facing simplified status
- delivery margin / cost-variance reporting

Derived queue rule:

- sort by `latest_operational_event_at`
- not by raw storefront order number

Derived delivery-cost rule:

- `Checkout Delivery Charge` is an order-level commercial snapshot
- `Actual Delivery Cost` is a fulfillment-attempt / provider-assignment operational fact
- Odoo should receive them as separate values, not one overwritten field

## Recommended Phase 1 Constraints

1. `payment_hold` orders must not be actionable
2. `picked` must not progress to provider dispatch or pickup handover without QC pass
3. route type must exist in `fulfillment_route`
4. pickup-oriented routes must be able to store proof without abusing delivery-only fields
5. every meaningful transition should create a `fulfillment_event`
6. provider assignment history should not be overwritten silently; reassignment should create a new assignment row or explicit reassignment event
7. provider-side status updates must preserve source-of-update and remain append-only
8. queue bucket derivation must exclude terminal orders from live work buckets unless unresolved work remains

## Locked Review Answers

The current schema review locks these answers:

1. `order_operation` grain is one fulfillment attempt / work cycle
2. `provider_assignment` should be immutable history rows
3. `handover_record` and `fulfillment_proof` should stay separate
4. `print_batch` should remain first-class in Phase 1
5. pickup proof should be configurable, but mandatory
6. `payment_hold` rows remain visible but not actionable
7. provider-originated updates and internal manual updates both belong in the model, with explicit source attribution

## Remaining Implementation Questions

These remain open for implementation detail planning:

1. whether QC should later support per-line discrepancy rows
2. whether proof assets should live as URLs only or through a richer attachment seam
3. whether same-day delivery and standard delivery need different default proof policies
