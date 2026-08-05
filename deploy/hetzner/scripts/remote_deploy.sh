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

run_migrations_with_retry() {
  local attempts="${MIGRATION_RETRY_ATTEMPTS:-8}"
  local delay="${MIGRATION_RETRY_DELAY_SECONDS:-5}"
  local attempt

  for attempt in $(seq 1 "$attempts"); do
    if compose run --rm cart-titan-api sh -lc "cd /app && cart-titan-migrate"; then
      echo "==> migrations applied"
      return 0
    fi

    if [ "$attempt" -lt "$attempts" ]; then
      echo "==> migration attempt ${attempt}/${attempts} failed, retrying in ${delay}s"
      sleep "$delay"
    fi
  done

  echo "==> migrations failed after ${attempts} attempt(s)" >&2
  return 1
}

run_rbac_sync_with_retry() {
  local attempts="${RBAC_SYNC_RETRY_ATTEMPTS:-8}"
  local delay="${RBAC_SYNC_RETRY_DELAY_SECONDS:-5}"
  local attempt

  for attempt in $(seq 1 "$attempts"); do
    if compose run --rm cart-titan-api sh -lc "cd /app && cart-titan-sync-rbac"; then
      echo "==> rbac synced"
      return 0
    fi

    if [ "$attempt" -lt "$attempts" ]; then
      echo "==> rbac sync attempt ${attempt}/${attempts} failed, retrying in ${delay}s"
      sleep "$delay"
    fi
  done

  echo "==> rbac sync failed after ${attempts} attempt(s)" >&2
  return 1
}

echo "==> ensuring stateful services are running"
compose up -d cart-titan-postgres cart-titan-redis

if [ "${SKIP_IMAGE_PULL:-false}" != "true" ]; then
  echo "==> pulling cart titan app images"
  compose pull cart-titan-api cart-titan-web
else
  echo "==> skipping image pull because SKIP_IMAGE_PULL=true"
fi

echo "==> migrating cart titan schema"
run_migrations_with_retry

echo "==> syncing cart titan rbac"
run_rbac_sync_with_retry

echo "==> applying cart titan runtime stack"
compose up -d --remove-orphans

echo "==> cart titan deploy complete"
