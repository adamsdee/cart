# CT-001: Reflect checkout delivery charge and actual delivery cost into Odoo

## Parent

Cart Titan Phase 1 operational data model and Odoo order-import flow.

## Why this slice is first

The current live `Ymir` seam already creates or reuses real `sale.order` records in Odoo through `OdooClient.create_sale_order_from_channel(...)`.

What exists today:

- order import creates/reuses `sale.order`
- channel mapping already resolves into the right Odoo channel
- product lines already resolve by SKU
- order date and customer resolution already work

What does **not** exist yet:

- no checkout delivery charge reflection into Odoo
- no actual provider delivery cost reflection into Odoo
- no explicit separation in Odoo between what customer paid for delivery and what provider actually cost us

That makes this the right first ticket:

- it extends an existing seam
- it avoids inventing a second integration path
- it gives finance/ops visibility early
- it preserves the locked rule that these are two separate facts

## What to build

Extend the existing Ymir-to-Odoo order seam so Odoo stores both:

1. `Checkout Delivery Charge`
2. `Actual Delivery Cost`

as separate values on the Odoo order record.

Recommended Odoo support:

- add custom fields on `sale.order`:
  - `x_checkout_delivery_charge_amount`
  - `x_actual_delivery_cost_amount`
  - `x_actual_delivery_cost_confirmed_at`

Optional later, but not required for this slice:

- derived margin / variance field in Odoo

Recommended Ymir behavior:

### At initial order creation

When `create_sale_order_from_channel(...)` creates a new `sale.order`, Ymir should send:

- checkout delivery charge if present in the normalized payload

It should **not** wait for actual provider cost before creating the order.

### After provider cost is known

Ymir should support a second Odoo update seam that writes:

- actual delivery cost
- actual delivery cost confirmed timestamp

This later update must **not** overwrite the checkout delivery charge field.

## Odoo-side expectation

Based on current repo evidence, there is no existing Odoo-side delivery-cost reflection seam in place today.

So this slice should assume we need:

1. Odoo custom fields on `sale.order`
2. Ymir adapter support to populate them
3. clear payload contract for:
   - early customer-facing charge
   - late actual provider cost

## Acceptance criteria

- [x] Odoo `sale.order` custom fields now exist live for:
  - `x_checkout_delivery_charge_amount`
  - `x_actual_delivery_cost_amount`
  - `x_actual_delivery_cost_confirmed_at`
- [x] The adapter create seam writes checkout delivery charge into Odoo when present in the payload.
- [x] The imported order still creates successfully when actual provider cost is not yet known.
- [x] A separate Ymir Odoo update seam can later write actual delivery cost and confirmed timestamp onto the same Odoo sale order.
- [x] Writing actual delivery cost later does not overwrite or mutate the stored checkout delivery charge.
- [x] Re-sending the same actual delivery cost update is idempotent and does not create conflicting order state.
- [x] If no checkout delivery charge exists in the payload, the order still imports cleanly and leaves the field blank/false rather than erroring.

## Current State

As of `2026-07-09`:

- `CT-001.1` is live in `buybetter.odoo.com`
- the `Ymir` adapter seam for `CT-001.2` and `CT-001.3` is implemented and covered in `tests/test_odoo_client.py`

Remaining practical follow-through:

- call the late actual-cost update seam from Cart Titan provider-cost confirmation flow

## Audit Status

As of `2026-07-12`, the family breaks down like this:

- `CT-001.1`
  - fully done live
- `CT-001.2`
  - fully done in code
  - fully proved live on staging for both `Woo` and `Shopify`
- `CT-001.3`
  - adapter seam done and tested
  - not yet operationally exercised from a real `Cart Titan` provider-cost confirmation flow because that flow does not exist yet

So the family is:

- functionally complete for checkout delivery charge reflection
- technically ready for actual delivery cost reflection
- not yet fully operationally closed until `Cart Titan` captures actual cost and calls the late-write seam

## TDD seams

Highest-value test seam:

- `ymir-backend/tests/test_odoo_client.py`

Why:

- the current order-import seam already has focused adapter tests
- this is the narrowest place to prove payload shaping and Odoo write behavior before any live Odoo deploy

Recommended red/green tests:

### 1. create sale order with checkout delivery charge

Add a test that:

- calls `create_sale_order_from_channel(...)`
- includes checkout delivery charge in the payload
- asserts `sale.order.create` receives:
  - existing fields
  - `x_checkout_delivery_charge_amount`

Success means:

- the adapter passes the field through correctly
- no existing order-line behavior regresses

### 2. create sale order without checkout delivery charge

Add a test that:

- calls `create_sale_order_from_channel(...)`
- omits checkout delivery charge
- asserts order creation still succeeds
- asserts the custom field is omitted or false, not required

Success means:

- backward compatibility with existing order payloads

### 3. update actual delivery cost after order creation

Add a test for a new adapter seam, for example:

- `update_sale_order_actual_delivery_cost(...)`

Assert:

- it finds the correct sale order
- it writes:
  - `x_actual_delivery_cost_amount`
  - `x_actual_delivery_cost_confirmed_at`

Success means:

- late provider cost can land without re-creating the order

### 4. protect separation between the two facts

Add a test that:

- sale order already has `x_checkout_delivery_charge_amount`
- actual cost update runs later
- checkout charge remains unchanged

Success means:

- the design rule is enforced in code, not only in docs

### 5. idempotent actual-cost update

Add a test that:

- the same actual-cost update is applied twice
- final Odoo write state remains stable

Success means:

- provider callback replay or manual re-send will not create drift

## Suggested implementation order

1. Extend the normalized order payload contract to carry checkout delivery charge explicitly.
2. Extend `create_sale_order_from_channel(...)` tests first.
3. Extend the adapter create payload.
4. Add the separate actual-delivery-cost update adapter seam and its tests.
5. Deploy the required Odoo custom fields.
6. Verify on a staging/live-safe order that:
   - checkout charge appears immediately
   - actual delivery cost can be written later
   - the two remain separate

## Blocked by

None - can start immediately.

## Notes

This ticket deliberately does **not** try to model full provider-cost history inside Odoo.

Locked split:

- Cart Titan / Ymir operational DB = attempt-level operational truth and history
- Odoo = reflected commercial + operational cost fields on the order record

So Odoo gets the important current values, while Cart Titan keeps the richer operational history.
