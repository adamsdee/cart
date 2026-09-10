# Cart Titan RBAC Contract

Date: 2026-07-12

## Purpose

This document locks the Phase 1 role and permission model for `Cart Titan`.

It answers one practical question before implementation:

- which user types exist?
- what can each one see?
- what can each one do?
- what must stay blocked?

This is the operator-facing RBAC contract for `Cart Titan`.
It is separate from:

- `Ymir Ops UI` RBAC
- `Odoo` business roles
- storefront customer permissions

## Boundary

`Cart Titan` is the internal commerce-operations application for:

- order processing
- quality control
- dispatch / provider assignment
- pickup handover
- delivery exception handling

It is not:

- the storefront admin
- the ERP
- the finance system
- a full provider portal in Phase 1

So roles here should be operational, not editorial or ERP-shaped.

Important Phase 1 clarification:

- internal staff roles are defined here
- external providers are not modeled as normal internal staff roles
- but providers may still submit delivery updates through a lightweight provider submission seam
- that seam must preserve source attribution so the system can distinguish:
  - internal manual update
  - provider form update
  - provider API / webhook update

## Phase 1 Roles

Locked Phase 1 roles:

- `order_processor`
- `order_processing_lead`
- `qc_operator`
- `logistics_coordinator`
- `logistics_tracker`
- `logistics_lead`
- `finance_officer`
- `finance_lead`
- `head_ops`

Important extensibility rule:

- `Fez` is only the first provider/reference seam
- this role model is not `Fez`-only
- more providers and more operator lanes may be added later without changing the core split between:
  - order processing
  - order-processing approval
  - QC
  - logistics coordination
  - logistics tracking
  - finance review
  - lead / escalation

Recommended interpretation:

- `order_processor`
  - picks the next actionable orders
  - prints slips
  - moves orders into the QC lane

- `order_processing_lead`
  - supervises the order-processing lane
  - approves simple pre-handover cancellation decisions
  - owns frontline intake quality for customer-requested corrections before they escalate into finance or logistics exception handling

- `qc_operator`
  - checks packed orders
  - marks the order ready or returns it for rework
  - records QC reasons and notes

- `logistics_coordinator`
  - assigns provider or pickup handover lane
  - records the internal handover to provider / pickup flow
  - owns the moment custody leaves BuyBetter

- `logistics_tracker`
  - follows up after handover for non-API or partially integrated providers
  - records provider-side status updates
  - records final provider-side actual delivery cost where applicable
  - keeps the after-handover trail current and auditable

- `logistics_lead`
  - can do all normal logistics actions
  - can reassign, reopen, and resolve dispatch-side exceptions
  - oversees both the coordinator and tracker lanes

- `finance_officer`
  - reviews payment evidence and settlement posture
  - checks payment/provider references for money-changing cases
  - flags mismatches, missing references, and manual finance review needs
  - does not finalize refunds unless explicitly widened later

- `finance_lead`
  - owns finance-side refund authority in Phase 1
  - can review payment evidence, settlement state, and refundability posture
  - can approve or initiate refund actions where policy allows
  - oversees finance-side resolution of payment mismatches and settlement exceptions

- `head_ops`
  - full operational control
  - escalation role for sensitive overrides and dispute resolution

## Core Permissions

Recommended permission keys:

- `queue.read`
- `order.read`
- `print_batch.create`
- `order.pack.mark`
- `qc.perform`
- `provider.assign`
- `handover.record`
- `provider_status.update`
- `proof.capture`
- `delivery_cost.record`
- `exception.manage`
- `resolution.case.create`
- `cancellation.approve`
- `exchange.approve`
- `payment_status.read`
- `settlement_status.read`
- `payment_reference.read`
- `payment_verification.review`
- `refund.initiate`
- `refund.approve`
- `override.reopen`
- `admin.settings`

## Role Matrix

