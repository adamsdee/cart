#!/usr/bin/env bash
set -euo pipefail

DEPLOY_ROOT="${1:-}"
if [ -z "$DEPLOY_ROOT" ]; then
  echo "usage: remote_healthcheck.sh <deploy_root>" >&2
  exit 2
fi

STACK_ENV="${DEPLOY_ROOT}/stack.env"
COMPOSE_FILE="${DEPLOY_ROOT}/docker-compose.cart-titan.runtime.yml"

if [ ! -f "$STACK_ENV" ] || [ ! -f "$COMPOSE_FILE" ]; then
  echo "missing stack env or runtime compose file under ${DEPLOY_ROOT}" >&2
  exit 2
fi

set -a
. "$STACK_ENV"
set +a

PUBLIC_API_BASE_URL="${PUBLIC_API_BASE_URL:-${VITE_CART_TITAN_API_URL:-https://orders.buybetter.ng/api}}"
SMOKE_ADMIN_EMAIL="${SMOKE_ADMIN_EMAIL:-admin@buybetter.ng}"
EXPECTED_GIT_SHA="${EXPECTED_GIT_SHA:-}"
EXPECTED_API_CONTRACT_VERSION="${EXPECTED_API_CONTRACT_VERSION:-}"

compose() {
  (
    cd "$DEPLOY_ROOT"
    docker compose --env-file stack.env -f "$(basename "$COMPOSE_FILE")" "$@"
  )
}

failures=0
RETRY_ATTEMPTS="${RETRY_ATTEMPTS:-6}"
RETRY_DELAY_SECONDS="${RETRY_DELAY_SECONDS:-5}"

check_compose_service_running() {
  local service="$1"
  local output=""

  for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
    output="$(compose ps --services --status running)"
    if grep -qx "$service" <<<"$output"; then
      echo "ok: compose service $service running"
      return 0
    fi
    sleep "$RETRY_DELAY_SECONDS"
  done

  echo "fail: compose service $service not running"
  failures=$((failures + 1))
}

check_http_contains() {
  local url="$1"
  local label="$2"
  local expected="${3:-}"
  local response=""

  for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
    response="$(curl -fsS "$url" 2>/dev/null || true)"
    if [ -n "$expected" ]; then
      if grep -q "$expected" <<<"$response"; then
        echo "ok: $label"
        return 0
      fi
    elif [ -n "$response" ]; then
      echo "ok: $label"
      return 0
    fi
    sleep "$RETRY_DELAY_SECONDS"
  done

  echo "fail: $label"
  failures=$((failures + 1))
}

check_http_head() {
  local url="$1"
  local label="$2"

  for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
    if curl -fsSI "$url" >/dev/null 2>&1; then
      echo "ok: $label"
      return 0
    fi
    sleep "$RETRY_DELAY_SECONDS"
  done

  echo "fail: $label"
  failures=$((failures + 1))
}

fetch_json() {
  local url="$1"
  local auth_header="${2:-}"
  local response=""

  for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
    if [ -n "$auth_header" ]; then
      response="$(curl -fsS -H "$auth_header" "$url" 2>/dev/null || true)"
    else
      response="$(curl -fsS "$url" 2>/dev/null || true)"
    fi
    if [ -n "$response" ]; then
      printf '%s' "$response"
      return 0
    fi
    sleep "$RETRY_DELAY_SECONDS"
  done

  return 1
}

mint_admin_token() {
  local email="$1"
  docker exec -i -w /app cart-titan-api python - "$email" <<'PY'
import sys

from app.config import RuntimeSettings
from app.db.session import SessionLocal
from app.repositories.auth import get_user_by_email
from app.services.auth_sessions import issue_session

email = sys.argv[1]
settings = RuntimeSettings()
with SessionLocal() as db:
    user = get_user_by_email(db, email)
    if user is None or not user.is_active:
        raise SystemExit(3)
    # Root-only operational credential, never issued by an HTTP login route.
    token, _ = issue_session(db, user, settings, auth_method="deployment_probe")
    print(token)
PY
}

json_field() {
  local key_path="$1"
  python3 -c '
import json
import sys

path = sys.argv[1].split(".")
value = json.load(sys.stdin)
for segment in path:
    if isinstance(value, dict) and segment in value:
        value = value[segment]
    else:
        raise SystemExit(2)
if isinstance(value, (dict, list)):
    print(json.dumps(value))
else:
    print(value)
' "$key_path"
}

check_json_field_equals() {
  local url="$1"
  local label="$2"
  local key_path="$3"
  local expected="$4"
  local auth_header="${5:-}"
  local body=""
  local actual=""

  body="$(fetch_json "$url" "$auth_header" || true)"
  if [ -z "$body" ]; then
    echo "fail: $label"
    failures=$((failures + 1))
    return 0
  fi

  actual="$(printf '%s' "$body" | json_field "$key_path" 2>/dev/null || true)"
  if [ "$actual" = "$expected" ]; then
    echo "ok: $label"
    return 0
  fi

  echo "fail: $label (expected $expected, got ${actual:-<missing>})"
  failures=$((failures + 1))
}

check_json_has_key() {
  local url="$1"
  local label="$2"
  local key_path="$3"
  local auth_header="${4:-}"
  local body=""

  body="$(fetch_json "$url" "$auth_header" || true)"
  if [ -z "$body" ]; then
    echo "fail: $label"
    failures=$((failures + 1))
    return 0
  fi

  if printf '%s' "$body" | json_field "$key_path" >/dev/null 2>&1; then
    echo "ok: $label"
    return 0
  fi

  echo "fail: $label"
  failures=$((failures + 1))
}

