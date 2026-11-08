#!/usr/bin/env bash
# The acceptance path from a clean checkout: clone, copy .env.example, run the smoke test.
# Removes this project's containers and volumes first (project name "windmon").
# Usage: bash scripts/fresh_clone_test.sh [git-ref]   (default: the current commit)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REF="${1:-$(git -C "$ROOT" rev-parse HEAD)}"
CLONE="$(mktemp -d)/windmon"

(cd "$ROOT" && docker compose down -v)
git clone --quiet "$ROOT" "$CLONE"
git -C "$CLONE" checkout --quiet "$REF"
cd "$CLONE"
cp .env.example .env
echo "== fresh clone of $REF in $CLONE"
bash scripts/smoke_test.sh
echo "FRESH CLONE TEST PASSED"
