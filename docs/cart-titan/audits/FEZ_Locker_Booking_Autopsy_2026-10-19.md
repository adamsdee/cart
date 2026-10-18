# Abuja FEZ locker booking autopsy — 19 October 2026

## Conclusion

The three supplied orders do not establish a FEZ timeout/lost-confirmation incident. One booking succeeded and FEZ reports it delivered. The other two were excluded before booking for different reasons. The earlier timeout-reconciliation deferral remains valid, but is not the diagnosis of these three orders.

Evidence checked around 00:01–00:03 Africa/Lagos on 19 October (23:01–23:03 UTC on 18 October). Live Cart source: `f91ceeedd20fd08751420683816741fdda8d139c`; latest main `ba464aa886c226388ce96b34dc062e60c917a0be` is documentation only relative to that application. All database queries ran inside PostgreSQL read-only transactions. FEZ access used authentication and documented search/detail endpoints, never booking/update/cancel endpoints. No production application changes, order edits, messages or bookings were made.

## Order-level findings

| Woo order | What actually happened | Evidence and operational consequence |
|---|---|---|
| **542823 — Jemimah, Maitama** | **Booking succeeded.** FEZ `28HA12102646`, created 12 October 15:00:46 Lagos time; FEZ currently reports **Delivered**, 16 October 15:37:47. | Cart has one successful attempt, an explicit success response mapping `542823` to that reference, and a `fez_locker_submitted` event. FEZ details have the same products, customer, phone, Maitama destination and the note `Cart Titan order 542823`. Do not recreate this booking. |
| **541673 — Maryam, Maitama** | **Locker classification was missing; submission was skipped.** | Woo shipping title is `AP Filling Station, Maitama`, but there is no saved Cart fulfillment/locker metadata. Cart holds `standard_delivery`, null locker and service level, with cleared payment. Completed ingest reached Cart on 8 October, but automatic booking only accepts the approved Abuja locker route. There is no Cart provider-submission row. October FEZ name and exact-phone searches returned no records. This supports missing booking; historical manual bookings with different contact details cannot be categorically excluded. |
| **541399 — Ebere, Apo** | **Free-product order was blocked by commercial validation before booking.** | Woo has one `Free Unilever Box 4` (SKU011072), quantity 1, merchandise total ₦0; paid total ₦2,637.50 = delivery ₦2,500 + transaction fees ₦137.50. Cart holds `needs_reconciliation`, `missing_positive_line_total`, `is_actionable=false`, and no FEZ submission. Existing zero-value approval rejects a positive overall total with `409 order is not zero-value`. |

All three currently show `shipped` in Woo, while Cart has no staff printing/picking/QC events for these orders. A Woo status change and a physical invoice therefore do not demonstrate that Cart QC or a FEZ booking succeeded. Do not treat Woo's `shipped` status as a carrier receipt.

### Later FEZ records — do not assume these are new missing bookings

- For 542823's customer, FEZ also has `D94J15102614`, created 15 October, status `Accepted At Last Mile Hub`. It matches name and phone but says only `sealed`, has a general Abuja address, and has no Woo order identifier. It is not the Cart-recorded booking. It could be a separate shipment or a duplicate; this audit cannot distinguish them.
- For 541399's customer, FEZ has `TP8R12102651`, created 12 October, reported delivered 15 October. Name, normalized phone and the invoice address match, but contents are only `sealed` and there is no Woo reference. This is a plausible later booking for the parcel, not a proven exact match.
- A second record, `GUR513102641`, was created 13 October and reported delivered 16 October. Same customer and normalized phone, different address, no Woo reference. It must not automatically be linked to 541399.
- These later records have different creator identifiers from Cart's 542823 submission. Their creation path was not verified; do not label them confirmed manual bookings or duplicates.

## Reproductions against current source

The incident harnesses are stored with the evidence, separate from existing tests. No test file was edited.

1. Actual shipping title `AP Filling Station, Maitama` with missing metadata produces `standard_delivery` in the current Woo ingestion mapper. Adding the explicit approved Maitama metadata produces `abuja_fez_locker_pickup`. The cause of the original metadata not being saved is not established by retained records; the resulting misclassification is reproduced.
2. Synthetic free merchandise with quantity 1, zero item value, paid delivery, total ₦2,637.50 and completed Woo context reproduces `needs_reconciliation` / `missing_positive_line_total`. The FEZ HTTP mock receives **zero requests**.
3. Existing authorized zero-value exception logic returns **409**, because its check uses overall order total rather than merchandise value. This is a gap for free goods with paid shipping, not a reason to remove payment or missing-item checks.
4. A completed event on `standard_delivery` produces **zero FEZ requests**. Correct completion alone cannot recover a wrong route.

Both PHP and Python reproduction commands completed successfully. They are diagnostic assertions of current behavior, not claims that the defects have been fixed. Python used an isolated in-memory database; external POST requests were blocked.

## Wider check

Two additional cleared-payment locker orders have the same zero-merchandise validation block:

