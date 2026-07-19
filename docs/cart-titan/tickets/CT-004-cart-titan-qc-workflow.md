# CT-004 Cart Titan QC Workflow

## Purpose

Add the QC gate to `Cart Titan`.

## Scope

- send-to-QC / waiting-for-QC action
- QC mark-ready / return-for-rework action
- QC reason and note capture
- progression block when QC fails

## Blocking Edges

- depends on CT-002 and CT-003
- blocks provider handover flow

## TDD

- service tests for QC gate behavior
- API tests for QC actions
- frontend tests for QC form visibility and blocked states

## Success

- orders cannot move to handover without QC pass
- QC failures remain visible and understandable without becoming a giant permanent queue
- operators see actionable next steps
