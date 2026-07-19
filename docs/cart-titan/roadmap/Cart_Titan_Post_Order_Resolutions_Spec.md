# Cart Titan Post-Order Resolutions Spec

Date: `2026-07-12`

## Purpose

Define the first controlled post-order resolution model for `Cart Titan`.

This exists because BuyBetter currently handles too many after-order corrections manually:

- cancellations
- refunds
- replacements
- exchanges
- resend / redelivery cases

These should not remain improvised notes or silent order edits.

## Outcome

Build one `post-order resolutions` lane inside `Cart Titan`.

Use it to manage:

- cancellation
- refund
- replacement
- exchange
- redelivery
- payment verification / refund-target visibility for money-changing cases

Keep low-level reversal execution and system sync inside `Ymir`.

Keep stock / picking / outbound truth inside `Odoo`.

Important current-channel posture:

- customers do not directly cancel orders in-system in Phase 1
- customer-requested cancellations, exchanges, or similar corrections begin as internally opened cases
- the frontline entrypoint is the order-processing lane

## Boundary Lock

### `Cart Titan` owns:

- the operator-facing resolution workspace
- payment-reference visibility for operators and approvers
- payment status and settlement status visibility
- staff initiation and review actions
- approval / rejection / escalation states
- line-level resolution intent
- whether the request is:
  - simple
  - stoppable
  - already an exception
- linked follow-on operational work such as replacement or redelivery

### `Ymir` owns:

- payment-gateway verification and reconciliation adapters
- normalized payment reference capture from channel/provider payloads
- refund-target execution against the correct payment rail when automation is supported
- incoming cancellation/refund events from channels
- idempotent release / reversal execution
- outward status sync
- Odoo/channel orchestration
- retry safety and replay safety

### `Odoo` owns:

- sale order / picking state truth
- stock consequence truth
- downstream fulfillment reversal constraints

## Core Principle

Do not mutate order history invisibly.

Every corrective action should become an explicit resolution record with:

- type
- reason
- requester
- reviewer
- payment reference context where relevant
- outcome
- stock consequence
- financial consequence
- linked follow-on records

The request itself is not the same thing as approval or execution.

That matters especially for customer-contact-driven cancellation requests.

## Resolution Types

Phase 1 supported types:

- `cancellation`
- `refund`
- `replacement`
- `exchange`
- `redelivery`

### Interpretation

- `cancellation` = stop the order or affected lines before the operational lane is too far gone
- `refund` = reverse money and possibly availability impact, full or partial
- `replacement` = resend the same SKU or exact intended item because of damage/missing/wrong fulfillment
- `exchange` = replace with a different SKU or variant under controlled approval
- `redelivery` = attempt delivery again after failed or interrupted fulfillment

## Resolution Stage Model

Every resolution should also carry the stage in which it was opened:

- `pre_handover`
- `post_handover`
- `delivered`
- `closed_history`

Operational meaning:

- `pre_handover` can often still reverse cleanly
- `post_handover` is usually an exception path
- `delivered` usually means refund/replacement/exchange, not simple cancellation
- `closed_history` means the order is no longer operationally active and only controlled correction is allowed

## Proposed Objects

### `resolution_case`

Primary record for one post-order corrective request.

One row per request, not one row per order forever.

Recommended fields:

- `id`
- `order_operation_id`
- `resolution_type`
- `resolution_stage`
- `current_status`
- `requested_by_actor_ref`
- `requested_by_actor_role`
- `request_source`
- `request_channel`
- `request_reason_code`
- `request_reason_note`
- `requires_approval`
- `approved_by_actor_ref`
- `approved_at`
- `rejected_by_actor_ref`
- `rejected_at`
- `customer_visible_outcome`
- `stock_effect_mode`
- `financial_effect_mode`
- `linked_follow_on_operation_ref`
- `external_reference`
- `created_at`
- `updated_at`

Recommended first `request_source` values:

- `customer_contact`
- `internal_issue`
- `qc_issue`
- `provider_exception`
- `finance_review`

Recommended first `request_channel` values:

- `whatsapp`
- `phone`
- `instagram`
- `email`
- `walk_in`
- `internal`

### `resolution_item`

Line-level shape for partial or item-specific cases.

Recommended fields:

- `id`
- `resolution_case_id`
- `order_operation_line_id`
- `product_ref`
- `sku_snapshot`
- `quantity_requested`
- `quantity_approved`
- `requested_outcome`
- `replacement_product_ref`
- `replacement_sku_snapshot`
- `price_difference_mode`
- `stock_effect_mode`
- `created_at`

### `resolution_event`

Append-only history of every meaningful resolution action.

Recommended fields:

- `id`
- `resolution_case_id`
- `event_type`
- `event_note`
- `actor_ref`
- `actor_role`
- `event_source`
- `created_at`

Examples:

