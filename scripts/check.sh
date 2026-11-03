#!/usr/bin/env bash
# Run lint, type checks and all backend tests (unit + integration against Postgres)
# inside the Python 3.12 dev container. Postgres is started automatically.
# Usage: bash scripts/check.sh [extra pytest args]
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env

# MSYS_NO_PATHCONV keeps Git Bash on Windows from rewriting container paths
MSYS_NO_PATHCONV=1 docker compose --profile dev run --rm --build tests sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term $*
"
