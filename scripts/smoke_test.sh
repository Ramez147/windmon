#!/usr/bin/env bash
# Starts the stack, waits for the healthchecks and checks the whole chain through the
# gateway: pages, API, and (Playwright) telemetry, DLQ, T2 yaw event with diagnosis, no
# storm event, four turbines, diagnosis text. Needs only Docker and curl.
# Usage: bash scripts/smoke_test.sh [--fresh]   (--fresh: docker compose down -v first)
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
export MSYS_NO_PATHCONV=1
BASE=http://localhost:8080

if [ "${1:-}" = "--fresh" ]; then
  docker compose down -v
fi
docker compose up -d --build --wait
echo "== all services healthy"

check() {
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE$1")
  [ "$code" = "$2" ] || { echo "FAILED: $1 returned $code, expected $2"; exit 1; }
  echo "OK: $1 -> $code"
}

check / 200
check /power-curve 200
check /events 200
check /pipeline 200
check /api/v1/health 200
check /api/docs 200
check /healthz 200

echo "== Cache-Control"
curl -sI "$BASE/" | grep -qi '^cache-control: no-store' || { echo "FAILED: HTML must not be cached"; exit 1; }
curl -sI "$BASE/api/v1/health" | grep -qi '^cache-control: no-store' || { echo "FAILED: API must not be cached"; exit 1; }
echo "OK"

echo "== runtime configuration"
bash scripts/test_runtime_config.sh windmon-dashboard

echo "== browser and data checks (waits for the backfill)"
docker compose --profile dev run --rm --build -e E2E_BASE_URL=http://gateway web-e2e \
  npx playwright test --project=stack

echo "SMOKE TEST PASSED"