- `request_opened`
- `review_started`
- `approved`
- `rejected`
- `execution_queued`
- `execution_succeeded`
- `execution_failed`
- `replacement_order_created`
- `redelivery_created`
- `closed`

### `resolution_execution_effect`

Explicit record of what system-side effect was attempted or completed.

Recommended fields:

- `id`
- `resolution_case_id`
- `effect_type`
- `effect_status`
- `target_system`
- `target_reference`
- `failure_reason`
- `created_at`
- `updated_at`

Examples:

- release hold in `Ymir`
- cancel external order state
- reflect refund state outward
- verify provider transaction reference
- trigger provider refund against the verified transaction
- create replacement fulfillment attempt
- create Odoo corrective record

### `payment_transaction_snapshot`

This should exist when the business needs to verify that money actually moved through a real rail and to identify the exact target for refund or financial review.

Recommended fields:

- `id`
- `order_operation_id`
- `payment_provider_code`
- `payment_method_code`
- `provider_transaction_ref`
- `provider_payment_id`
- `channel_transaction_ref`
- `merchant_reference`
- `amount_authorized`
- `amount_captured`
- `currency_code`
- `payment_status`
- `verification_status`
- `verified_at`
- `verification_source`
- `raw_reference_snapshot_json`
- `created_at`
- `updated_at`

Operational meaning:

- one order may have one or more payment snapshots
- the snapshot is not the gateway itself
- it is the durable internal record of:
  - which payment rail was used
  - which provider reference proves the payment
  - which reference a refund should target when refund automation exists

First-slice rule:

- do not let money-changing resolutions rely only on loose storefront status like `processing` or `completed`
- a refund-capable case should prefer a verified payment reference or explicitly fall back to manual finance review

## Status Model

Use one shared operator-facing status set for the case:

- `requested`
- `under_review`
- `approved`
- `rejected`
- `queued_for_execution`
- `executed`
- `execution_failed`
- `awaiting_follow_on_action`
- `closed`

### Meaning

- `requested` = opened but not yet reviewed
- `under_review` = staff or lead is actively deciding
- `approved` = decision made, but system or ops effect may still be pending
- `rejected` = denied with reason
- `queued_for_execution` = waiting on `Ymir` and/or downstream action
- `executed` = direct effect completed successfully
- `execution_failed` = safe retry or operator recovery is needed
- `awaiting_follow_on_action` = replacement, exchange, or redelivery has been approved and now needs the next operational step
- `closed` = no further action pending on this case

## Financial Effect Modes

Recommended first modes:

- `none`
- `full_refund`
- `partial_refund`
- `price_difference_required`
- `manual_review_required`

## Payment Verification And Refundability

This is a required part of the post-order resolution breadth.

Why:

- staff need to know whether the order really has a verified payment behind it
- refunds should target the exact provider transaction or merchant reference where possible
- cancellations and refunds need proof that the money rail exists before they are treated as clean financial reversals

Examples of what the team should be able to see on a money-changing case:

- payment status
- settlement status
- which provider handled the payment:
  - `paystack`
  - `seerbit`
  - `nomba`
  - bank transfer
  - wallet
- the exact provider transaction reference
- the merchant/order reference used at payment time
- whether the transaction has been:
  - seen
  - verified
  - matched confidently
  - flagged for manual finance review
- whether automated refund is possible on that rail

Recommended first states:

- `unverified`
- `verified`
- `mismatch`
- `missing_reference`
- `manual_finance_review_required`

Recommended settlement states:

- `pending_settlement`
- `settled`
- `settlement_exception`
- `manually_reconciled`

Recommended operator reading:

- `verified` means the system has a confident refund/financial target
- `mismatch` means the payment evidence conflicts with the order and money-changing action should not proceed casually
- `missing_reference` means there is no usable gateway reference yet
- `manual_finance_review_required` means ops can continue the case review, but finance-sensitive execution should not be automated

Recommended first refundability modes:

- `provider_refund_supported`
- `manual_refund_required`
- `not_refundable_from_provider`
- `unknown`

Important rule:

- refund approval is not the same thing as refund execution readiness
- an approved refund case may still wait on verified payment-reference evidence
- settlement status should be visible to finance-aware roles, but it should not block ordinary operational queue reading unless the business explicitly makes it a blocker

## Stock Effect Modes

Recommended first modes:

- `none`
- `release_sellability_hold`
- `return_quantity_after_confirmation`
- `allocate_replacement_quantity`
- `manual_stock_review_required`

## Resolution Rules By Type

### Cancellation

Use when the order or affected lines should be stopped.

First-slice rule:

- allow only if the order is still operationally stoppable
- if not stoppable, force exception review rather than silent cancel
- direct customer self-service cancellation is out of scope in Phase 1
- frontline staff open the case; the system still decides whether it can actually be cancelled

