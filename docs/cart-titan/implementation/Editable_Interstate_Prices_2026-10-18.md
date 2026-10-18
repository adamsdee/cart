# Editable interstate customer prices

## Operational change

Settings → Interstate prices exposes the existing ABC terminal-pickup and FEZ delivery charges for UBY and TRR. An administrator edits the customer charge and saves it directly. Store, carrier region and currency remain fixed, so an amount edit cannot accidentally move the rate to another route. These are customer charges, not carrier settlement costs.

There are ten rates per store: ABC's default plus Kwara/Ogun/Ondo overrides, and FEZ's six geopolitical zones. Initial amounts match the previous implementation: ABC ₦6,500 or ₦5,500 for those three states; FEZ ₦7,750 in the three northern zones, ₦6,500 in South East/South South, and ₦5,500 in South West. When the deployment flag exposes one generic interstate option, it continues to use the higher applicable ABC/FEZ amount. No carrier is booked by changing a price.

## Implementation and boundaries

- Reuses `DeliveryPricingRule`, its existing authenticated PATCH endpoint, the configuration snapshot and the existing price editor. A small selector identifies the same record for both the amount and quote explanation. There is no second rules engine or new approval workflow.
- Adds `delivery_pricing_change` to record previous/new amounts, actor and time. Rate changes and history commit together under a row lock. Repeat saves of the same amount create no duplicate event. The shared save path also records future pickup/locker amount edits; historical changes are not invented.
- Migration `20261018_0033` initializes the 20 records before new API instances serve requests, without overwriting existing operator values. Runtime seed compatibility remains for fresh test/integration databases. The migration's frozen defaults are historical rollout data; runtime defaults have one owner in `interstate_rates.py`.
- Supported stores use saved rates. Pre-existing unconfigured store codes retain the old default amounts and a null price reference. No new store is silently onboarded by this release.
- Public option codes, provider hints, delivery windows, currency, eligibility, free-delivery policy and generic/provider-specific modes are unchanged. Existing orders and payment amounts are not updated. The API contract remains `cart-titan-2026-08-04.1`; price-history data is an additive administrative response field.
- Successful saves use the shared cache invalidation guarantee released in PR #6. Woo 0.1.30 already stops submission when refreshed shipping differs from the displayed charge and asks the customer to review the refreshed total.

## Blast radius and validation

Touches Cart API, Cart settings UI and Cart's additive database migration. Woo consumes the same quote contract. No Woo, Ymir or Odoo source change is included; no payment confirmation, stock adjustment, carrier booking, customer message or order repricing is performed.

New tests cover all six zones and ABC exceptions, store/provider/region isolation, Woo/Shopify parity, generic pricing, high subtotals, immutable route identity, whole-naira validation, attributable history, no-op saves and concurrent PostgreSQL edits. SQLite and PostgreSQL migration tests verify repeatable initialization and preservation of operator prices. Two new UI tests cover separation from pickup rates, amount-only saves, history and fractional validation. Existing tests are unchanged.

The first SQLite migration run caught reflected UUID binding incompatibility. The migration now explicitly types the UUID column; the unchanged migration suite and new SQLite/PostgreSQL migration tests pass. The first new tests failed against the old code because editable interstate records did not exist.

Deployment checks additionally compare saved rates and quote references for nine destinations in both stores, under the configured provider-option mode, and verify access to price history. They submit no orders and do not change prices. Full API, frontend and Woo regression gates remain required before staging and production.

## Recovery

Use a normal release rollback, retaining the additive audit table and its records. Do not downgrade/drop the history table during operational recovery. An older application would use its compiled interstate amounts; inspect any operator rate changes before rolling back and restore equivalent behavior through a reviewed release. The 20 seeded rows are retained even by the migration's downgrade to avoid deleting operator edits.

## Remaining audit work

Request-time configuration initialization and external-provider work are separate slices. This change does not claim to remove repeated setup reads or move booking/notification calls out of staff transactions.

Release evidence: PR #11, `baa9445c0f8f6877587980982d877d4a0cf063d3`. All 393 API tests, 89 frontend tests/build and Woo scripts passed. Staging `39165326622` and production `39166928322` passed, followed by authenticated desktop/mobile checks `39166667810` and `39168650593`: 20 rates, editor/history available, zero mutations and zero browser errors.
