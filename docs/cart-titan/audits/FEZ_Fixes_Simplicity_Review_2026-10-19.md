# FEZ fixes: simplicity review — 19 October 2026

## Verdict

Proceed to a Wayfinder and execution tickets. The observed defects justify narrow repairs, not a new logistics architecture. Start mapping, approval and existing-status improvements while parcel recovery and FEZ contract discovery proceed separately. Automatic retry after an uncertain FEZ response remains conditional on provider evidence.

The requested “no overengineering” skill was not found in the installed skill directories, including alternate Codex/Claude/Agents locations. This review applies the available **Karpathy Guidelines**: minimum behavior that solves the demonstrated problem, explicit assumptions, surgical changes and verifiable outcomes. Local Markdown tickets follow the existing Cart ticket convention and the `to-issues` structure. These documents record a proposed execution plan, not completed or deployed fixes.

## Evidence and baseline

- Incident: [FEZ locker autopsy](FEZ_Locker_Booking_Autopsy_2026-10-19.md). Two pre-submission exclusions were reproduced with network calls blocked. 542823 already has a verified FEZ booking; it must not be recreated.
- Refreshed main: `ba464aa886c226388ce96b34dc062e60c917a0be`.
- Current production API: `f91ceeedd20fd08751420683816741fdda8d139c`; staging: `206e073c199f00d8260c114745abcede461865c3`. Application, deployment and workflow source trees were compared and match between those staging/production commits. Main adds release documentation only. Recheck before each implementation batch.
- Recorded compatibility baseline: Cart API contract `cart-titan-2026-08-04.1`, application package `0.1.0`, Woo adapter `0.1.30`, Woo REST `wc/v3`, Store API `wc/store/v1`, Odoo 19 existing integration. Package labels alone are insufficient: preserve actual payloads, identifiers and monetary units. Woo/Odoo platform versions were not re-probed for this documentation-only review.

## Proposed change → smallest sufficient change

| Finding | Decision | Reuse and limit |
|---|---|---|
| Missing locker metadata silently becomes ordinary delivery | Keep; narrow | Preserve canonical quote/locker facts; resolve absent facts from the existing saved snapshot/option before a strict fallback for the two approved shipping labels. Flag conflicts. No fuzzy address classifier or new routing engine. |
| Free goods with paid shipping cannot pass the commercial hold | Keep; extend | Reuse the existing exception permission, approval API, durable marker and audit fields. Distinguish merchandise value from charges owed. Do not create another approval subsystem or bypass payment checks. |
| Staff cannot reliably distinguish a booking from Woo order status | Keep; repair existing surface | Woo already renders FEZ status/reference through its provider-submission lookup; extend that and the existing Cart order detail. Do not build a new dashboard. |
| Proposed universal shipped-status block | Defer | This would change Woo operational hooks and potentially customer comms. First expose the precise booking state and preserve existing handover/deposit checks. A later gate needs a demonstrated bypass, explicit route scope and external-booking handling. |
| Old affected parcels need recovery | Keep as operational ticket | Check actual parcel and carrier identity, then use audited existing mechanisms. No historical mass replay or rebooking on “not found.” |
| Booking blocks staff transactions and has uncertain timeout outcomes | Keep as reliability work, contract first | One FEZ booking identity and existing provider-submission ledger. A small FEZ executor is justified if durable execution is required; a generic queue platform, event bus or Ymir FEZ adapter is not. |
| FEZ reports delivered while Cart lacks status events | Investigate; do not assume an outage | Verify callback setup, payload and meaning under the contract ticket. Do not add polling infrastructure or equate delivered-to-locker with collected-by-customer without evidence. |

## Existing implementation facts that constrain the repair

- Woo ingestion defaults to delivery and recognizes generic pickup/locker words. `AP Filling Station, Maitama` contains neither; with no metadata it reproduces `standard_delivery`. Broadening generic text matching risks routing Abuja parcels to Lekki. Use only the approved, unambiguous source facts.
- Missing metadata has a demonstrated downstream effect. The reason it was absent at original checkout is not established. Inspect persistence timing/replays in the mapping ticket rather than inventing a cause or rewriting checkout.
- Cart's approval endpoint rejects `order_total_amount > 0`. The shared exception helper also recognizes only overall-zero orders. Altering only the button or that first comparison would leave inconsistent eligibility. Review ingestion, unchanged replays, printing/QC, payment revocation, manual/automatic FEZ eligibility and source reconciliation together for this one exception.
- The existing marker must not turn a shipping-only unpaid order into a free order. Retain proof of cleared charges and revalidate current facts. A legitimate giveaway is an explicit business approval, not something inferred from a product name.
- The current provider status helper accepts a top-level API `status: Success` as a carrier status. The existing Woo renderer can then show “Success” rather than “Submitted.” Separate request acknowledgement, recorded booking reference and shipment progress using the existing response/UI. Success without a reference is not a verified booking.
- Current FEZ creation uses `uniqueID`; the documented waybill search uses `waybillNumber`. The latter returned 404 for a known successful booking. Neither that 404 nor a name/phone search proves absence.
- The notification worker safely retries acceptance because Ymir's duplicate handling was verified. That policy cannot simply be copied into FEZ booking. Reuse the deployment conventions, not an unverified retry rule or notification-specific table.

Existing FEZ completion/QC tests currently assert that submission is already successful when the request returns. An asynchronous change will require explicit test adaptation. The earlier notification-test approvals do not cover those FEZ tests: prepare the smallest exact additions, preserve assertions where possible, and obtain the user-required approval before editing them. Do not add a test-only synchronous mode to conceal the behavior change.

## Boundaries and readiness

Mapping, approval and status display can be implemented with new regression files now. Parcel recovery still needs exact parcel evidence before writes; this is an operational dependency, not a new blanket permission request. FEZ discovery can start now. The background booking/retry release depends on verified acceptance/reconciliation behavior, including provider handling of free-merchandise declared value.

If FEZ cannot provide exact reconciliation, an unknown booking must stay visible for manual review and cannot be automatically recreated. That is an acceptable honest fallback; a speculative search algorithm is not.

Use the [Wayfinder](../roadmap/Cart_Titan_FEZ_Booking_Repair_And_Reliability_Wayfinder_2026-10-19.md) for priorities, dependencies, rollout and rollback. No separate architecture exercise is needed before the first three code repairs.