- **541819** — Customer Service Week Mystery Product – ZENTAII, ₦0 item; ₦2,637.50 overall. Woo is `on-hold`, no completed timestamp. It is blocked but has not reached the Woo completion booking trigger.
- **541836** — same product/value pattern; Woo is `shipped`, completed 13 October. No Cart FEZ submission. This is an additional recovery candidate, subject to a carrier/parcel check before any booking.

Two newer paid locker orders, 544433 and 544466, have no submission but remain `processing` in Woo, with no completion timestamp and no recorded Cart QC trigger. Absence of a booking at that stage is not evidence of failure. This was a targeted current-state check, not a full historical audit of every order incorrectly classified as ordinary delivery.

## Correct fix and urgency

### 1. Recover the affected parcels using existing references first

- 542823: use **28HA12102646** to locate the confirmed booking; clarify the separate later record instead of booking again.
- 541673: recover the explicit approved Maitama mapping from its saved shipping selection. Confirm the parcel's current physical/carrier status before creating the missing booking. Read-only searches found no booking; they do not prove that no differently entered manual record exists.
- 541399: reconcile **TP8R12102651** against the parcel/waybill before deciding whether a booking is missing. If it is the same parcel, record the existing reference rather than submit another booking.
- Include 541836 in that recovery review; keep 541819's on-hold state intact until its business hold is resolved.

No recovery mutations were performed during this diagnostic request.

### 2. Repair the two demonstrated defects in a normal tested release

- **Locker mapping:** reliably persist and ingest the canonical locker selection. Add a narrow fallback for the two approved AP Filling Station labels when canonical metadata is absent; conflicting/ambiguous data must be flagged rather than guessed as standard delivery or a Lekki locker. Verify payment/completed replays preserve the same mapping. Investigate the missing original metadata path as part of this change.
- **Free merchandise with paid delivery:** allow an explicit, audited approval for legitimate zero-merchandise orders with positive quantities and cleared required charges. Preserve protections for missing lines, invalid quantities, unpaid charges and unexplained zero prices. Use the real merchandise/declared value; do not fabricate a sale price to evade validation. Ensure later source updates preserve an approved exception and that successful approval resumes only the appropriate booking step.
- **Operational visibility:** show booking state and the actual FEZ reference separately from Woo order status. Surface an explicit reason when an Abuja locker order cannot be submitted. A fulfillment handover check should require either a verified FEZ reference or a documented existing external booking, with an actionable explanation otherwise. This is a proposed behavior change, not yet deployed.

Blast radius: Woo metadata/ingestion and staff booking visibility; Cart reconciliation/approval and FEZ eligibility. Preserve quote prices, checkout totals, payments, inventory and Odoo integration contracts. Add new regression files; existing-test changes still need the user's stated approval process. Release via PR/CI, staging and production, with FEZ network mocked in tests. No direct production patches.

### 3. Keep timeout reconciliation as a separate reliability task

FEZ's documented `GET /orders/search/{waybillNumber}` returned **404 for 542823**, even though `GET /orders/28HA12102646` succeeded and proved the booking exists. Cart sends `uniqueID`; FEZ documents `waybillNumber` as a separate create field. The live result does not establish that this lookup searches `uniqueID`.

Consequently, `404` from that lookup is **not safe permission to rebook** an existing Cart order. Recipient searches are useful for investigation but not an exact machine identity, and exact-phone searches can miss records whose number formatting differs. Verify the proper unique-ID reconciliation and duplicate-creation behavior before introducing automatic retry after uncertain submission. The success response included an empty `duplicateUniqueIds` array; that alone does not prove the server's duplicate semantics.

The absence of FEZ status events on 542823 despite FEZ reporting delivery is also a status-visibility follow-up. This audit did not verify webhook registration or delivery, so it does not claim a proven webhook outage.

## Evidence

- Woo order metadata and notes: local workspace evidence file `outputs/fez-booking-autopsy-20261018/woo-orders.json` (not stored in the Cart repository).
- Local evidence directory: `/Users/kamsi/Downloads/odoo1/outputs/fez-booking-autopsy-20261018/`.
- `probe-1/live-evidence.json`: Cart read-only rows, events, provider submissions, FEZ searches/detail. [Run 39174692571](https://github.com/adminbuybetter/cart-titan/actions/runs/39174692571).
- `probe-2/live-evidence.json`: booking identity comparison and nearby blocked orders. [Run 39174836985](https://github.com/adminbuybetter/cart-titan/actions/runs/39174836985). Parcel access codes are redacted locally; the original uploaded artifact was removed after redaction.
- `woo-541399-lines.json`, `related-woo-orders.json`: monetary/line evidence and related order states.
- `mapping-reproduction.json`, `free-gift-reproduction.json`, with the matching PHP/Python harnesses.
- Read-only verification branch: `codex/cart-fez-autopsy-20261018`. This branch contains temporary audit workflow code and is **not an application release or a branch to merge to main**.
- FEZ primary documentation: [waybill lookup](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/search-via-waybill-number), [order search](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/search), [order creation fields](https://fez-delivery-co.gitbook.io/fezcorporate-api-docs/api-endpoints/orders/create). Retrieved Markdown copies are saved with the local evidence.
