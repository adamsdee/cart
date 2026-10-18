# Cart Titan FEZ booking repair and reliability Wayfinder

Date: 19 October 2026
Status: scope reviewed; execution tickets prepared; no implementation/deployment claimed.
Parent: [CT-022](../tickets/CT-022-fez-booking-repair-and-reliability.md)

## Destination

An approved Abuja locker selection reaches the correct FEZ locker. Legitimate free goods with paid shipping have a controlled fulfillment path. Staff see whether booking is waiting, blocked, uncertain or confirmed, independently of Woo's order status. Repeated QC, Woo completion and manual submission refer to one intended booking.

[Autopsy](../audits/FEZ_Locker_Booking_Autopsy_2026-10-19.md) establishes the incidents; [simplicity review](../audits/FEZ_Fixes_Simplicity_Review_2026-10-19.md) limits the solution. A shared timeout incident was not proven: 542823 succeeded; 541673 lost locker classification; 541399 was blocked by zero merchandise value.

## Baseline and workspace

Start implementation from freshly fetched main, currently `ba464aa886c226388ce96b34dc062e60c917a0be`. Production is `f91ceeedd20fd08751420683816741fdda8d139c`; staging is `206e073c199f00d8260c114745abcede461865c3`. Their application trees match; main adds documentation. Recheck actual live build and any newer commits before each batch.

Use an isolated worktree. Do not deploy the old `cart-titan` checkout or merge the temporary `codex/cart-fez-autopsy-20261018` workflow branch. This planning branch starts from main and contains documentation only. The old root FEZ Wayfinder reused CT-019, which now names settlement work in Cart; CT-022 avoids that collision.

## Priorities and dependencies

P0 = immediate parcel investigation/recovery. P1 = prevent new failures and establish safe provider behavior. These priorities do not assert that every old parcel is still undelivered.

| Ticket | Operational outcome | Priority / type | Can start / dependency |
|---|---|---|---|
| [CT-022.1](../tickets/CT-022.1-reconcile-affected-fez-parcels.md) | Reconcile existing references and recover only genuinely missing bookings | P0 / HITL for parcel facts | Read-only reconciliation now; writes depend on exact parcel evidence and applicable code fixes |
| [CT-022.2](../tickets/CT-022.2-preserve-approved-locker-selection.md) | Prevent approved Abuja locker orders becoming ordinary delivery | P1 / AFK | Ready |
| [CT-022.3](../tickets/CT-022.3-approve-free-goods-with-paid-shipping.md) | Fulfill approved free goods without inventing a product price or bypassing payment | P1 / AFK | Code ready; actual FEZ creation for this case requires the relevant CT-022.5 declared-value finding |
| [CT-022.4](../tickets/CT-022.4-show-truthful-fez-booking-status.md) | Show booking reference and actionable reason in existing Woo/Cart surfaces | P1 / AFK | Ready; test missing-metadata display together with CT-022.2 |
| [CT-022.5](../tickets/CT-022.5-verify-fez-reconciliation-contract.md) | Establish what FEZ guarantees before retrying uncertain bookings | P1 / evidence-led | Discovery ready; sandbox/FEZ evidence may be needed |
| [CT-022.6](../tickets/CT-022.6-durable-fez-booking-and-safe-recovery.md) | Save booking intent durably and recover failures without duplicate bookings | P1 / conditional AFK | CT-022.5 reconciliation decision; CT-022.4 truthful pending/unknown display; integrate .2/.3 current eligibility |

AFK means implementation is sufficiently specified to proceed autonomously within the user's existing authorization. It does not waive tests or evidence dependencies. HITL in .1 concerns facts only an operator/parcel record may establish; it does not reopen already granted deployment authorization. No messages to staff or FEZ are authorized by these tickets.

## Batches

1. **Immediately:** .1 read-only recovery reconciliation and .5 provider discovery. Start .2 as the first code release; it prevents the demonstrated classification skip. A mapping correction is not authorization for an automatic historical replay.
2. **Next:** .3 and .4, each a complete small repair through API/operator surface and tests. They may share a tested release if their combined changes remain reviewable. Existing exception fields/permissions and status lookup are the starting point.
3. **After evidence:** .6. Keep all three booking entry points on the same durable submission path. Release no blind uncertain-outcome retry. If the provider cannot establish safe retry, leave unknown outcomes for manual reconciliation and record that limit explicitly.

Each batch gets its own latest-main check, PR/CI, staging verification and normal production release. Do not hold the proven mapping/display repairs for the full reliability investigation. Do not automatically book the named old parcels when deploying a fix.

## Minimum behavioral contract

