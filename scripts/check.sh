#!/usr/bin/env bash
# Lint, type checks and tests for backend (unit + integration against Postgres and
# RabbitMQ), simulator and dashboard, inside containers. Needs only Docker and Python.
# Usage: bash scripts/check.sh [extra pytest args for the backend]
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env

# MSYS_NO_PATHCONV keeps Git Bash on Windows from rewriting container paths
export MSYS_NO_PATHCONV=1

echo "######## configuration"
python scripts/check_env.py

echo "######## backend"
docker compose --profile dev run --rm --build tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term $*
"

echo "######## api schema"
docker compose --profile dev run --rm -T -v ./scripts:/scripts:ro tests \
  python /scripts/export_openapi.py 2>/dev/null | tr -d '\r' \
  | diff - dashboard/openapi/openapi.json \
  || { echo "dashboard/openapi/openapi.json is out of date"; exit 1; }
echo "OpenAPI schema is up to date."

echo "######## simulator"
docker compose --profile dev run --rm --build sim-tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term
"

echo "######## dashboard"
docker compose --profile dev run --rm --build web-tests sh -c "
  set -e
  echo '== eslint'; npm run --silent lint
  echo '== tsc'; npm run --silent typecheck
  echo '== api types'; npm run --silent check:api
  echo '== vitest'; npm run --silent test
"
echo "All checks passed."
