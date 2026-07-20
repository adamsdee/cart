# Cart Titan Commerce Checkout Integration Reference

Date: `2026-07-17`

## Purpose

This note explains, at a practical level, how commerce checkout consumes `Cart Titan` data, exactly when the APIs are called, what payload shape is sent, how the returned data is used inside checkout, how cache refresh works, and how order ingest and status ownership should be handled across `WooCommerce`, `Shopify`, `Cart Titan`, and `Ymir`.

Update on `2026-07-19`:

- the Woo post-order ingest payload now sends canonical `service_level_code`
- `Cart Titan` now persists that `service_level_code` on `order_operation`
- packing slips prefer the stored canonical service level and only fall back to route inference for compatibility

## 1. How Commerce Checkout Consumes Cart Titan Data

`Cart Titan` is the fulfillment and checkout-pricing brain. `WooCommerce` and `Shopify` should not calculate delivery logic themselves.

The intended checkout flow is:

1. Customer reaches checkout.
2. Storefront adapter collects:
   - cart lines
   - subtotal
   - destination context
   - fulfillment intent
3. Storefront calls `Cart Titan` quote API.
4. `Cart Titan` resolves:
   - delivery area
   - allowed fulfillment modes
   - service level
   - delivery price
   - fallback behavior where configured
5. Storefront renders returned options as the only fulfillment choices.
6. On place order, storefront revalidates the chosen option with `Cart Titan`.
7. Storefront writes normalized quote facts to order metadata.
8. Completed order is ingested downstream for operations.

In the Woo adapter, this currently happens through:

- checkout mode capture
- quote request to `Cart Titan`
- native Woo shipping-rate replacement
- place-order revalidation
- normalized order meta persistence
- post-order ingest call

Operationally, this means checkout should read from `Cart Titan`, not from legacy snippets, old shipping plugins, or hand-maintained duplicated pricing rules.

## 2. Exact Woo Checkout Call Points

In the current Woo adapter, the important call points are:

1. `woocommerce_before_order_notes`
   - plugin renders fulfillment mode UI:
     - `delivery`
     - `store_pickup`
     - `locker_pickup`
   - no API call yet

2. `wp_enqueue_scripts`
   - plugin adds frontend JS so changing fulfillment mode triggers Woo `update_checkout`
   - this is what causes Woo to recalculate shipping options

3. `woocommerce_checkout_update_order_review`
   - plugin captures the customer’s current fulfillment mode and selected shipping method
   - this updates Woo session state
   - still no direct backend quote call here

4. `woocommerce_package_rates`
   - this is the main quote seam
   - plugin builds the quote payload from:
     - Woo cart lines
     - subtotal
     - checkout destination
     - fulfillment intent
   - plugin calls `Cart Titan`
   - returned quote options are converted into native Woo shipping rates

5. `woocommerce_checkout_process`
   - this runs when the customer clicks `Place order`
   - plugin re-calls the quote endpoint to revalidate the selected option
   - this protects against stale prices or stale eligibility after:
     - address change
     - cart change
     - quote expiry
     - rule change
     - same-day cutoff change

6. `woocommerce_checkout_create_order`
   - plugin writes normalized `Cart Titan` quote facts onto Woo order meta

7. `woocommerce_checkout_order_processed`
   - plugin sends normalized order ingest payload to `Cart Titan`

## 3. Quote API Contract

### Route

- `POST /api/v1/storefront/woo/quotes`

### Auth

- Header: `Authorization: Bearer <storefront_secret>`

### Called from

- Woo plugin method: `CT_Woo_Client::request_quote(...)`
- used during:
  - `woocommerce_package_rates`
  - `woocommerce_checkout_process` revalidation

### Request payload shape

```json
{
  "channel": "woocommerce",
  "store_code": "uby",
  "currency": "NGN",
  "requested_at": "2026-07-17T12:00:00Z",
  "cart": {
    "subtotal_amount": 11850,
    "lines": [
      {
        "line_ref": "9f31b",
        "product_ref": "woo:product:433172",
        "sku": "SKU-123",
        "name": "Example product",
        "quantity": 1,
        "unit_price_amount": 11850,
        "weight_grams": 500
      }
    ]
  },
  "customer_context": {
    "country_code": "NG",
    "state_code": "LA",
    "state_name": "LA",
    "city_name": "Lekki",
    "delivery_area_code": null,
    "postal_code": "106104"
  },
  "fulfillment_intent": {
    "mode": "delivery",
    "pickup_location_code": null,
    "locker_location_code": null
  }
}
```