| Role | Can See | Can Do | Must Not Do |
| --- | --- | --- | --- |
| `order_processor` | actionable queues, order details, line items, route type, print batches, packing slips, high-level payment status needed to decide actionability | print slips, send order to QC, add internal notes, open cancellation/exchange/replacement/redelivery cases from customer or internal requests | mark final QC-ready state, approve cancellation, approve exchange, assign provider, record delivery proof, initiate refund, see settlement controls, reopen closed exceptions |
| `order_processing_lead` | everything order_processor sees, plus frontline correction queues and simple pre-handover cancellation review context | approve or reject simple pre-handover cancellation cases, review frontline exchange requests, escalate cases into finance/logistics exception lanes | execute provider-side refund, override post-handover logistics truth, alter finance settlement truth directly |
| `qc_operator` | waiting-for-QC queue, order details, line items, prior notes, print artifacts | mark ready, request rework, record QC reason, record QC note | assign provider, dispatch order, initiate refund, reopen delivered/cancelled orders |
| `logistics_coordinator` | ready queue, provider-ready queue, pickup queue, current provider roster | assign provider, record handover, capture handover proof, create dispatch manifest / batch, record who physically received the order from BuyBetter | change packed/QC history, choose the customer route mode, enter late provider delivery outcome as the authoritative follow-up record, initiate refund |
| `logistics_tracker` | assigned-dispatch queue, in-flight orders, provider status history, cost fields, exception queue | record provider status updates, mark delivered / delivery_exception / returned based on provider update, enter actual delivery cost, add follow-up notes, keep post-handover timeline current | assign provider initially, alter QC history, backdate handover, initiate refund |
| `logistics_lead` | all logistics queues and records, provider performance and delay dashboards, payment/refund visibility when logistics context matters | all normal logistics actions, reassignment, exception resolution, reopen for controlled rework, escalate money-changing cases to finance | change system settings unless explicitly allowed, act as default finance refund authority |
| `finance_officer` | payment status, settlement status, payment references, mismatch queues, refund-review cases, order-level money context | review payment evidence, flag mismatch or missing references, mark manual finance review, add finance notes | approve final refund, change logistics workflow, assign provider, alter QC history |
| `finance_lead` | everything finance_officer sees, plus privileged money-changing cases and settlement exceptions | initiate or approve refund, resolve payment-reference mismatch, resolve settlement exception, mark manual finance review complete | change logistics workflow unless separately granted |
| `head_ops` | all operational queues and records, exception dashboards, provider performance views, finance-sensitive resolution context | full operational override, final cross-team escalation authority, sensitive close/reopen actions | direct platform/admin configuration unless separately granted |

## Queue Ownership

These queue owners define who can progress work by default. Other roles may still view records when their role matrix allows audit or escalation visibility.

| Queue / State | Primary Owners | Default Actions |
| --- | --- | --- |
| `Needs Printing` | OP, order processing lead | print slip, mark picked / ready to pack, open issue case |
| `Ready to Pack` | OP, order processing lead | pack order, send to QC, add packing note |
| `Waiting for QC` | QC, OP lead | mark ready, return for rework, record QC note |
| `Ready` | Logistics coordinator, logistics lead | assign provider, record pickup handover, record provider handover |
| `In Progress` | Logistics tracker, logistics lead | record provider update, record delivery cost, mark delivered / exception |
| `Exceptions` / `Needs Resolution` | OP lead, logistics lead, CS, finance where money is involved | resolve, reopen, escalate, request refund review |
| `Completed` | OP, Logistics, CS | view audit, customer follow-up; no default stock-moving action |
| `Cancelled` | CS, logistics lead, finance, OP lead | view source reason, refund review, confirm no handover |
| `Returned` | Logistics, CS, finance | review return, create refund/exchange case, close return audit |
| `Refunded` | Finance, head ops | verify refund evidence, close money case |
| `Closed` | OP lead, logistics lead, finance, head ops | view resolution audit, controlled reopen only if explicitly permitted |

Important rule:

- terminal queue actions should be mostly read/review actions
- reopening a terminal record is an exception action, not normal queue progression
- payment-pending cancelled records can remain searchable, but they must not appear in payment-cleared print, pack, QC, or handover queues

## Default Queue Visibility

### `order_processor`

Default working queue:

- payment-cleared
- actionable
- not yet packed

Should not default to:

- payment-hold
- QC failed
- delivered history
- provider exception backlog

### `qc_operator`

