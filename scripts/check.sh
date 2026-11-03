#!/usr/bin/env bash
# Run lint, type checks and tests for the backend inside a Python 3.12 container.
# Usage: bash scripts/check.sh [extra pytest args]
set -euo pipefail

cd "$(dirname "$0")/.."
IMAGE=windmon-backend-dev

docker build --quiet --target dev -t "$IMAGE" -f backend/Dockerfile . >/dev/null

# MSYS_NO_PATHCONV keeps Git Bash on Windows from rewriting the container paths
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd)/backend:/app" -w /app "$IMAGE" sh -c "
  set -e
  echo '== ruff check'; ruff check .
  echo '== ruff format'; ruff format --check .
  echo '== mypy'; mypy
  echo '== pytest'; pytest --cov --cov-report=term $*
"