### What Woo sends

- `channel`
  - fixed as `woocommerce`
- `store_code`
  - storefront identifier such as `trr` or `uby`
- `currency`
  - Woo order currency, normally `NGN`
- `requested_at`
  - request timestamp
- `cart.subtotal_amount`
  - Woo cart subtotal before delivery charge
- `cart.lines`
  - line key, product ref, sku, quantity, unit price, weight
- `customer_context`
  - country, state, city, postcode
- `fulfillment_intent`
  - current mode selection
  - plus pickup or locker location code on revalidation if already known

### Response payload shape

```json
{
  "quote_id": "qt_20260717_001",
  "expires_at": "2026-07-17T12:15:00Z",
  "allowed_modes": ["delivery", "store_pickup", "locker_pickup"],
  "options": [
    {
      "option_code": "delivery.standard.lekki",
      "mode": "delivery",
      "label": "Standard Delivery to Lekki (2-3 business days)",
      "checkout_delivery_charge_amount": 2800,
      "currency": "NGN",
      "pickup_location_code": null,
      "locker_location_code": null,
      "service_level_code": "standard",
      "provider_hint": null,
      "metadata": {
        "area_code": "lekki",
        "area_label": "Lekki",
        "resolution_source": "area_match",
        "decision_status": "priced",
        "reason_code": null,
        "rule_refs": ["price_rule:pr_001"]
      }
    }
  ],
  "messages": []
}
```

### How Woo uses the response

- each returned `option` becomes a native Woo `WC_Shipping_Rate`
- Woo rate id is derived as:
  - `cart_titan:` + sanitized `option_code`
- the customer sees:
  - `label`
  - `checkout_delivery_charge_amount`
- the plugin persists:
  - `quote_id`
  - `expires_at`
  - selected option packet
  - request fingerprint for safe quote reuse

### Failure behavior

- if quote request fails during shipping-rate resolution:
  - plugin clears session quote state
  - returns no trusted `Cart Titan` rates
- if revalidation fails during place order:
  - checkout blocks order placement
  - customer sees a clear refresh-and-retry error
- Woo must not invent fallback pricing locally

## 4. Revalidation Rule

At `Place order`, Woo does **not** trust the earlier session quote blindly.

It calls the same quote route again with the current package and normalized fulfillment intent.

Important behavior:

- if customer chose `store_pickup`
  - plugin resends `pickup_location_code`
- if customer chose `locker_pickup`
  - plugin resends `locker_location_code`
- if the originally selected option is not present in the new response
  - checkout blocks and customer must choose again

This is the main safety rule that prevents stale checkout fulfillment decisions.

## 5. Order Meta Persistence

After Woo creates the order, the plugin writes normalized `Cart Titan` facts into Woo order meta.

Important fields include:

- `_ct_quote_id`
- `_ct_store_code`
- `_ct_fulfillment_mode`
- `_ct_selected_option_code`
- `_ct_checkout_delivery_charge_amount`
- `_ct_checkout_delivery_currency`
- `_ct_pickup_location_code`
- `_ct_locker_location_code`
- `_ct_service_level_code`
- `_ct_delivery_area_code`
- `_ct_delivery_area_label`
- `_ct_resolution_source`
- `_ct_quote_status`
- `_ct_unavailability_reason`
- `_ct_rule_refs_json`
- `_ct_provider_hint`
- `_ct_quote_expires_at`
- `_ct_quote_snapshot_json`

The durable operational truth is this normalized meta and snapshot, not the rendered shipping label.

## 6. Post-Order Ingest Contract

### Route

- `POST /ingest/ymir/orders`

### Auth

- Header: `X-Cart-Titan-Ingest-Secret: <ingest_secret>`

### Called from

- Woo plugin method: `CT_Woo_Client::ingest_order(...)`
- hooked at `woocommerce_checkout_order_processed`

### Payload shape used now

