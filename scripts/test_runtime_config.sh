#!/usr/bin/env bash
# Proves that the dashboard reads its settings at runtime: the SAME image, without a
# rebuild, started with two different values serves two different refresh intervals.
set -euo pipefail

IMAGE="${1:-windmon-dashboard}"
ID=$(docker image inspect --format '{{.Id}}' "$IMAGE")
echo "image: $ID"

check() {
  local seconds=$1 expected=$(( $1 * 1000 )) name="windmon-config-test-$1"
  docker run --rm -d --name "$name" -e DASHBOARD_REFRESH_S="$seconds" "$IMAGE" >/dev/null
  trap 'docker rm -f "$name" >/dev/null 2>&1 || true' RETURN
  local html=""
  for _ in $(seq 1 60); do
    html=$(docker exec "$name" node -e \
      "fetch('http://127.0.0.1:3000/').then(r=>r.text()).then(console.log).catch(()=>process.exit(1))" \
      2>/dev/null) && break
    sleep 1
  done
  echo "$html" | grep -q "data-refresh-ms=\"$expected\"" \
    || { echo "FAILED: DASHBOARD_REFRESH_S=$seconds did not reach the page"; return 1; }
  echo "OK: DASHBOARD_REFRESH_S=$seconds -> data-refresh-ms=$expected"
}

check 7
check 42