Default working queue:

- `picked`
- rework items should be visible through notes / filters rather than a giant separate permanent queue

Should not default to:

- raw new orders
- provider dispatch backlog

### `order_processing_lead`

Default working queue:

- requested cancellation cases
- pre-handover simple-stop review queue
- frontline exchange/replacement requests awaiting triage

Should not default to:

- provider dispatch backlog
- settlement-exception backlog
- final delivered-history archive

### `logistics_coordinator`

Default working queue:

- `ready`
- pickup-handover queue
- provider-assignment queue

Should not default to:

- unpaid orders
- pre-pack queue

### `logistics_tracker`

Default working queue:

- `in_progress`
- delivery follow-up queue
- dispatch exception queue

Should not default to:

- unpaid orders
- pre-pack queue
- pre-handover queue

### `logistics_lead`, `finance_officer`, `finance_lead`, and `head_ops`

Can access:

- all queues
- operational exception views
- reopened or stuck records
- refund / dispute surfaces if enabled
- finance review surfaces where applicable

## Packed / QC / Handover Flow By Role

Locked Phase 1 operational split:

1. `order_processor`
   - prints slip
   - ensures order is packed
   - sends the order to QC

2. `qc_operator`
   - checks contents against order lines / packet
   - either:
     - returns the order for rework, or
     - marks `ready`

3. `logistics_coordinator`
   - assigns provider or pickup flow
   - records handover
   - records handover proof

4. `logistics_tracker`
   - records after-handover provider updates
   - records final delivery status
   - records actual delivery cost if relevant

5. `logistics_lead` / `head_ops`
   - resolves exceptions
   - handles overrides

## Refund And Reversal Control

Locked recommendation for Phase 1:

- ordinary operators do not initiate refunds
- ordinary operators do not see refund entry actions
- refund initiation belongs only to privileged finance-aware roles

Recommended allowed roles:

- `finance_lead`
- `head_ops`

Recommended support/review role:

- `finance_officer`

Important correction:

- `logistics_lead` may see refund-related context when it affects delivery/exception handling
- but `logistics_lead` should not be the default final refund authority
- finance should own the money-changing decision lane unless the business explicitly grants a temporary operational override
- `order_processing_lead` may approve the operational stop decision for simple pre-handover cancellation, but does not become the refund authority by doing so

If the business later wants a narrower refund role, that should be added explicitly rather than overloaded into all operator roles.

## Cancellation And Exchange Intake Control

Locked recommendation for Phase 1:

- customers do not directly cancel inside the system
- customer contact starts an internal case
- `order_processor` can create the case
- `order_processing_lead` gates simple pre-handover cancellation approval

Operational reading:

1. customer reaches out through an external contact channel
2. `order_processor` opens the case in `Cart Titan`
3. `order_processing_lead` reviews whether it is still operationally stoppable
4. if money must move, finance takes the refund decision lane
5. if handover/dispatch has already happened, logistics/ops exception roles take over

Exchange intake follows the same posture:

- `order_processor` can open the case
- `order_processing_lead` can triage simple pre-handover exchange intent
- finance/logistics only enter when money or custody makes it necessary

## Payment Status And Settlement Visibility

Two separate financial facts should exist in the operator model:

1. `payment status`
   - whether the customer payment is:
     - pending
     - cleared
     - failed
     - refunded
     - partially refunded

2. `settlement status`
   - whether the money has actually settled to BuyBetter:
     - pending_settlement
     - settled
     - settlement_exception
     - manually_reconciled

Locked recommendation:

- `order_processor`
  - can see high-level `payment status`
  - cannot see settlement-control actions
- `finance_officer`
  - can see both `payment status` and `settlement status`
  - can see payment references and verification posture
- `finance_lead`
  - can see both `payment status` and `settlement status`
  - can act on refund-capable cases
- `head_ops`
  - may see both for escalation context

## Payment Integration Ownership

Locked recommendation:

- `Cart Titan` manages the workflow surface for payment-sensitive cases
- `Cart Titan` shows:
  - payment status
  - settlement status
  - payment-provider identity
  - refundability posture
- `Ymir` remains the runtime owner of gateway/provider integration seams

