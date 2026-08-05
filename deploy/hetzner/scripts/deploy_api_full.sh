#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "usage: deploy_api_full.sh <ssh_target> <remote_repo_root> [public_api_base_url]" >&2
  exit 2
fi

SSH_TARGET="$1"
REMOTE_REPO_ROOT="$2"
PUBLIC_API_BASE_URL="${3:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${DEPLOY_ROOT}/../.." && pwd)"
REMOTE_DEPLOY_ROOT="${REMOTE_REPO_ROOT}/deploy/hetzner"

if [ "${ALLOW_PARTIAL_FILE_DEPLOY:-false}" = "true" ]; then
  echo "partial file deploys are intentionally disabled by this script" >&2
  exit 2
fi

if [ -n "$(git -C "$REPO_ROOT" status --porcelain --untracked-files=all -- cart-titan-api deploy/hetzner)" ]; then
  if [ "${ALLOW_DIRTY_WORKTREE:-false}" != "true" ]; then
    echo "refusing full API deploy from a dirty worktree; commit first or set ALLOW_DIRTY_WORKTREE=true" >&2
    exit 2
  fi
fi

GIT_SHA="$(git -C "$REPO_ROOT" rev-parse HEAD)"
BUILD_TIMESTAMP_UTC="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
API_CONTRACT_VERSION="$(
  REPO_ROOT="$REPO_ROOT" python3 - <<'PY'
import os
import runpy
from pathlib import Path

repo_root = Path(os.environ["REPO_ROOT"])
module = repo_root / "cart-titan-api" / "app" / "build_meta.py"
print(runpy.run_path(str(module))["DEFAULT_API_CONTRACT_VERSION"])
PY
)"

echo "==> syncing full cart-titan-api source snapshot to ${SSH_TARGET}:${REMOTE_REPO_ROOT}"
ssh "$SSH_TARGET" "mkdir -p '$REMOTE_REPO_ROOT/cart-titan-api' '$REMOTE_DEPLOY_ROOT/scripts'"
rsync -az --delete "$REPO_ROOT/cart-titan-api/" "$SSH_TARGET:$REMOTE_REPO_ROOT/cart-titan-api/"
rsync -az "$DEPLOY_ROOT/docker-compose.cart-titan.yml" "$DEPLOY_ROOT/docker-compose.cart-titan.runtime.yml" "$DEPLOY_ROOT/backend.env.example" "$DEPLOY_ROOT/README.md" "$SSH_TARGET:$REMOTE_DEPLOY_ROOT/"
rsync -az --delete "$DEPLOY_ROOT/scripts/" "$SSH_TARGET:$REMOTE_DEPLOY_ROOT/scripts/"

echo "==> rebuilding cart-titan-api on ${SSH_TARGET}"
ssh "$SSH_TARGET" "\
set -euo pipefail; \
cd '$REMOTE_DEPLOY_ROOT'; \
export CART_TITAN_BUILD_GIT_SHA='$GIT_SHA'; \
export CART_TITAN_BUILD_TIMESTAMP_UTC='$BUILD_TIMESTAMP_UTC'; \
export CART_TITAN_API_CONTRACT_VERSION='$API_CONTRACT_VERSION'; \
echo '==> ensuring cart-titan postgres/redis are up'; \
docker compose --env-file stack.env -f docker-compose.cart-titan.yml up -d cart-titan-postgres cart-titan-redis; \
echo '==> building cart-titan-api image'; \
docker compose --env-file stack.env -f docker-compose.cart-titan.yml build cart-titan-api; \
echo '==> running cart-titan migrations'; \
docker compose --env-file stack.env -f docker-compose.cart-titan.yml run --rm cart-titan-api sh -lc 'cd /app && cart-titan-migrate'; \
echo '==> syncing cart-titan RBAC'; \
docker compose --env-file stack.env -f docker-compose.cart-titan.yml run --rm cart-titan-api sh -lc 'cd /app && cart-titan-sync-rbac'; \
echo '==> starting refreshed cart-titan-api'; \
docker compose --env-file stack.env -f docker-compose.cart-titan.yml up -d cart-titan-api; \
EXPECTED_GIT_SHA='$GIT_SHA' \
EXPECTED_API_CONTRACT_VERSION='$API_CONTRACT_VERSION' \
SMOKE_ADMIN_EMAIL='${SMOKE_ADMIN_EMAIL:-admin@buybetter.ng}' \
PUBLIC_API_BASE_URL='${PUBLIC_API_BASE_URL}' \
./scripts/remote_healthcheck.sh '$REMOTE_DEPLOY_ROOT'\
"

echo "==> full API deploy succeeded"
echo "    git_sha=${GIT_SHA}"
echo "    api_contract_version=${API_CONTRACT_VERSION}"
echo "    build_timestamp_utc=${BUILD_TIMESTAMP_UTC}"
