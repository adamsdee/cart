#!/usr/bin/env bash
set -euo pipefail

DEPLOY_ROOT="${1:-}"
if [ -z "$DEPLOY_ROOT" ]; then
  echo "usage: remote_deploy.sh <deploy_root>" >&2
  exit 2
fi

STACK_ENV="${DEPLOY_ROOT}/stack.env"
COMPOSE_FILE="${DEPLOY_ROOT}/docker-compose.cart-titan.runtime.yml"
BACKEND_ENV="${DEPLOY_ROOT}/backend.env"
POSTGRES_ENV="${DEPLOY_ROOT}/postgres.env"

for required in "$STACK_ENV" "$COMPOSE_FILE" "$BACKEND_ENV" "$POSTGRES_ENV"; do
  if [ ! -f "$required" ]; then
    echo "missing required deploy file: $required" >&2
    exit 2
  fi
done

compose() {
  (
    cd "$DEPLOY_ROOT"
    docker compose --env-file stack.env -f "$(basename "$COMPOSE_FILE")" "$@"
  )
}

clear_storefront_config_cache() {
  echo "==> clearing storefront config cache"
  compose exec -T cart-titan-redis sh -lc '
    keys="$(redis-cli --scan --pattern "storefront_config:*")"
    if [ -n "$keys" ]; then
      printf "%s\n" "$keys" | xargs redis-cli del >/dev/null
    fi
  '
  echo "==> storefront config cache cleared"
}

pull_app_images() {
  (
    cd "$DEPLOY_ROOT"
    timeout "${IMAGE_PULL_TIMEOUT_SECONDS:-180}" \
      docker compose --env-file stack.env -f "$(basename "$COMPOSE_FILE")" \
      pull --quiet cart-titan-api cart-titan-web
  )
}

echo "==> ensuring stateful services are running"
compose up -d cart-titan-postgres cart-titan-redis

if [ -z "$(compose ps -q cart-titan-notification-handoff)" ]; then
  available_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  echo "==> notification handoff capacity: ${available_kb} KiB available; worker limit 256 MiB"
  if [ "$available_kb" -lt 524288 ]; then
    echo "insufficient memory headroom for first notification handoff deployment" >&2
    exit 1
  fi
fi

if [ -z "$(compose ps -q cart-titan-fez-booking)" ]; then
  available_kb="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  echo "==> FEZ booking capacity: ${available_kb} KiB available; worker limit 256 MiB"
  if [ "$available_kb" -lt 524288 ]; then
    echo "insufficient memory headroom for first FEZ booking worker deployment" >&2
    exit 1
  fi
fi

if [ "${SKIP_IMAGE_PULL:-false}" != "true" ]; then
  echo "==> pulling cart titan app images"
  pull_app_images
else
  echo "==> skipping image pull because SKIP_IMAGE_PULL=true"
fi

echo "==> migrating cart titan schema"
compose run --rm --no-deps cart-titan-api sh -lc "cd /app && cart-titan-migrate"
echo "==> migrations applied"
# Approved initial owner; idempotent binding refuses implicit reassignment.
compose run --rm --no-deps cart-titan-api python -m app.cli.bootstrap_access_owner --email admin@buybetter.ng --manager-email bunmi@buybetter.ng --manager-email fure@buybetter.ng --manager-email temi@buybetter.ng

echo "==> syncing cart titan rbac"
compose run --rm --no-deps cart-titan-api sh -lc "cd /app && cart-titan-sync-rbac"
echo "==> rbac synced"

echo "==> seeding standard delivery coverage"
compose run --rm --no-deps cart-titan-api sh -lc "cd /app && cart-titan-seed-standard-delivery data/standard_delivery_lgas.json"
echo "==> standard delivery coverage seeded"

echo "==> backfilling printable order delivery mappings"
compose run --rm --no-deps cart-titan-api sh -lc "cd /app && cart-titan-backfill-order-delivery-mappings --apply"
echo "==> printable order delivery mappings backfilled"

clear_storefront_config_cache

# Persist the explicit environment-specific worker gate. Staging never sends
# background bookings to the real provider; isolated fixtures exercise execution.
python3 - "$STACK_ENV" "${CART_TITAN_FEZ_BOOKING_WORKER_ENABLED:-false}" <<'PYCONFIG'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
key = "CART_TITAN_FEZ_BOOKING_WORKER_ENABLED="
lines = [line for line in path.read_text().splitlines() if not line.startswith(key)]
path.write_text("\n".join([*lines, key + sys.argv[2]]) + "\n")
PYCONFIG

# The release pipeline opts production into the verified Woo bridge only.
python3 - "$STACK_ENV" "${CART_TITAN_WOO_FULFILLMENT_SYNC_ENABLED:-false}" <<'PYWOO'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
key = "CART_TITAN_WOO_FULFILLMENT_SYNC_ENABLED="
lines = [line for line in path.read_text().splitlines() if not line.startswith(key)]
path.write_text("\n".join([*lines, key + sys.argv[2]]) + "\n")
PYWOO

echo "==> applying cart titan runtime stack"
compose up -d --remove-orphans --pull never

echo "==> cart titan deploy complete"
