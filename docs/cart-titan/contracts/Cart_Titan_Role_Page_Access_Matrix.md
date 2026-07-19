# Cart Titan Role Page Access Matrix

Date: `2026-07-13`

## Purpose

This document is the canonical Phase 1 access map for `Cart Titan`.

It answers three separate questions clearly:

- which roles exist
- which pages each role can see
- which actions each role can perform on those pages

This is the operational access contract for the product.
If frontend page gating, backend permissions, or seeded users drift from this document, that is a bug.

Related contracts:

- [Cart Titan RBAC Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_RBAC_Contract.md:1)
- [Cart Titan Information Architecture And Page Actions](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Information_Architecture_And_Page_Actions.md:1)

## Why `head_ops` Looked “Imperfect”

The backend role model itself was not the problem.

`head_ops` already has every permission, including:

- `admin.settings`

The drift was in the frontend:

- the `/settings` route gate allowed `admin.settings` or `head_ops`
- the account dropdown only showed `Settings` for `admin.settings`

So one surface used one access rule and another surface used a different one.

That is what “imperfect” meant:

- the product intent was correct
- the frontend page/access checks were duplicated
- duplicated checks drifted

Phase 1 rule now is simple:

- `head_ops` is allowed into `/settings`
- `head_ops` should see every operational page
- the same named access rule must be used everywhere the settings workspace is surfaced

## Pages

Locked Phase 1 pages:

- `Overview`
- `Orders`
- `Logistics`
- `Finance review`
- `Exports`
- `Settings`

## Permission-to-Page Gate

This is the effective page gate model:

| Page | Gate |
| --- | --- |
| `Overview` | authenticated user |
| `Orders` | `queue.read` |
| `Logistics` | any of `provider.assign`, `provider_status.update`, `handover.record`, `proof.capture` |
| `Finance review` | any of `payment_verification.review`, `payment_status.read`, `settlement_status.read`, `payment_reference.read`, `refund.initiate`, `refund.approve` |
| `Exports` | `queue.read` |
| `Settings` | any of `admin.settings`, `provider.settings.draft`, `provider.settings.approve`, `pricing.settings.draft`, `pricing.settings.approve`, `fulfillment.settings.draft`, `fulfillment.settings.approve`, or `head_ops` |

## Role-to-Page Visibility

| Role | Overview | Orders | Logistics | Finance review | Exports | Settings |
| --- | --- | --- | --- | --- | --- | --- |
| `order_processor` | yes | yes | no | no | yes | no |
| `order_processing_lead` | yes | yes | no | no | yes | no |
| `qc_operator` | yes | yes | no | no | yes | no |
| `logistics_coordinator` | yes | yes | yes | no | yes | no |
| `logistics_tracker` | yes | yes | yes | no | yes | no |
| `logistics_lead` | yes | yes | yes | no | yes | no |
| `finance_officer` | yes | yes | no | yes | yes | no |
| `finance_lead` | yes | yes | no | yes | yes | no |
| `head_ops` | yes | yes | yes | yes | yes | yes |

## Page Actions By Role

### Overview

Read-only operational visibility page.

| Role | Read | Create | Update | Delete | Notes |
| --- | --- | --- | --- | --- | --- |
| `order_processor` | yes | no | no | no | sees summary only |
| `order_processing_lead` | yes | no | no | no | sees summary only |
| `qc_operator` | yes | no | no | no | sees summary only |
| `logistics_coordinator` | yes | no | no | no | sees summary only |
| `logistics_tracker` | yes | no | no | no | sees summary only |
| `logistics_lead` | yes | no | no | no | sees summary only |
| `finance_officer` | yes | no | no | no | sees summary only |
| `finance_lead` | yes | no | no | no | sees summary only |
| `head_ops` | yes | no | no | no | sees summary only |

### Orders

Pre-handover work surface.

| Role | Read | Create | Update | Delete | Actions |
| --- | --- | --- | --- | --- | --- |
| `order_processor` | yes | resolution case | print batch, send to QC / pack-ready updates, notes | no | print selected, open order, open cancellation/exchange case |
| `order_processing_lead` | yes | resolution case | everything `order_processor` can do plus approve pre-handover cancellation/exchange decisions | no | frontline approvals |
| `qc_operator` | yes | no | QC outcome, rework note | no | pass QC, fail to rework |
| `logistics_coordinator` | yes | no | limited read context only | no | can inspect order before assignment |
| `logistics_tracker` | yes | no | limited read context only | no | can inspect order history |
| `logistics_lead` | yes | resolution case | reopen / exception handling where allowed | no | controlled override |
| `finance_officer` | yes | no | no operational workflow mutation | no | inspect order with finance context |
| `finance_lead` | yes | no | finance-sensitive context only | no | inspect order with refund context |
| `head_ops` | yes | yes | yes | no | full operational override |

### Logistics

Post-ready dispatch and handover surface.

| Role | Read | Create | Update | Delete | Actions |
| --- | --- | --- | --- | --- | --- |
| `order_processor` | no | no | no | no | none |
| `order_processing_lead` | no | no | no | no | none |
| `qc_operator` | no | no | no | no | none |
| `logistics_coordinator` | yes | proof / handover records | provider assignment, handover recording | no | assign provider, record handover |
| `logistics_tracker` | yes | proof / follow-up records | provider status, delivery outcome, actual delivery cost | no | mark in progress, delivered, exception, returned |
| `logistics_lead` | yes | proof / resolution records | all logistics updates, reassignment, exception management, reopen | no | full logistics control |
| `finance_officer` | no | no | no | no | none |
| `finance_lead` | no | no | no | no | none |
| `head_ops` | yes | yes | yes | no | full logistics override |