Likely stock effect:

- `release_sellability_hold`

Likely financial effect:

- `full_refund` or `partial_refund`

Payment note:

- if money must be returned, the case should surface the payment provider and verified refund target before execution

Approval note:

- `order_processing_lead` can approve the simple operational stop when the order is still pre-handover and non-exceptional
- `finance_lead` owns the refund decision when money must move
- `logistics_lead` or `head_ops` should own post-handover cancellation exceptions

### Refund

Use when money should be reversed, full or partial.

First-slice rule:

- support full-order and line-level partial refund shape
- do not assume every refund restores stock automatically

Payment note:

- refund should carry the target payment rail and transaction reference when known
- if not known, the case should move to explicit manual finance review rather than pretending automated refund is available

### Replacement

Use when BuyBetter should resend the same intended item.

First-slice rule:

- like-for-like only in the first proof
- create explicit linked follow-on operational work
- do not overwrite the original line history

### Exchange

Use when the replacement item differs from the original.

First-slice rule:

- support same-family variant swap first
- broader cross-SKU exchange can stay controlled/manual if needed

Operational note:

- `order_processor` can open the exchange case from customer contact or internal discovery
- `order_processing_lead` can triage simple pre-handover exchanges
- finance joins if there is a price delta
- logistics joins if custody has already left BuyBetter

### Redelivery

Use when the same order needs another delivery attempt after a failed route.

First-slice rule:

- keep it operationally separate from refund/replacement
- create a linked follow-on fulfillment attempt instead of mutating old dispatch history

## Linked Follow-On Work

Some approved cases should create new operational work instead of ending at approval.

Examples:

- approved replacement -> new fulfillment attempt for the replacement item
- approved redelivery -> new operational attempt for the same order
- approved exchange -> controlled follow-on replacement lane

This is why `awaiting_follow_on_action` exists.

## Entry Point And Approval Logic

Phase 1 entrypoint posture:

- `order_processor` is the default intake role for customer-contact-driven cancellation/exchange requests
- case creation should not be gated behind a lead
- approval/execution should be gated

Why:

- the business still needs immediate capture of the request inside the system
- if intake is blocked behind a lead, requests will drift back into WhatsApp memory and side notes
- but immediate state flips are unsafe because money, stock, and custody must still be checked

Recommended first approval split:

- simple pre-handover cancellation:
  - `order_processing_lead`
- refund decision:
  - `finance_lead`
- post-handover cancellation exception:
  - `logistics_lead` or `head_ops`
- simple pre-handover exchange:
  - `order_processing_lead`
- exchange with price delta:
  - `finance_lead`
- exchange after custody transfer:
  - `logistics_lead` or `head_ops`

## Approval Posture

Not every role should be able to finalize these.

Locked direction:

- ordinary operators may open or flag issues
- privileged roles approve sensitive money-changing or stock-changing resolutions

For payment-sensitive cases:

- approval roles should also see payment verification status
- approval roles should also see settlement status
- approval should surface whether the case is:
  - provider-refund capable
  - manual-refund only
  - reference-mismatched

Locked direction for finance roles:

- `finance_officer`
  - reviews payment evidence and settlement posture
  - flags mismatch / missing-reference / manual-finance-review cases
- `finance_lead`
  - owns refund approval/initiation in Phase 1
- `head_ops`
  - remains escalation/override, not the normal refund owner

This already aligns with the existing `Cart Titan` RBAC direction for refund initiation/approval.

## First-Slice Scope

In scope first:

1. cancellation case model
2. refund case model
3. like-for-like replacement model
4. redelivery model
5. payment-provider and transaction-reference visibility for refund/cancellation cases
6. Ymir release/reversal bridge for cancellation/refund
7. operator-facing case history and status visibility

Out of scope first:

- full RMA/returns platform
- inbound customer return logistics
- inspection/restock/disposal workflow
- complex cross-SKU exchange pricing engine
- automatic finance settlement logic

Still in scope first if lightweight:

- identifying the exact payment provider and refund target reference
- showing whether automated refund is possible on that rail

## Returns Posture

Returns are not a first-slice standalone resolution type.

Locked Phase 1 posture:

- post-delivery customer issues can still open:
  - refund
  - exchange
  - replacement
- but the full inbound physical return workflow remains a later workstream

So for now:

- `return` is not a top-level case type
- physical return collection, inspection, restock, and disposal are not fully modeled yet
- if a delivered exchange/refund later requires physical return handling, that should be tracked as follow-on operational context rather than pretending the full returns platform already exists

## Success Criteria

- staff stop improvising cancellations/refunds/replacements in notes
- every correction has a durable case record
- money-changing cases are tied to real payment evidence, not only storefront status
- cancellation/refund reversal is replay-safe
- replacements and redeliveries create explicit follow-on work
- order history remains understandable instead of silently rewritten
