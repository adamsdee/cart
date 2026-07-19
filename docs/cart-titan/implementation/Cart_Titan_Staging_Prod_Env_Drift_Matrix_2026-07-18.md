# Cart Titan Staging Prod Env Drift Matrix

Date: `2026-07-18`

This note records the actual live `Cart Titan` configuration drift observed directly on the Hetzner hosts.

It is **not** based only on repo templates.
It is based on SSH inspection of the running production and staging hosts.

## Hosts Checked

- production host:
  - `internal-tools-app-01`
  - `91.98.195.7`
- staging host:
  - `ymir-staging-app-01`
  - `167.233.146.52`

## Core Conclusion

Yes, the staging environment is missing part of the production Cart Titan env surface.

This is real drift, not just a documentation issue.

The drift exists in three layers:

- deployment path drift
- service-composition drift
- environment-variable drift

## Deployment Path Drift

| Environment | Compose working dir | Compose env/stack path |
| --- | --- | --- |
| Production | `/srv/cart-titan/docs/cart-titan/deploy/hetzner` | repo-aligned production path |
| Staging | `/srv/cart-titan-staging/docs/cart-titan/deploy/hetzner` | separate staging path, different root |

Operational meaning:

- staging is not using the same deploy root as production
- this makes parity harder to maintain
- any update process that assumes one shared path shape can drift silently

## Service Composition Drift

### Production containers observed

- `cart-titan-postgres`
- `cart-titan-redis`
- `cart-titan-api`
- `cart-titan-web`

### Staging containers observed

- `cart-titan-postgres`
- `cart-titan-api`
- `cart-titan-web`

Missing in staging:

- `cart-titan-redis`

Operational meaning:

- production is running the intended 4-container stack
- staging is running a 3-container stack
- any feature that assumes Redis-backed caching exists in staging is not truly parity-tested there

## API Env Surface Drift

### Variables present in both production and staging

- `APP_ENV`
- `CART_TITAN_DATABASE_URL`
- `CART_TITAN_AUTH_JWT_SECRET`
- `CART_TITAN_AUTH_TOKEN_TTL_MINUTES`
- `CART_TITAN_AUTH_COOKIE_SECURE`
- `CART_TITAN_AUTH_COOKIE_SAMESITE`
- `CART_TITAN_YMIR_INGEST_SECRET`
- `CART_TITAN_AUTH_SEED_ADMIN_EMAIL`
- `CART_TITAN_AUTH_SEED_ADMIN_NAME`
- `CART_TITAN_AUTH_SEED_ADMIN_PASSWORD`
- `OBJECT_STORAGE_ENDPOINT`
- `OBJECT_STORAGE_BUCKET`
- `OBJECT_STORAGE_PREFIX`
- `OBJECT_STORAGE_REGION`
- `OBJECT_STORAGE_ACCESS_KEY_ID`
- `OBJECT_STORAGE_SECRET_ACCESS_KEY`
- `OBJECT_STORAGE_PUBLIC_BASE_URL`
- `OBJECT_STORAGE_USE_PATH_STYLE`

### Present in production but missing from staging

- `CART_TITAN_CACHE_REDIS_URL`
- `CART_TITAN_CACHE_REDIS_TTL_SECONDS`

Operational meaning:

- production has the Redis-backed cache configured
- staging does not
- staging therefore does not prove the same cache-backed runtime path as production

### Present in staging in extra form, but not needed in production

- `CART_TITAN_OBJECT_STORAGE_ENDPOINT`
- `CART_TITAN_OBJECT_STORAGE_BUCKET`
- `CART_TITAN_OBJECT_STORAGE_PREFIX`
- `CART_TITAN_OBJECT_STORAGE_REGION`
- `CART_TITAN_OBJECT_STORAGE_ACCESS_KEY_ID`
- `CART_TITAN_OBJECT_STORAGE_SECRET_ACCESS_KEY`
- `CART_TITAN_OBJECT_STORAGE_PUBLIC_BASE_URL`
- `CART_TITAN_OBJECT_STORAGE_USE_PATH_STYLE`

Operational meaning:

- staging currently has duplicate object-storage-style variables using both:
  - unprefixed `OBJECT_STORAGE_*`
  - prefixed `CART_TITAN_OBJECT_STORAGE_*`
- the runtime config uses the unprefixed `OBJECT_STORAGE_*` aliases
- so the prefixed staging-only copies are redundant noise unless the config model is later changed

## Web / Stack Drift

### Production stack env observed

- `CART_TITAN_POSTGRES_PORT`
- `CART_TITAN_API_PORT`
- `CART_TITAN_WEB_PORT`
- `VITE_CART_TITAN_API_URL=https://orders.buybetter.ng/api`

### Staging stack env

The staging compose metadata proves a stack env file exists at:

- `/srv/cart-titan-staging/docs/cart-titan/deploy/hetzner/stack.env`

But the direct host path originally checked from the old assumption did not exist because staging does **not** live under `/srv/cart-titan`.

That means the earlier “missing env file” impression was partly caused by the wrong path assumption, but the cache/runtime drift remains real.

## Prod vs Staging Matrix

| Category | Production | Staging | Status |
| --- | --- | --- | --- |
| Deploy root | `/srv/cart-titan/...` | `/srv/cart-titan-staging/...` | drift |
| Redis container | yes | no | drift |
| Cache env vars | yes | no | drift |
| Core auth vars | yes | yes | aligned |
| Ymir ingest secret | yes | yes | aligned |
| Object storage base vars | yes | yes | aligned |
| Extra prefixed object storage vars | no | yes | drift / noise |
| Browser auth cookie flags | yes | yes | aligned |

## What This Means

The problem is not just “staging has fewer values.”

The real issue is:

- staging is not production-parity for the Redis-backed cache path
- staging carries redundant object-storage env keys
- staging and prod are not anchored to one obviously identical deploy shape

So if someone says:

- “staging proves Cart Titan exactly as production runs”

that statement is currently false.

## Recommended Fix

1. Make staging use the full 4-container Cart Titan stack:
   - add `cart-titan-redis`
2. Add:
   - `CART_TITAN_CACHE_REDIS_URL`
   - `CART_TITAN_CACHE_REDIS_TTL_SECONDS`
   to staging env
3. Remove redundant staging-only `CART_TITAN_OBJECT_STORAGE_*` duplicates unless the app config is deliberately changed to require them
4. Standardize staging and prod on the same deploy-shape conventions:
   - same directory convention
   - same compose structure
   - same env key surface
5. Treat differences as explicit feature toggles only, not accidental drift

## Bottom Line

After checking Hetzner directly:

- production is the cleaner, fuller Cart Titan runtime
- staging is missing Redis/cache parity
- staging also carries noisy duplicate object-storage env names

So yes, the staging Cart Titan env surface is genuinely incomplete compared with production.