### Finance Review

Restricted payment, settlement, verification, and refund lane.

| Role | Read | Create | Update | Delete | Actions |
| --- | --- | --- | --- | --- | --- |
| `order_processor` | no | no | no | no | none |
| `order_processing_lead` | no | no | no | no | none |
| `qc_operator` | no | no | no | no | none |
| `logistics_coordinator` | no | no | no | no | none |
| `logistics_tracker` | no | no | no | no | none |
| `logistics_lead` | no in Phase 1 UI | no | no | no | backend may later get scoped escalation context, but not a normal page lane now |
| `finance_officer` | yes | finance note / review record | verify payment posture, mark mismatch, mark review state | no | payment verification review |
| `finance_lead` | yes | finance note / refund record | initiate refund, approve refund, resolve mismatch / settlement exception | no | finance authority lane |
| `head_ops` | yes | yes | yes | no | can see and intervene in admin capacity |

### Exports

Operational output surface.

| Role | Read | Create | Update | Delete | Actions |
| --- | --- | --- | --- | --- | --- |
| all roles with `queue.read` | yes | later export job creation | no | no | download/export when implemented |
| `head_ops` | yes | yes | yes | no | admin control when implemented |

Phase 1 note:

- this page exists in the shell
- deeper export workflows are still being filled in

### Settings

Restricted operational configuration page with section-scoped visibility.

The page itself is still privileged, but the work inside it is not one flat permission.
Each settings section has its own action contract.

#### Settings workspace visibility

| Role | Read Settings |
| --- | --- |
| `order_processor` | no |
| `order_processing_lead` | no |
| `qc_operator` | no |
| `logistics_coordinator` | yes |
| `logistics_tracker` | yes |
| `logistics_lead` | yes |
| `finance_officer` | no |
| `finance_lead` | no |
| `head_ops` | yes |

#### Settings section action matrix

| Section | Logistics staff | Logistics lead | Head ops | Notes |
| --- | --- | --- | --- | --- |
| `Delivery partners` | create draft, edit draft, submit draft | read, approve, reject, review audit | full access | any logistics staff draft may be edited by another logistics staff member before submission |
| `Fulfillment logic` | no access | create draft, edit draft, submit draft, read audit | full access, approve, reject | lead-driven operating-rule lane |
| `Delivery pricing` | create draft, edit draft, submit draft | read, approve, reject, review audit | full access | leads do not create; they approve |
| `Integrations` | no access | no access | read and update only | tech/backend-managed, no maker-checker workflow |

#### Record audit visibility

For every settings record:

- audit is mandatory
- audit must include:
  - created by
  - last edited by
  - what changed
  - when it changed
- audit history must be visible on the concerned record drawer
- audit history must be visible to leads and `head_ops`

#### Delete / deactivate rule

- hard delete should not be normal workflow
- operationally, records should prefer:
  - `draft`
  - `submitted`
  - `approved`
  - `rejected`
  - `inactive`
- deactivation is preferred over destructive removal

## Current Phase 1 Settings Scope

The settings workspace is a restricted operational workspace with section-scoped access.

Visibility:

- `logistics_coordinator`
- `logistics_tracker`
- `head_ops`
- `logistics_lead`

Action rights then narrow further by section.

What belongs there:

- `Delivery partners`
  - add/edit provider
  - active/inactive
  - handover mode
  - tracking mode
  - SLA defaults
  - settlement / cost capture fields
  - maker-checker enforced
  - logistics staff draft and submit
  - logistics lead or head ops approve
  - audit visible on every provider record

- `Fulfillment logic`
  - queue routing rules
  - pickup vs delivery handling
  - QC requirements
  - ready-for-handover rules
  - cancellation / exchange gates
  - backorder / preorder flags later
  - maker-checker enforced
  - logistics lead drafts
  - head ops approves
  - audit visible on every rule record

- `Delivery pricing`
  - delivery fee rules
  - zone / radius / band pricing
  - free-delivery thresholds
  - pickup pricing behavior
  - provider cost vs customer charge rules
  - maker-checker enforced
  - logistics staff draft and submit
  - logistics lead or head ops approve
  - audit visible on every pricing record

- `Integrations`
  - Woo plugin-facing config
  - Ymir / Cart Titan integration settings
  - webhook toggles
  - store / channel codes
  - operational flags
  - no maker-checker
  - tech / backend-managed lane
  - no general business edit form for secrets
  - audit still required for every change

## Locked Operational Rules

- page visibility is permission-based, not cosmetic
- the sidebar and the account dropdown must use the same access rule for the same page
- `head_ops` is the override admin role and must never be hidden from settings because of a narrower frontend-only check
- page access does not imply every action on the page; action buttons must still respect the underlying workflow permission
- if a future role needs settings access without full `head_ops`, grant `admin.settings`
- if a role can draft or approve a settings section, that role must be able to enter the settings workspace
- visibility into the workspace does not imply visibility into every settings section
- maker-checker is section-specific, not page-wide
- `Delivery partners`, `Fulfillment logic`, and `Delivery pricing` require auditable approval
- `Integrations` is not a normal business maker-checker lane
- draft ownership is not exclusive for staff-managed sections; another permitted staff user may continue the draft
- audit visibility on the record is a product requirement, not a future nice-to-have

## Next Hardening Step

Best next improvement after this contract:

- expose a backend capability manifest for page access and action access
- make the frontend consume that manifest instead of hand-encoding page rules in multiple places

That would remove the last source of drift between:

- backend RBAC
- seeded roles
- frontend page gating