- Approved locations remain Apo `2100016566` and Maitama `2100016567`; internal locker codes and quote/ingest identities stay stable.
- Resolve saved canonical metadata, snapshot or option first. Strict known-label recovery is for absent facts only. Conflicting facts become an actionable review state, never a guessed destination.
- Free merchandise approval requires real positive-quantity items, explicit authorized reason, audit evidence and cleared charges when any money is owed. Missing/negative data, unpaid/refunded charges and unapproved free goods stay protected. Unchanged source replays preserve approval; material changes require revalidation.
- Merchandise price, carrier-declared value and shipping charges are different facts. Preserve the real sale amount; verify FEZ's allowed declared-value behavior without inventing a nonzero price.
- Ordinary order progress, booking acknowledgement, locker deposit and customer collection are distinct. Show FEZ's actual reference and timestamp; an API “Success” envelope is not delivery or collection.
- Use the existing provider-submission record for one intended booking. A timeout, process death after send, missing reference or failed local save after carrier success is an unknown outcome until reconciled.
- No broad shipped-status interception, fuzzy customer matching, new approval tables, new generic provider engine, Ymir FEZ adapter or table deletion.

## Blast radius

| Slice | Expected surface | Key regression risk / proof |
|---|---|---|
| .1 Recovery | Selected Woo/Cart records; potentially a real FEZ booking only after evidence | Wrong parcel or duplicate booking; prove exact identity and retain before/after audit |
| .2 Mapping | Woo saved selection/ingest, Cart route and existing Woo summary | Wrong locker or checkout persistence regression; both Abuja lockers, Lekki/Surulere pickup and ordinary delivery controls |
| .3 Approval | Cart commercial hold, shared eligibility, approval API/control and replays | Unauthorized fulfillment or approval lost on relay; verify roles, charges, item validity and revocation |
| .4 Status | Existing provider-status endpoint, Woo column/order details, Cart detail | Misleading success, auth or excessive requests; additive fields, bounded existing caching, unavailable ≠ unbooked |
| .5 Contract | Read-only provider discovery; isolated provider fixtures if safely available | False identity/absence assumption; known-existing control and documented evidence limits |
| .6 Reliability | FEZ submission ledger, three callers, executor, migrations/deployment checks | Duplicate/omitted booking and DB locks; real PostgreSQL concurrency, restart/lost-response tests |

Checkout prices, currency/naira units, fees, payment verification, inventory and Odoo contracts are preserved. .2 touches checkout fact persistence, so checkout must still be regression-tested. .3 touches shared eligibility, so test other routes and old all-zero approvals. .6 touches QC/ingest timing, so prove staff saves and existing notifications independently. No Odoo/Ymir application change is planned; verify downstream delivery metadata rather than assume isolation.

## Validation and release contract

- Add regression files. Do not edit existing tests without explaining the exact edit and receiving the approval required by the user's standing instruction. Preserve all assertions; run the current full API/frontend/Woo suites and builds required by CI. Historical baseline: 408 API, 98 frontend, 13 Woo scripts, not a quota to force by changing tests.
- Prove the exact incident failures before the fix. Include metadata conflict, source replay, free-gift paid/unpaid charges, stale approval, business-status versus API-status and blank provider-reference cases.
- Existing FEZ tests expect synchronous completion. Before altering those files for .6, present the exact minimal edit under the user’s standing approval rule; previous notification-test approvals are not transferable. No test-only synchronous behavior or weakened assertions.
- .6 additionally proves concurrent QC/manual/Woo triggers, provider rejection, timeout before/after acceptance, crash boundaries, lease recovery, stale acknowledgement and no DB lock held during network I/O. Mock transport; use real isolated PostgreSQL for races.
- Staging FEZ auto-submit is enabled in the recorded baseline. Use isolated provider endpoints/fixtures and controlled notification sinks; staging alone is not isolation. Production verification is read-only.
- Promote the reviewed release through normal pipelines; compare the final merged source/artifact to the staged candidate if merge SHAs differ. Run the necessary gates on any final artifact and record runtime SHA, health and deployment digests. No direct live patches.
- Roll back application/Woo packages to their immediately preceding verified releases. Retain audit and pending submission data. If a reliability worker is introduced, stop claims safely; do not run an old synchronous creator against unknown/pending work or destructively downgrade the ledger.

## Open findings, not assumed implementation tasks

.5 also verifies provider webhook authentication/registration and the meanings of collected, deposited and delivered. The lack of status events for 542823 does not prove a webhook outage. Open a targeted status-repair ticket only if that audit proves one; start with the existing callback path rather than adding a polling service.

Parcel recovery remains incomplete until current physical/waybill evidence is available for ambiguous later records. A planning document is not a claim that those parcels were recovered.
