# Partner approval and handover — 16 November 2026

Owner authorised approval of all current logistics partners, automatic approval of future partners, assignment-first order actions, partner visibility and normal staging/production deployment. This supersedes the prior local-only restriction for this scope. Fez Interstate remains distinct; no replacement mechanism is included.

Reuse the provider directory, existing approval-required field, configuration, admin save permission, completeness/integration checks, checkout selections, assignment workflow, order lock and queue pill. The minimum scope is two complete slices; no new workflow engine, bulk API, schema, guessed contacts or automatic order handovers.

1. CT-032 — automatic partner approval on seed/create/save, clear Settings copy, and owner-approved enablement of current partners through normal Settings saves. Keep missing-details and integration readiness separate. Use one deployment setting so the existing manual approval contract remains covered when the policy is off. Enable the approved policy in both normal Cart deployment definitions. Verify staging first, then production, including unchanged order assignment identity and eligibility for 554272.
2. CT-033 — order detail offers Assign partner before handover and shows the existing partner in the header; source detail remains behind Audit history. Reuse the existing filtered Logistics queue, keep pickup flow separate, test and deploy through the same pipeline after CT-032. No partner replacement/reassignment feature.

Functional acceptance: current configured partners approved and active; future partner saves approved automatically; incomplete providers still identify missing details; other settings approvals and permissions retained. The exact checkout assignment on 554272 becomes handover-eligible without reassignment or printing; 554043 offers assignment; 554310 retains store pickup.

Consistency acceptance: checkout provider codes and queue/detail names remain the same; header uses the existing partner colours; approval copy reflects automatic approval while readiness remains distinct. Existing print history, payment, item, stock, source and physical completion records remain unchanged. Verify normal full CI/runtime checks, actual native API readbacks and served desktop/mobile rendering. Log each verified deployment.

Evidence: [initial diagnosis](../../../outputs/cart_handover_diagnosis_20261115/README.md); final release evidence: ../../../outputs/cart_partner_approval_release_20261116/README.md.