```json
{
  "external_id": "woo_order:12345",
  "source_system": "woocommerce",
  "channel_code": "ECOM",
  "occurred_at": "2026-07-17T12:04:00Z",
  "payload": {
    "external_order_id": "12345",
    "currency_code": "NGN",
    "payment_state": "cleared",
    "is_actionable": true,
    "service_level_code": "standard",
    "checkout_delivery_charge_amount": "2800",
    "customer": {
      "name": "Jane Doe",
      "email": "jane@example.com",
      "phone": "08000000000"
    },
    "line_items": [
      {
        "id": "501",
        "sku": "SKU-123",
        "name": "Example product",
        "quantity": 1,
        "unit_price": 11850,
        "product_ref": "woo:product:433172"
      }
    ],
    "quote_snapshot": {
      "quote_id": "qt_20260717_001",
      "expires_at": "2026-07-17T12:15:00Z",
      "selected_rate_id": "cart_titan:delivery-standard-lekki",
      "option": {
        "option_code": "delivery.standard.lekki",
        "mode": "delivery"
      }
    }
  }
}
```

### What Cart Titan does with it

- validates ingest secret
- creates or reuses normalized operational order record
- stores canonical `service_level_code` on `order_operation`
- stores checkout delivery charge snapshot
- stores line items
- stores fulfillment snapshot
- returns:
  - `status`
  - `order_operation_id`

## 7. Cache Refresh Mechanism

We did not add a manual refresh button.

Instead, we implemented automatic invalidation.

### What is cached

`Cart Titan` builds a storefront config snapshot per:

- `store_code`
- `channel_code`

That snapshot includes the live approved records required for quote resolution, including:

- delivery areas
- delivery area aliases
- delivery price rules
- delivery route eligibility rules
- fallback rules
- same-day policies
- fulfillment rules
- pricing rules

### How it refreshes

On the first quote request for a given store and channel:

- `Cart Titan` builds the snapshot
- stores it in Redis
- reuses it for later requests

When a live quote-affecting rule changes:

- `Cart Titan` invalidates only the affected cache key
- the next quote request rebuilds that snapshot from the database

This gives:

- no manual button dependency
- no stale per-process cache problem
- scoped invalidation instead of global flushing

### Production shape

As of `2026-07-17`, production now uses Redis on the same `Hetzner` stack as `Cart Titan`:

- `cart-titan-redis`
- `cart-titan-api`
- `cart-titan-web`
- `cart-titan-postgres`

That keeps the cache close to the API and avoids coupling core fulfillment logic to `WooCommerce` hosting.

## 8. Order Ingest Into Ymir

Checkout fulfillment selection and delivery pricing happen through `Cart Titan`, but channel/order integration still needs a normalized ingest seam.

The correct model is:

- storefront completes order
- normalized order facts are written at checkout
- order payload is sent into the downstream ingest path
- `Ymir` remains the integration spine for broader channel/order coordination

`Cart Titan` helps by making the fulfillment facts durable and normalized before ingest:

- quote id
- selected option
- fulfillment mode
- service level
- resolved area
- delivery amount
- rule references

That prevents downstream systems from re-deriving fulfillment truth from display labels or storefront-specific plugin behavior.

Operationally, this now means the packing slip and order detail seam can render:

- `Same-Day Delivery`
- `Standard Delivery`
- `Extended Delivery`
- `Pickup`

from the stored canonical fulfillment fact instead of guessing from `route_code`.

## 9. Status Transition Recommendation

Do **not** mirror the full internal `Cart Titan` status machine back into `WooCommerce` or `Shopify`.

### Keep inside Cart Titan

- finance holds
- QC states
- packing / dispatch prep
- provider assignment
- reassignment history
- proof capture
- delivery exceptions
- resolution and refund workflows

### Allow back to channels

Only send a small mapped set of customer-facing milestones such as:

- order accepted
- preparing
- shipped / handed to courier
- ready for pickup
- delivered
- cancelled

### Why

`Cart Titan` is the operational control plane.

`WooCommerce` and `Shopify` are storefront/order shells.

If full internal states are pushed back:

- channel models become overloaded
- internal workflow changes become harder
- state mapping becomes brittle
- operators and customers see noisy or misleading statuses

So the correct ownership is:

- channel -> `Cart Titan`: normalized order ingest
- `Cart Titan` -> channel: curated outward-facing milestone projection

## 10. Practical Rule To Use

When in doubt:

- pricing and fulfillment decision logic lives in `Cart Titan`
- order orchestration and channel integration live across `Cart Titan` and `Ymir`
- full internal operational state stays in `Cart Titan`
- customer-visible milestone state may be projected back to channels

This keeps checkout reliable, operations expressive, and channel behavior simple.
