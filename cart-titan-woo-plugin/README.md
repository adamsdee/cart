# Cart Titan Woo Plugin

Thin WooCommerce adapter that:

- fetches fulfillment options from `Cart Titan`
- collects explicit fulfillment intent at checkout
- exposes them as native Woo shipping rates
- revalidates the chosen option on place order
- writes normalized quote facts to Woo order meta
- relays checkout, paid, processing, and completed order facts into `Cart Titan`
- shows Cart Titan fulfillment and FEZ locker submission status on Woo orders

## Settings

Configure from `Settings -> Cart Titan Woo`:

- `Cart Titan API Base URL`
- `Store Code`
- `Storefront Secret`
- `Ingest Secret`
- `Request Timeout Seconds`
- `Enable quote-powered checkout`
- `Enable post-order ingest`
- `Debug logging`

Current staging defaults in this repo:

- `Cart Titan API Base URL` = `https://orders-staging.buybetter.ng/api`
- `Store Code` = `uby`

## Current shape

This is the first in-repo versioned plugin scaffold. It is designed to replace snippet-era delivery logic with one controlled adapter boundary.

Operational rules already enforced:

- customer chooses `delivery`, `store pickup`, or `locker pickup` before shipping-rate selection
- selected fulfillment intent is persisted in Woo session
- checkout options are sourced from `Cart Titan`
- repeated checkout refreshes reuse the active quote when the checkout state is unchanged and the quote has not expired
- quote requests send the active fulfillment mode and, on revalidation, the selected pickup or locker code where relevant
- virtual-only carts, including digital gift cards, bypass Cart Titan fulfillment selection while retaining checkout stock validation
- no plugin-side price computation
- order placement revalidates the selected option
- normalized order meta is persisted for downstream ingest
- post-order ingest forwards canonical `service_level_code` from Woo order meta into `Cart Titan`
- completed-order ingest forwards `source_order_status=completed` and `source_ingest_context=order_ingest_completed`; Cart Titan uses that as the current Woo-processing stopgap trigger for Abuja FEZ locker submission
- post-order ingest stores the returned Cart Titan operation id on the Woo order
- FEZ locker Woo rows can show Cart Titan internal status plus FEZ submission/webhook status when the backend lookup endpoint is deployed

## Remaining follow-on work

- richer storefront UX for explicit pickup or locker context when needed
- packaging and live install workflow
