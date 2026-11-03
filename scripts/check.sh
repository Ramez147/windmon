#!/usr/bin/env bash
# Lint, type checks and tests for backend (unit + integration against Postgres and
# RabbitMQ) and simulator, inside Python 3.12 dev containers.
# Usage: bash scripts/check.sh [extra pytest args for the backend]
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env

# MSYS_NO_PATHCONV keeps Git Bash on Windows from rewriting container paths
export MSYS_NO_PATHCONV=1

echo "######## backend"
docker compose --profile dev run --rm --build tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term $*
"

echo "######## simulator"
docker compose --profile dev run --rm --build sim-tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term
"

echo "######## dashboard"
docker compose --profile dev run --rm --build dash-tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term
"
