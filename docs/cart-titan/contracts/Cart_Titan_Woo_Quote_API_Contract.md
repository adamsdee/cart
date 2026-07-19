# Cart Titan Woo Quote API Contract

Date: `2026-07-10`

## Purpose

Lock the Phase 1 request/response contract between the Woo plugin and `Cart Titan` for fulfillment quoting.

This contract exists so:

- Woo stops owning delivery pricing rules
- `Cart Titan` becomes the delivery quote brain
- TRR and UBY can share one backend quoting path

## Boundary

Caller:

- Woo plugin

Responder:

- `cart-titan-api`

This endpoint is a quote / options endpoint, not an order-create endpoint.

## Endpoint

Recommended Phase 1 route:

- `POST /api/v1/storefront/woo/quotes`

## Request Shape

```json
{
  "channel": "woocommerce",
  "store_code": "uby",
  "currency": "NGN",
  "cart": {
    "subtotal_amount": 11850,
    "lines": [
      {
        "line_ref": "1",
        "product_ref": "woo:product:433172",
        "sku": "SKU-123",
        "name": "Example product",
        "quantity": 1,
        "unit_price_amount": 11850,
        "weight_grams": null
      }
    ]
  },
  "customer_context": {
    "country_code": "NG",
    "state_code": "LA",
    "state_name": "Lagos",
    "city_name": "Lekki Phase 1",
    "delivery_area_code": null,
    "postal_code": null
  },
  "fulfillment_intent": {
    "mode": "delivery",
    "pickup_location_code": null,
    "locker_location_code": null
  }
}
```

## Request Rules

- `channel` must be `woocommerce` in this adapter
- `store_code` must distinguish storefronts like `uby` and `buybetter_shopify`
- `subtotal_amount` is the commercial cart subtotal before delivery charge
- `city_name` is the Woo customer city at request time
- `delivery_area_code` may be null in early entry flow
- `mode` may be:
  - `delivery`
  - `store_pickup`
  - `locker_pickup`
  - null if the customer has not chosen yet
- once the customer has chosen a fulfillment path, the plugin should send that explicit mode instead of leaving it null
- during revalidation, `pickup_location_code` or `locker_location_code` should be sent when the chosen path already resolved to a concrete location

## Response Shape

```json
{
  "quote_id": "qt_20260710_001",
  "expires_at": "2026-07-10T15:30:00Z",
  "allowed_modes": [
    "delivery",
    "store_pickup",
    "locker_pickup"
  ],
  "options": [
    {
      "option_code": "delivery.standard.lekki_phase_1",
      "mode": "delivery",
      "label": "Standard Delivery to Lekki Phase 1 (2-3 business days)",
      "checkout_delivery_charge_amount": 2500,
      "currency": "NGN",
      "pickup_location_code": null,
      "locker_location_code": null,
      "service_level_code": "standard",
      "provider_hint": null,
      "metadata": {
        "area_code": "lekki_phase_1",
        "display_group": "delivery"
      }
    }
  ],
  "messages": [],
  "debug": null
}
```

## Response Rules

- `quote_id` must be durable enough to persist on the Woo order
- `allowed_modes` tells Woo what mode tabs/options to render
- `options` is the real customer-choice list for the requested mode
- `checkout_delivery_charge_amount` is the customer-facing delivery charge
- `provider_hint` is optional metadata only in Phase 1
- `metadata` may carry backend-friendly values the plugin should persist unchanged
- `allowed_modes` may still list every valid mode even when `options` is filtered to one requested mode

## Failure Shape

```json
{
  "error_code": "serviceability_unavailable",
  "message": "No supported fulfillment options are available for this destination.",
  "retryable": false
}
```

## Failure Rules

- failures must be explicit
- the plugin must not invent its own delivery price if the API fails
- retryability should be declared so Woo can decide whether to refresh or block

## Phase 1 Behavior Rules

- quote logic owns same-day eligibility
- quote logic owns pickup and locker eligibility
- quote logic owns final customer-facing delivery charge
- Woo should only render returned options
- Woo should not recompute the delivery business rules independently

## Phase 1 Safe Fallback

If the quote endpoint is unavailable:

- block fulfillment selection if no trusted cached quote exists
- show a clear checkout message
- do not silently fall back to legacy snippet logic once migration is complete

## Persistence Rule

The plugin should persist:

- `quote_id`
- selected `option_code`
- selected `mode`
- returned `checkout_delivery_charge_amount`
- returned `metadata`

Those values then feed the order-meta contract.

## Related Contracts

- [Cart Titan Woo Order Meta Contract](/Users/kamsi/Downloads/odoo1/docs/cart-titan/contracts/Cart_Titan_Woo_Order_Meta_Contract.md:1)
- [Cart Titan Woo Plugin PRD](/Users/kamsi/Downloads/odoo1/docs/cart-titan/roadmap/Cart_Titan_Woo_Plugin_PRD.md:1)
