#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
docker run --rm --network none \
  -v "${repo_root}/cart-titan-woo-plugin:/plugin:ro" -w /plugin \
  php:8.3-cli sh -ec 'for test in tests/*-test.php; do php "$test"; done'