Why:

- gateway verification, webhook ingestion, reconciliation adapters, and replay-safe refund execution are integration-spine concerns
- those are the same kinds of concerns `Ymir` already owns for channels/providers
- `Cart Titan` should not become the low-level payment-adapter host just because it is the operator-facing resolution product

So the clean split is:

- `Cart Titan`
  - finance/ops visibility
  - review workflow
  - approval workflow
- `Ymir`
  - gateway/provider verification adapters
  - normalized payment-reference capture
  - refund-target execution where automation exists

## Delivery Cost Control

`Actual Delivery Cost` is operationally sensitive because it affects margin and provider accountability.

Locked recommendation:

- `logistics_tracker` may enter actual provider-side cost when the process requires manual entry
- `logistics_lead` and `head_ops` may correct or override it
- `order_processor` and `qc_operator` may view it only if the business wants cost transparency

Recommended Phase 1 default:

- visible to `logistics_coordinator`, `logistics_tracker`, `logistics_lead`, `head_ops`
- hidden from `order_processor` and `qc_operator`

## Provider Assignment Control

Locked recommendation:

- provider assignment belongs to logistics-coordination roles only
- QC and packing roles must not change provider assignment

Allowed:

- `logistics_coordinator`
- `logistics_lead`
- `head_ops`

Blocked:

- `order_processor`
- `qc_operator`
- `logistics_tracker`

## Pickup Proof Control

Pickup proof should be captured by the role actually handing over or supervising release.

Locked recommendation:

- `logistics_coordinator` can capture pickup or handover proof
- `logistics_lead` and `head_ops` can capture or correct it
- `order_processor` and `qc_operator` cannot finalize pickup proof

## Provider Follow-Up And Manual Update Control

This is the important logistics split for BuyBetter today.

Not all providers have APIs.
So after an order leaves BuyBetter, someone internal still needs to:

- follow up with the provider
- record delivery status updates
- record delay / failed-attempt updates
- record return or exception outcomes
- record the actual delivery cost

Locked recommendation:

- `logistics_coordinator`
  - owns assignment and handover
- `logistics_tracker`
  - owns post-handover provider follow-up and manual status entry
- `logistics_lead`
  - oversees both lanes

This mirrors the current real-world model while making it permanent and auditable.

Phase 1 rule:

- internal BuyBetter logistics staff must be able to update these statuses
- external providers must also have a lightweight way to submit status updates and final delivery cost

The important distinction is:

- internal logistics roles define who inside BuyBetter can see and edit
- provider-originated updates are a separate submission seam
- the system must preserve which source produced each update:
  - internal manual update
  - provider form submission
  - provider/API update

So provider-originated updates belong in Phase 1, but they are not modeled as normal internal staff roles.

## Exception Handling

Exceptions include:

- QC failure
- provider refusal
- delivery failure
- pickup no-show
- wrong-route assignment
- damaged package
- provider silent / late update
- disputed delivery outcome

Recommended handling:

- operators may record the exception they encounter
- only `logistics_lead` and `head_ops` can resolve high-risk exceptions that reopen workflow

## Print Control

Printing is first-class in Phase 1.

Allowed:

- `order_processor`
- `logistics_lead`
- `head_ops`

Optional:

- `qc_operator` may reprint a packet if the business wants that flexibility

Blocked:

- `logistics_coordinator` does not need print-batch creation by default
- `logistics_tracker` does not need print-batch creation by default

## Relationship To Odoo And Ymir Roles

These `Cart Titan` roles are not one-to-one copies of:

- `Odoo` roles
- `Ymir Ops UI` roles

That is intentional.

Why:

- `Odoo` roles are ERP/control oriented
- `Ymir Ops UI` roles are middleware/control-tower oriented
- `Cart Titan` roles are day-to-day fulfillment-operation oriented

## Locked Phase 1 Answer

Before this document, the various users and their exact actions/visibility were only implied in the roadmap.

Now the locked Phase 1 role model is:

- `order_processor`
- `qc_operator`
- `logistics_coordinator`
- `logistics_tracker`
- `logistics_lead`
- `head_ops`

with the action split defined above.
