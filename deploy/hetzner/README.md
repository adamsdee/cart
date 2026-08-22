# Cart Titan Hetzner Deploy Assets

<!-- Redeploy trigger note: this file sits under deploy/hetzner so a harmless docs-only staging commit can intentionally retrigger production deploys when the target code is already on branch. -->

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

## Expected host layout

- repo path:
  - `/srv/cart-titan`
- deploy files:
  - `/srv/cart-titan/deploy/hetzner`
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
  --env-file deploy/hetzner/stack.env \
  -f deploy/hetzner/docker-compose.cart-titan.yml \
  up -d --build
```

## GHCR runtime deploy

The live `GitHub Actions` lane should not build on the Cart Titan host.
It should:

- build `cart-titan-api` and `cart-titan-web` on `ubuntu-latest`
- push both images to `GHCR`
- use the `ymir-internal-tools` self-hosted runner to SSH into the live Cart Titan host
- pull the pinned images and restart the runtime there

The runtime compose file for that lane is:

- `deploy/hetzner/docker-compose.cart-titan.runtime.yml`

The remote scripts for that lane are:

- `deploy/hetzner/scripts/remote_deploy.sh`
- `deploy/hetzner/scripts/remote_healthcheck.sh`

## Strict interstate revert switch

The interstate provider-choice checkout fix now has a strict runtime flag:

- `CART_TITAN_INTERSTATE_PROVIDER_RATE_CARD_ENABLED=true`

If you need an immediate rollback without reverting code:

- set `CART_TITAN_INTERSTATE_PROVIDER_RATE_CARD_ENABLED=false` in `deploy/hetzner/backend.env`
- restart `cart-titan-api`

That disables the fixed ABC/FEZ interstate fanout and returns Cart Titan to the pre-fix runtime path.

There is also a manual GitHub Actions workflow for this:

- `.github/workflows/cart-titan-toggle-interstate-provider-rate-card.yml`

It:

- backs up the current `backend.env` on the host
- flips the flag on `production` or `staging`
- restarts only `cart-titan-api`
- verifies local API health after the restart

The production workflow should use the `cart-titan-production` GitHub environment and the secret:

- `CART_TITAN_DEPLOY_SSH_KEY`

It should not depend on the broad `ymir_internal` runner key.
For package pulls, the workflow should use its own short-lived `GITHUB_TOKEN` with `packages: read`.

## Migration

```bash
cd /srv/cart-titan
docker compose \
  --env-file deploy/hetzner/stack.env \
  -f deploy/hetzner/docker-compose.cart-titan.yml \
  run --rm cart-titan-api sh -lc "cd /app && cart-titan-migrate"
```

## Seed auth

```bash
cd /srv/cart-titan
docker compose \
  --env-file deploy/hetzner/stack.env \
  -f deploy/hetzner/docker-compose.cart-titan.yml \
  run --rm cart-titan-api sh -lc "cd /app && cart-titan-bootstrap-auth"
```

## RBAC sync

Run this after migrations on every deploy so live role and permission rows cannot drift from the code contract.

```bash
cd /srv/cart-titan
docker compose \
  --env-file deploy/hetzner/stack.env \
  -f deploy/hetzner/docker-compose.cart-titan.yml \
  run --rm cart-titan-api sh -lc "cd /app && cart-titan-sync-rbac"
```

Important:

- `cart-titan-sync-rbac` is authoritative for:
  - `auth_permission`
  - `auth_role`
  - `auth_role_permission`
- it restores missing permissions and missing role-permission mappings
- the production deploy script now runs it automatically immediately after migrations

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
  --env-file deploy/hetzner/stack.env \
  -f deploy/hetzner/docker-compose.cart-titan.yml \
  logs -f cart-titan-api cart-titan-web cart-titan-postgres cart-titan-redis
```

## Build metadata endpoint

The API now exposes a deploy fingerprint at:

- `GET /api/build-info`

Response shape:

- `service`
- `package_version`
- `git_sha`
- `build_timestamp_utc`
- `api_contract_version`

The deploy env now carries:

- `CART_TITAN_BUILD_GIT_SHA`
- `CART_TITAN_BUILD_TIMESTAMP_UTC`
- `CART_TITAN_API_CONTRACT_VERSION`

That gives live proof of exactly which API build is serving the frontend.

## Guardrailed host smoke

`deploy/hetzner/scripts/remote_healthcheck.sh` now checks:

- local API health
- local web reachability
- public `/api/build-info`
- optional exact `git_sha`
- optional exact `api_contract_version`
- authenticated settings contracts:
  - `/api/settings/users/meta`
  - `/api/settings/users`
  - `/api/settings/coverage/meta`
  - `/api/settings/coverage`

Example:

```bash
cd /srv/cart-titan/deploy/hetzner
EXPECTED_GIT_SHA=<commit-sha> \
EXPECTED_API_CONTRACT_VERSION=cart-titan-2026-08-04.1 \
PUBLIC_API_BASE_URL=https://orders.buybetter.ng/api \
./scripts/remote_healthcheck.sh /srv/cart-titan/deploy/hetzner
```

## Full API-only deploy

Use this when changing backend files on the live Cart Titan host without risking a
partial file copy.

Script:

- `deploy/hetzner/scripts/deploy_api_full.sh`

What it does:

- refuses partial-file deploy mode
- refuses dirty `cart-titan-api` or `deploy/hetzner` trees unless explicitly overridden
- syncs the full `cart-titan-api/` tree
- syncs the live deploy files under `deploy/hetzner/`
- ensures `cart-titan-postgres` and `cart-titan-redis` are up
- rebuilds only `cart-titan-api`
- runs `cart-titan-migrate`
- runs `cart-titan-sync-rbac`
- starts the refreshed `cart-titan-api` only after schema/RBAC are current
- runs the host smoke with build-info and settings-contract assertions

Example:

```bash
cd /Users/kamsi/Downloads/odoo1/cart-titan
deploy/hetzner/scripts/deploy_api_full.sh \
  root@orders-host \
  /srv/cart-titan \
  https://orders.buybetter.ng/api
```

Override only if you intentionally understand the risk:

- `ALLOW_DIRTY_WORKTREE=true`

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
