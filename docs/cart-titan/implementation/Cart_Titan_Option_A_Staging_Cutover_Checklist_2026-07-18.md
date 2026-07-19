# Cart Titan Option A Staging Cutover Checklist

Date: 2026-07-18

## Decision

Use one canonical commerce identity per real store.

For the current Woo surface:

- store: `UBY`
- canonical `store_code`: `uby`
- one Woo app identity per environment
- one Cart Titan plugin configuration per environment

Do not model staging as a second logical Woo store. It is the same store shape in a different environment.

## What Cart Titan actually needs

`Cart Titan` does **not** read Woo consumer key or consumer secret directly.

Its storefront adapter auth today is:

- `CART_TITAN_STOREFRONT_SHARED_SECRET`
  - used by `POST /api/v1/storefront/woo/quotes`
  - checked in [storefront.py](/Users/kamsi/Downloads/odoo1/cart-titan-api/app/api/routes/storefront.py:14)
- `CART_TITAN_YMIR_INGEST_SECRET`
  - used by `POST /ingest/ymir/orders`
  - checked in [ingest.py](/Users/kamsi/Downloads/odoo1/cart-titan-api/app/api/routes/ingest.py:18)

The Woo plugin sends:

- `Authorization: Bearer <storefront_secret>` for quotes
- `X-Cart-Titan-Ingest-Secret: <ingest_secret>` for post-order ingest

Source:

- [class-ct-woo-client.php](/Users/kamsi/Downloads/odoo1/cart-titan-woo-plugin/includes/class-ct-woo-client.php:17)
- [class-ct-woo-settings.php](/Users/kamsi/Downloads/odoo1/cart-titan-woo-plugin/includes/class-ct-woo-settings.php:111)

## What Ymir actually needs

`Ymir` is where the Woo API credentials live.

Exact staging env keys:

- `MIDDLEWARE_WOOCOMMERCE_URL`
- `MIDDLEWARE_WOOCOMMERCE_CONSUMER_KEY`
- `MIDDLEWARE_WOOCOMMERCE_CONSUMER_SECRET`
- `MIDDLEWARE_WEBHOOK_WOOCOMMERCE_SECRET`

Source:

- [config.py](/Users/kamsi/Downloads/odoo1/ymir-backend/app/config.py:64)
- [inspect_woocommerce_orders.py](/Users/kamsi/Downloads/odoo1/ymir-backend/scripts/inspect_woocommerce_orders.py:36)

## Staging env values to set

### Cart Titan staging

In the staging Cart Titan backend env file, make sure these exist:

```env
CART_TITAN_STOREFRONT_SHARED_SECRET=<staging_cart_titan_storefront_secret>
CART_TITAN_YMIR_INGEST_SECRET=<staging_cart_titan_ingest_secret>
CART_TITAN_CACHE_REDIS_URL=redis://cart-titan-redis:6379/0
CART_TITAN_CACHE_REDIS_TTL_SECONDS=900
```

Also keep the staging object storage values on the unprefixed keys actually used by runtime:

```env
OBJECT_STORAGE_ENDPOINT=...
OBJECT_STORAGE_BUCKET=bbdispatch
OBJECT_STORAGE_PREFIX=cart-titan/staging
OBJECT_STORAGE_REGION=eu-central
OBJECT_STORAGE_ACCESS_KEY_ID=...
OBJECT_STORAGE_SECRET_ACCESS_KEY=...
OBJECT_STORAGE_PUBLIC_BASE_URL=
OBJECT_STORAGE_USE_PATH_STYLE=false
```

### Ymir staging

In the staging Ymir backend env file, set:

```env
MIDDLEWARE_WOOCOMMERCE_URL=<staging_woo_base_url>
MIDDLEWARE_WOOCOMMERCE_CONSUMER_KEY=<staging_woo_consumer_key>
MIDDLEWARE_WOOCOMMERCE_CONSUMER_SECRET=<staging_woo_consumer_secret>
MIDDLEWARE_WEBHOOK_WOOCOMMERCE_SECRET=<staging_woo_webhook_secret>
```

If staging Ymir sends into staging Cart Titan, also confirm:

```env
MIDDLEWARE_CART_TITAN_INGEST_URL=<staging_cart_titan_ingest_url>
MIDDLEWARE_CART_TITAN_INGEST_SECRET=<staging_cart_titan_ingest_secret>
```

## Woo plugin staging settings

In the Woo plugin admin page for staging:

- `Cart Titan API Base URL` = staging Cart Titan public base
- `Store Code` = `uby`
- `Storefront Secret` = same value as `CART_TITAN_STOREFRONT_SHARED_SECRET`
- `Ingest Secret` = same value as `CART_TITAN_YMIR_INGEST_SECRET`

Do not put Woo consumer key or consumer secret into the Cart Titan plugin. That is not how this plugin authenticates.

## Redis parity

Staging currently has no `cart-titan-redis` container.

That means staging is not infrastructure-parity with prod for storefront config caching.

Before relying on staging as the truth lane:

1. add `cart-titan-redis` to staging compose
2. set `CART_TITAN_CACHE_REDIS_URL`
3. restart the staging Cart Titan stack
4. verify the API container sees the Redis env

## What I need from you

I do **not** need anything else from you to identify the variable names.

What you still need in hand to populate staging is just the real secret material:

- staging Woo consumer key
- staging Woo consumer secret
- staging Woo webhook secret
- staging Cart Titan storefront shared secret
- staging Cart Titan ingest secret

## Safe cutover order

1. Update staging Cart Titan env with shared secrets and Redis.
2. Restart staging Cart Titan.
3. Update staging Ymir env with Woo credentials and webhook secret.
4. Restart staging Ymir.
5. Update the staging Woo plugin settings to use the same staging Cart Titan secrets.
6. Run one quote test.
7. Run one order ingest test.
8. Run one Woo webhook test into staging Ymir.

## Important clarification

If your immediate task is “update the staging env file with the staging consumer secret and key,” that env file is the `Ymir` staging env, not the `Cart Titan` staging env.
