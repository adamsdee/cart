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

## External work is a separate cross-system change

QC, Woo-completed ingest and manual FEZ submission currently share the FEZ submission path. A successful recorded reference prevents a repeat submission, but the reviewed implementation does not establish how to reconcile an HTTP timeout after FEZ may have accepted the order. Handover/pickup-ready notifications call Ymir during the staff transaction. These paths are not changed by the pricing/browser releases.

The [Cart/Ymir boundary](../roadmap/Cart_Titan_Woo_Shrink_And_Exit_Boundary_Spec.md) assigns cross-system retry/replay ownership to Ymir. A competing Cart integration worker is not introduced as a shortcut. The Ymir workstream has been asked to identify its durable FEZ booking/reconciliation and notification-acceptance contracts. Public [FEZ API documentation](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs) was located, but no verified duplicate-booking/reconciliation guarantee has been established from the material retrieved in this review.

The next external-work slice must save the staff decision and a durable outbound intent together, expose pending/accepted/failed/uncertain outcomes, and reconcile uncertain carrier acceptance before any retry. It must cover QC, Woo-completed ingest and manual submission together. Existing synchronous-success tests would need explicit worker/acceptance steps; under the user's test-edit rule, the exact proposed changes require separate approval before editing those files. This remains open and is not counted as deployed.
