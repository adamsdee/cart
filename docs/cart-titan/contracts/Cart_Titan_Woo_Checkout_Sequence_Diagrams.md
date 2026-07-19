# Cart Titan Woo Checkout Sequence Diagrams

Date: `2026-07-10`

## Purpose

Show exactly which system does what in the Phase 1 Woo + Cart Titan checkout flow.

Actors:

- `Customer`
- `Woo storefront`
- `Cart Titan Woo plugin`
- `Cart Titan API`
- `Woo payment gateway`
- `Cart Titan order ingest`

## 1. Delivery Flow

```mermaid
sequenceDiagram
    actor Customer
    participant Woo as Woo storefront
    participant Plugin as Cart Titan Woo plugin
    participant CT as Cart Titan API
    participant Pay as Woo payment gateway
    participant Ingest as Cart Titan order ingest

    Customer->>Woo: Add products to cart
    Customer->>Woo: Open checkout
    Woo->>Plugin: Render fulfillment entry UI
    Customer->>Plugin: Select mode = delivery
    Plugin->>CT: Quote request(cart, subtotal, destination, mode=delivery)
    CT-->>Plugin: Allowed delivery options + prices
    Plugin-->>Customer: Show delivery options
    Customer->>Plugin: Select one delivery option
    Plugin->>Woo: Persist quote + selected option in session
    Customer->>Woo: Enter address/contact details
    Customer->>Pay: Complete payment
    Pay-->>Woo: Payment result
    Woo->>Plugin: Order created
    Plugin->>Woo: Write normalized fulfillment meta
    Plugin->>Ingest: Send normalized order packet
    Ingest-->>Plugin: Ack / idempotent accept
```

## 2. Store Pickup Flow

```mermaid
sequenceDiagram
    actor Customer
    participant Woo as Woo storefront
    participant Plugin as Cart Titan Woo plugin
    participant CT as Cart Titan API
    participant Pay as Woo payment gateway
    participant Ingest as Cart Titan order ingest

    Customer->>Woo: Add products to cart
    Customer->>Woo: Open checkout
    Woo->>Plugin: Render fulfillment entry UI
    Customer->>Plugin: Select mode = store pickup
    Plugin->>CT: Quote request(cart, subtotal, store context, mode=store_pickup)
    CT-->>Plugin: Allowed pickup locations
    Plugin-->>Customer: Show pickup locations
    Customer->>Plugin: Select pickup location
    Plugin->>Woo: Persist quote + pickup selection in session
    Customer->>Woo: Enter contact details
    Customer->>Pay: Complete payment
    Pay-->>Woo: Payment result
    Woo->>Plugin: Order created
    Plugin->>Woo: Write normalized fulfillment meta
    Plugin->>Ingest: Send normalized order packet
    Ingest-->>Plugin: Ack / idempotent accept
```

## 3. Locker Pickup Flow

```mermaid
sequenceDiagram
    actor Customer
    participant Woo as Woo storefront
    participant Plugin as Cart Titan Woo plugin
    participant CT as Cart Titan API
    participant Pay as Woo payment gateway
    participant Ingest as Cart Titan order ingest

    Customer->>Woo: Add products to cart
    Customer->>Woo: Open checkout
    Woo->>Plugin: Render fulfillment entry UI
    Customer->>Plugin: Select mode = locker pickup
    Plugin->>CT: Quote request(cart, subtotal, destination if needed, mode=locker_pickup)
    CT-->>Plugin: Allowed locker options
    Plugin-->>Customer: Show locker options
    Customer->>Plugin: Select locker option
    Plugin->>Woo: Persist quote + locker selection in session
    Customer->>Woo: Enter contact details
    Customer->>Pay: Complete payment
    Pay-->>Woo: Payment result
    Woo->>Plugin: Order created
    Plugin->>Woo: Write normalized fulfillment meta
    Plugin->>Ingest: Send normalized order packet
    Ingest-->>Plugin: Ack / idempotent accept
```

## Modeling Rule

Important distinction:

- `fulfillment mode` = broad customer choice
- `fulfillment option` = concrete selectable option under that mode

Examples:

- mode: `delivery`
  - option: `delivery.standard.lekki_phase_1`
  - option: `delivery.same_day.ikoyi`

- mode: `store_pickup`
  - option: `store_pickup.lekki_store`
  - option: `store_pickup.surulere_store`

- mode: `locker_pickup`
  - option: `locker_pickup.fez.lekki_smart_locker`

So:

- `Fez` is not the mode
- `Fez locker` is one option under the `locker_pickup` mode

## System Responsibility Summary

### Woo storefront

- catalog presentation
- cart
- customer form fields
- payment
- order creation

### Cart Titan Woo plugin

- fulfillment UI injection
- quote request
- returned option rendering
- session persistence
- order meta persistence
- post-order ingest call

### Cart Titan API

- allowed modes
- allowed options
- pricing
- same-day eligibility
- pickup eligibility
- locker eligibility
- provider-side fulfillment intelligence

## Phase 1 Rule

Woo still owns checkout and payment.

Cart Titan owns fulfillment intelligence.
