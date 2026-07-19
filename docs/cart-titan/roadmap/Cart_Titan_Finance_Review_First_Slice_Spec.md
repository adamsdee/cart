# Cart Titan Finance Review First-Slice Spec

## Purpose

Define the first real `Finance Review` page for `Cart Titan`.

This page is not another per-order screen.

It is the cross-order finance index for:

- payment verification
- settlement posture
- mismatch detection
- missing-reference review
- manual finance review
- refund-readiness review

## Locked Concept

`Orders` remains the operational index and per-order entry point.

`Finance Review` becomes the finance index across all orders.

That means:

- `Orders` can open finance detail for one order
- `Finance Review` lists all orders with finance-relevant state
- row click in `Finance Review` opens the same finance detail shape for that order

## Phase 1 Data Posture

Do not introduce a separate first-class `finance record` object yet.

Phase 1 should treat this page as:

- an order index
- filtered to finance-relevant records
- with finance context attached to each order row and detail drawer

This keeps the first slice honest:

- one order remains one order
- finance context is a privileged interpretation layer on top of the order
- we do not invent parallel record ownership too early

## Page Shape

Locked layout:

- left sidebar queue rail
- main dense paginated table
- row click opens right-side finance detail drawer

This should visually match the broader `Cart Titan` queue posture:

- sidebar slices on the left
- table as the primary working surface
- drawer for contextual review and action

## Sidebar Slices

The sidebar is not a different data model.

It is a set of saved finance filters over the same order index.

Recommended first slices:

- `All finance records`
- `Payment mismatch`
- `Missing reference`
- `Pending settlement`
- `Settlement exception`
- `Manual finance review`
- `Refund-ready`
- `Recently updated`

These slices should drive:

- table filtering
- result counts
- clear finance-entry navigation

## Table Shape

Locked Phase 1 columns:

- `Order`
- `Customer`
- `Channel`
- `Payment Status`
- `Settlement Status`
- `Last Updated`
- `Open`

Explicitly out of scope for the first table:

- `Finance Owner`
- `Refund Status` as a top-level column

Why:

- finance owner assignment is not defined yet
- refund state is useful detail context, but not necessary as primary table noise in the first index

`Refund status` can still appear in the drawer when relevant.

## Drawer Shape

The detail drawer should show the finance context for the selected order.

Recommended first fields:

- `Order number`
- `Customer`
- `Channel`
- `Payment status`
- `Settlement status`
- `Refund status`
- `Reference`
- `Notes`

Recommended blocked-state messages:

- `Only finance can complete the next step on this order.`
- `Refund cannot begin until the request is approved.`
- `This order is already closed and cannot be changed here.`

## Role And Permission Posture

The page is restricted to finance-aware roles and admin escalation roles.

Expected first readers:

- `finance_officer`
- `finance_lead`
- `head_ops`

The page should remain hidden from ordinary operational roles in Phase 1.

This page is a finance lane, not a general-purpose reporting page.

## Finance States That Matter Here

The page should make the following states visible and filterable:

Payment verification:

- `unverified`
- `verified`
- `mismatch`
- `missing_reference`
- `manual_finance_review_required`

Settlement:

- `pending_settlement`
- `settled`
- `settlement_exception`
- `manually_reconciled`

These states are the basis for the sidebar slices and table interpretation.

## Actions

Phase 1 page actions should stay narrow:

- review payment issue
- confirm payment state
- add finance note
- move into refund handling where allowed

Do not overload the page with broader reconciliation tooling yet.

## Explicit Non-Goals

Not in this first slice:

- finance-owner assignment workflow
- automatic settlement reconciliation engine
- gateway-adapter management UI
- stock reconciliation UI
- separate standalone finance entity model
- broad reporting/export redesign

## Success

This slice is successful when:

- finance can enter one page and see all finance-relevant orders
- sidebar slices act as finance queue filters over the same table
- the table is dense, paginated, and fast to scan
- the same order-level finance detail is reachable from both `Orders` and `Finance Review`
- Phase 1 does not depend on undefined ownership concepts like `Finance Owner`
