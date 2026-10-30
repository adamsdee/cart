# Workflow control owners and deferred structures

This records the runtime owners confirmed during the simplification review. It does not introduce a new policy engine or change staff permissions.

| Requirement | Current enforcement and evidence | Structure that must not be mistaken for enforcement |
|---|---|---|
| A provider supports the order's route, service and geography | `provider_directory.provider_supports_assignment`; `operations.assign_provider` and `record_handover` validate the selected provider. Bulk eligibility uses the same provider check. | `ProviderAllowedRoute` |
| Payment and commercial clearance before fulfillment | `operations._require_actionable`, printing clearance checks and the finance/resolution workflows. Bulk actions retain these checks and permission gates. | Generic route policies |
| Independent QC | `operations._require_independent_qc_actor` checks printing and picking actors; `QualityCheck` and fulfillment events retain the result. | `RouteProofPolicy` |
| Dispatch evidence | `HandoverRecord` and its required provider/handover reference; `FulfillmentEvent` records the transition. The displayed proof status currently derives from handover records. | `FulfillmentProof` |
| Pickup readiness and completion | Route readiness policy, arrival/deposit events, provider-confirmed FEZ deposit, `_require_pickup_available` and the completion event. Pickup desk records recipient/releasing staff and acceptance in its existing note format. | `RouteProofPolicy` / `FulfillmentProof` |
| Concurrent or repeated staff actions | PostgreSQL order locks, expected operational version and durable bulk-action receipts. | Browser retry logic |

`ProviderAllowedRoute`, `RouteProofPolicy` and `FulfillmentProof` have no application readers/writers beyond definitions and imports in the reviewed source. The live compatibility baseline recorded zero rows. Their physical deletion is explicitly deferred: the current releases do not need it, and retaining schema compatibility preserves rollback and any historical consumers. Do not build new functionality on these structures without a specific requirement and renewed consumer/data checks.

## Queue and action decisions

SQL queue filters and object classification serve different read paths. The review has not reproduced a discrepancy requiring a workflow rewrite. Existing workflow/bulk regression coverage exercises queue transitions, permissions, payment holds, independent QC, stale versions, duplicate requests and concurrent PostgreSQL actions. Those checks remain unchanged and run in every release gate.

Extract workflow responsibilities when the next behavior change requires it. File length alone does not justify replacing working queues or introducing a workflow language. Queue classification consolidation remains a maintenance follow-up, not a claimed completed refactor in these releases.

## External work and retry ownership

QC, Woo-completed ingest and manual FEZ submission share the existing FEZ submission path. A successful recorded reference prevents a repeat submission, but the implementation does not establish how to reconcile an HTTP timeout after FEZ may have accepted an order. The Ymir source audit confirmed that it has no existing FEZ booking/lookup adapter. Do not redirect carrier work to an assumed endpoint or introduce competing booking retries. This remains a contract-dependent follow-up covering all three entry points together.

Ymir does have a durable, idempotent fulfillment-notification acceptance endpoint. The [notification handoff batch](Notification_Handoff_2026-10-18.md) records Cart's intent atomically with pickup-ready/handover, then hands it to that endpoint outside the staff transaction. Ymir retains customer-delivery and retry ownership after acceptance; Cart only retries unacknowledged acceptance with the same identity. This implements the [Cart/Ymir boundary](../roadmap/Cart_Titan_Woo_Shrink_And_Exit_Boundary_Spec.md) without adding another email dispatcher. The user approved the two exact existing-test additions needed to exercise the new asynchronous handoff; all prior assertions remain.

The notification batch does not solve FEZ timeout reconciliation or move feedback dispatch. Carrier booking still needs a verified acceptance/lookup contract and tests for an uncertain response before it can safely leave the staff transaction. Public [FEZ API documentation](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs) was located, but no verified duplicate-booking/reconciliation guarantee has been established from the retrieved material.
