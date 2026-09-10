# Cart Titan Hetzner Deploy Assets

This folder contains the first deploy pack for `Cart Titan` on `internal-tools-app-01`.

## Scope

This deploy pack runs Cart Titan as its own stack:

- `cart-titan-postgres`
- `cart-titan-redis`
- `cart-titan-api`
- `cart-titan-web`

## Browser auth shape locked

Cart Titan browser auth is now cookie-session based.

- login returns user profile data only
- browser session lives in `cart_titan_session`
- state-changing browser requests must also send `X-CSRF-Token`
- CSRF source cookie is `cart_titan_csrf`
- frontend does not persist auth in `localStorage` or `sessionStorage`
- bearer auth remains a non-browser compatibility lane for tooling only

It does not merge Cart Titan into:

- `appraisal`
- `Ymir`
- `pricing tool`

## Live shape locked

- host:
  - `internal-tools-app-01`
  - public IP: `91.98.195.7`
  - private IP: `10.20.0.6`
- public app host:
  - `orders.buybetter.ng`
  - required DNS:
    - `A orders -> 91.98.195.7`
- staging host:
  - `orders-staging.buybetter.ng`
  - required DNS:
    - `A orders-staging -> 167.233.146.52`
- private ingest path for Ymir:
  - `http://10.20.0.6:18100/ingest/ymir/orders`
- Caddy serves:
  - `/api/* -> cart-titan-api`
  - `/ -> cart-titan-web`
- staging target:
  - `orders-staging.buybetter.ng` should terminate on `ymir-staging-app-01`
  - use a separate Cart Titan staging stack and separate DB there

## Frontend API origin rule

The Cart Titan browser bundle must call the API through the same origin:

- production frontend: `https://orders.buybetter.ng`
- staging frontend: `https://orders-staging.buybetter.ng`
- frontend API base: `/api`

Do not bake either public host into `VITE_CART_TITAN_API_URL`.

Why:

- Vite injects `VITE_*` values at build time
- if staging and production share a raw SHA image tag, a staging web image can be reused by production
- a production page that tries to call `https://orders-staging.buybetter.ng/api` will be blocked by production CSP
- same-origin `/api` lets Caddy route the request correctly on whichever host is serving the page

Required deploy guard:

- production image tags should be environment-scoped, for example `prod-<git_sha>`
- staging image tags should be environment-scoped, for example `staging-<git_sha>`
- `latest` and `staging-latest` may exist for convenience, but the deploy should use the environment-scoped immutable tag
- build-info healthchecks should compare against the raw Git SHA, not the environment-prefixed image tag
- public smoke tests should fail if any generated JS asset contains `https://orders.buybetter.ng/api` or `https://orders-staging.buybetter.ng/api`

## Expected host layout

- repo path:
  - `/srv/cart-titan`
- deploy files:
  - `/srv/cart-titan/docs/cart-titan/deploy/hetzner`
- API env must also include object storage settings for provider contract uploads:
  - endpoint
  - bucket
  - prefix
  - region
  - access key id
  - secret access key
  - optional public base URL
- API env should enable the shared storefront cache through:
  - `CART_TITAN_CACHE_REDIS_URL=redis://cart-titan-redis:6379/0`
  - optional `CART_TITAN_CACHE_REDIS_TTL_SECONDS=900`

## First start

```bash
cd /srv/cart-titan
docker compose \
  --env-file docs/cart-titan/deploy/hetzner/stack.env \
  -f docs/cart-titan/deploy/hetzner/docker-compose.cart-titan.yml \
  up -d --build
```

## Migration

```bash
cd /srv/cart-titan
docker compose \
  --env-file docs/cart-titan/deploy/hetzner/stack.env \
  -f docs/cart-titan/deploy/hetzner/docker-compose.cart-titan.yml \
  run --rm cart-titan-api sh -lc "cd /app && cart-titan-migrate"
```

## Seed auth

```bash
cd /srv/cart-titan
docker compose \
  --env-file docs/cart-titan/deploy/hetzner/stack.env \
  -f docs/cart-titan/deploy/hetzner/docker-compose.cart-titan.yml \
  run --rm cart-titan-api sh -lc "cd /app && cart-titan-bootstrap-auth"
```

Current seeded admin:

- email:
  - `admin@buybetter.ng`
- password:
  - `Buybetter@1`
- role:
  - `head_ops`

## Day-2 logs

```bash
cd /srv/cart-titan
docker compose \
  --env-file docs/cart-titan/deploy/hetzner/stack.env \
  -f docs/cart-titan/deploy/hetzner/docker-compose.cart-titan.yml \
  logs -f cart-titan-api cart-titan-web cart-titan-postgres cart-titan-redis
```

## Live proof snapshot

Verified on `2026-07-13`:

- Ymir prod at `10.20.0.4` successfully relayed a real Woo order into Cart Titan over the private network.
- proof order:
  - Woo order `324065`
  - canonical ref `woo_order:324065`
- persisted Cart Titan row:
  - `storefront_code=woocommerce`
  - `channel_code=WOO_ECOM`
  - `current_status=needs_printing`
  - `customer_name_snapshot=Olaitan Aboyade`
  - `checkout_delivery_charge_amount=2500.00`
- auth cleanup slice also verified:
  - `/api/auth/login` returns user payload only, not bearer token
  - session cookie is `HttpOnly; Secure; SameSite=lax`
  - `/api/auth/me` restores browser session from cookie
  - `/api/auth/logout` requires matching CSRF cookie/header and clears both cookies
