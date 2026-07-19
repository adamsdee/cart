# Ymir Payment Relay Integration Reference

Date: `2026-07-17`

## Purpose

This note explains exactly how the `BuyBetter Ymir Payment Relay` Woo plugin works, when it sends payment evidence, what route it calls, how the request is signed, what payload shape is sent, how duplicate protection works, and what `Ymir` does with the relay.

## 1. Ownership Boundary

This plugin does **not** replace the live `Paystack` gateway or move the real `Paystack` webhook away from WooCommerce.

The correct boundary is:

- `WooCommerce`
  - owns live checkout and live gateway ownership
  - receives the real provider result in the Woo order state and metadata
- `BuyBetter Ymir Payment Relay`
  - reads Woo order state and known Paystack-related metadata
  - builds a normalized relay event
  - signs and sends that event to `Ymir`
- `Ymir`
  - accepts the signed relay
  - stores the event
  - creates the reconciliation job
  - remains the place where independent gateway verification can happen later

## 2. Exact Woo Trigger Points

The plugin listens to:

1. `woocommerce_payment_complete`
   - sends relay attempt after Woo considers payment complete

2. `woocommerce_order_status_changed`
   - sends relay attempt after order status changes
   - trigger recorded as:
     - `woocommerce_order_status_changed:{new_status}`

3. Manual admin action
   - order sidebar button:
     - `Send relay now`
   - trigger recorded as:
     - `manual_admin_resend`

## 3. Relay Preconditions

The relay is skipped unless these conditions pass:

- relay is enabled
- `Ymir base URL` is set
- `Woo webhook secret` is set
- Woo payment method is Paystack-backed

If the relay is skipped automatically, the plugin records a skipped relay state on the Woo order instead of breaking checkout or admin.

## 4. Target Route And Headers

### Route

- `POST {Ymir base URL}/webhooks/woocommerce`

### Headers

- `Content-Type: application/json`
- `X-WC-Webhook-Signature: <base64 hmac sha256>`
- `X-WC-Webhook-Delivery-Id: <uuid>`
- `X-BuyBetter-Relay-Trigger: <trigger source>`

### Signature rule

The plugin signs the raw JSON body with:

- HMAC-SHA256
- shared secret = configured Woo webhook secret
- output encoding = base64

This matches the Woo -> `Ymir` webhook authenticity rule already expected by `Ymir`.

## 5. Payment Event Shape

The plugin builds a normalized event with these top-level fields:

```json
{
  "channel_code": "WOO_ECOM",
  "object_type": "payment_verification",
  "direction": "gateway_to_middleware",
  "external_id": "paystack:evt:evt_777",
  "canonical_ref": "woo_order:324065",
  "idempotency_key": "paystack:verify:PSK_REF_123456",
  "occurred_at": "2026-07-12T09:30:00Z",
  "payload": {
    "gateway_code": "paystack",
    "payment_reference": "PSK_REF_123456",
    "external_order_id": "324065",
    "canonical_order_ref": "woo_order:324065",
    "payment_state": "captured",
    "gateway_status_raw": "success",
    "amount_expected": 14500.0,
    "amount_verified": 14500.0,
    "currency": "NGN",
    "verified_at": "2026-07-12T09:30:00Z",
    "provider_transaction_reference": "txn_999",
    "raw_gateway_payload_json": {
      "provider": "paystack",
      "event": "woocommerce_order_payment_state",
      "payment_method": "paystack",
      "payment_method_title": "Paystack",
      "order_status": "processing",
      "meta_snapshot": {
        "_paystack_txn_ref": "PSK_REF_123456"
      }
    }
  }
}
```

## 6. How The Plugin Derives Important Fields

### `payment_reference`

Preferred from:

- Woo transaction id first
- then known Paystack reference meta keys such as:
  - `_paystack_txn_ref`
  - `_paystack_transaction_ref`
  - `_wc_paystack_txn_ref`
  - `paystack_reference`
  - `reference`

### `provider_transaction_reference`

Preferred from known Paystack transaction id fields such as:

- `_paystack_transaction_id`
- `_paystack_trans`
- `_wc_paystack_transaction_id`
- `paystack_transaction_id`

### `provider_event_reference`

Preferred from:

- `_paystack_event_id`
- `paystack_event_id`

### `payment_state`

Derived from Woo order status:

- `processing`, `completed` -> `captured`
- `refunded` -> `refunded`
- `cancelled` -> `cancelled`
- `failed` -> `failed`
- `pending`, `on-hold` -> `pending`
- anything else -> `manual_review`

### `external_id`

Preference order:

1. `paystack:evt:{provider_event_reference}`
2. `paystack:txn:{provider_transaction_reference}`
3. `paystack:ref:{payment_reference}`
4. fallback: `paystack:order:{order_id}:{payment_state}`

### `idempotency_key`

Preference order:

1. `paystack:evt:{provider_event_reference}`
2. `paystack:verify:{payment_reference}`
3. `paystack:txn:{provider_transaction_reference}`
4. fallback: `paystack:{order_id}:{payment_state}`

## 7. Duplicate Protection Rule

Before sending, the plugin compares:

- current `idempotency_key`
- current `payment_state`

against the last stored Woo relay snapshot.

If both match:

- relay is marked `duplicate_skipped`
- no new HTTP request is sent

If the payment state changed, the relay is allowed even if the order is the same.

That means:

- repeated `captured` evidence for the same payment reference is skipped
- a later `refunded` state for the same payment reference is **not** skipped

## 8. Woo Order Relay Snapshot Fields

The plugin stores relay result fields back on the Woo order:

- `_bb_ymir_last_relay_at`
- `_bb_ymir_last_relay_status`
- `_bb_ymir_last_relay_http_code`
- `_bb_ymir_last_relay_error`
- `_bb_ymir_last_relay_idempotency_key`
- `_bb_ymir_last_relay_payment_state`
- `_bb_ymir_last_relay_external_id`

Possible relay result states include:

- `sent`
- `http_failed`
- `request_failed`
- `duplicate_skipped`
- `skipped`

## 9. What Ymir Does With The Relay

`Ymir` accepts the signed request at:

- `POST /webhooks/woocommerce`

For normalized payment relay payloads:

- event `object_type` = `payment_verification`
- source system = `woocommerce`
- channel code stays `WOO_ECOM`

Expected downstream effect:

- one `payment_verification` event is stored
- one `reconciliation` job is queued

This is already covered by `ymir-backend` webhook tests.

## 10. Operational Rule

This plugin is the **relay seam**, not the final payment source of truth.

That means:

- it is correct for getting payment evidence out of Woo cleanly
- it is not pretending to be the original Paystack provider webhook
- `Ymir` still remains responsible for:
  - verification logic
  - reconciliation logic
  - finance-facing normalization
  - later cross-channel gateway architecture
