# CT-032 Approve current and future logistics partners

Type: AFK
Status: ready — owner authorised implementation and normal staging/production deployment on 16 November 2026
Blocked by: None
Wayfinder: ../roadmap/Cart_Titan_Partner_Approval_And_Handover_Wayfinder_2026-11-16.md

## What to build

Apply the owner-approved automatic approval policy on directory seed/create/save, preserve other review workflows and readiness checks, and approve/enable the current directory through normal Settings saves.

## Acceptance criteria

- [ ] Existing authoritative provider/assignment rules and controls are reused; no new framework, schema or replacement mechanism.
- [ ] Owner-requested behaviour passes focused regressions and full existing release checks.
- [ ] Staging verified before normal production promotion; actual served UI and native API checked separately.
- [ ] Existing identities, checkout selections, print and physical fulfilment history preserved; unresolved missing partner details reported honestly.
- [ ] Verified deployments and practical results recorded in shared management log.

## Simplicity review

The existing directory, approval-required flag, Settings save and Logistics queue already own this behaviour. Change only the partner policy and requested presentation; preserve Finance/integration approvals, missing-field readiness and order business holds. No contact details or physical actions are invented.