check_compose_service_running cart-titan-api
check_compose_service_running cart-titan-notification-handoff
# The handoff process must be healthy and run the exact API release image.
handoff_healthy=false
for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
  if [ "$(docker inspect --format '{{.State.Health.Status}}' cart-titan-notification-handoff 2>/dev/null || true)" = healthy ]; then
    handoff_healthy=true
    break
  fi
  sleep "$RETRY_DELAY_SECONDS"
done
if [ "$handoff_healthy" = true ] && [ "$(docker inspect --format '{{.Image}}' cart-titan-notification-handoff)" = "$(docker inspect --format '{{.Image}}' cart-titan-api)" ]; then
  echo "ok: notification handoff heartbeat and release image"
else
  echo "fail: notification handoff heartbeat or release image"
  failures=$((failures + 1))
fi
check_compose_service_running cart-titan-fez-booking
fez_healthy=false
for _ in $(seq 1 "$RETRY_ATTEMPTS"); do
  if [ "$(docker inspect --format '{{.State.Health.Status}}' cart-titan-fez-booking 2>/dev/null || true)" = healthy ]; then
    fez_healthy=true
    break
  fi
  sleep "$RETRY_DELAY_SECONDS"
done
if [ "$fez_healthy" = true ] && [ "$(docker inspect --format '{{.Image}}' cart-titan-fez-booking)" = "$(docker inspect --format '{{.Image}}' cart-titan-api)" ] && [ "$(docker inspect --format '{{.State.OOMKilled}}' cart-titan-fez-booking)" = false ]; then
  echo "ok: FEZ booking heartbeat, release image and memory state"
else
  echo "fail: FEZ booking heartbeat, release image or memory state"
  failures=$((failures + 1))
fi
check_compose_service_running cart-titan-web
check_compose_service_running cart-titan-postgres
check_compose_service_running cart-titan-redis
check_http_contains "http://127.0.0.1:${CART_TITAN_API_PORT}/health" "cart titan local api health" '"status"'
check_http_head "http://127.0.0.1:${CART_TITAN_WEB_PORT}/" "cart titan local web"
check_json_field_equals "${PUBLIC_API_BASE_URL}/build-info" "cart titan public build-info service" "service" "cart-titan-api"

if [ -n "$EXPECTED_GIT_SHA" ]; then
  check_json_field_equals "${PUBLIC_API_BASE_URL}/build-info" "cart titan public build-info git sha" "git_sha" "$EXPECTED_GIT_SHA"
fi

if [ -n "$EXPECTED_API_CONTRACT_VERSION" ]; then
  check_json_field_equals "${PUBLIC_API_BASE_URL}/build-info" "cart titan public contract version" "api_contract_version" "$EXPECTED_API_CONTRACT_VERSION"
fi

# Always revoke the root-minted probe, including after a failed deployment guard.
cleanup_probe_session() {
  if [ -n "${ADMIN_TOKEN:-}" ]; then
    printf '%s' "$ADMIN_TOKEN" | docker exec -i -w /app cart-titan-api python -c '
import sys
from app.db.session import SessionLocal
from app.services.auth_sessions import revoke_session
with SessionLocal() as db:
    revoke_session(db, sys.stdin.read())
' || echo "warning: probe revocation failed; credential expires within 15 minutes" >&2
  fi
}
trap cleanup_probe_session EXIT

ADMIN_TOKEN="$(mint_admin_token "$SMOKE_ADMIN_EMAIL" 2>/dev/null || true)"
if [ -z "$ADMIN_TOKEN" ]; then
  echo "fail: mint admin token for settings smoke"
  failures=$((failures + 1))
else
  AUTH_HEADER="Authorization: Bearer ${ADMIN_TOKEN}"
  check_json_has_key "${PUBLIC_API_BASE_URL}/settings/users/meta" "settings users meta" "role_options" "$AUTH_HEADER"
  check_json_has_key "${PUBLIC_API_BASE_URL}/settings/users" "settings users directory" "items" "$AUTH_HEADER"
  check_json_has_key "${PUBLIC_API_BASE_URL}/settings/coverage/meta" "settings coverage meta" "store_options" "$AUTH_HEADER"
  check_json_has_key "${PUBLIC_API_BASE_URL}/settings/coverage" "settings coverage directory" "items" "$AUTH_HEADER"
fi

if [ "$failures" -gt 0 ]; then
  echo "healthcheck failed with $failures issue(s)"
  exit 1
fi

echo "==> checking deployed pricing and checkout behavior"
export PUBLIC_API_BASE_URL ADMIN_TOKEN
export BACKEND_ENV="${DEPLOY_ROOT}/backend.env"
python3 "${DEPLOY_ROOT}/scripts/post_deploy_regression.py"

docker exec -i cart-titan-api python - < "${DEPLOY_ROOT}/scripts/verify_fez_runtime.py"
docker exec -i cart-titan-api python - < "${DEPLOY_ROOT}/scripts/verify_free_goods_runtime.py"
docker exec -i cart-titan-api python - < "${DEPLOY_ROOT}/scripts/verify_fulfillment_runtime.py"
docker exec -i cart-titan-api python - < "${DEPLOY_ROOT}/scripts/verify_thermal_slip_runtime.py"
echo "healthcheck passed"
