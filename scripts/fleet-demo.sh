#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$repo_root/docker-compose.yml")
if [[ -n "${FLEET_COMPOSE_PROJECT:-}" ]]; then
  compose+=(--project-name "$FLEET_COMPOSE_PROJECT")
fi
gateway="${FLEET_COMPOSE_BASE_URL:-http://127.0.0.1:${FLEET_STUDIO_PORT:-3000}}"
capture="$repo_root/specs/fixtures/local-demo-capture.svg"

usage() {
  cat <<'EOF'
Usage: scripts/fleet-demo.sh <up|down|seed|smoke|e2e|reset --yes>

  up        Build and start the offline mock fleet; wait for all health checks.
  down      Stop services and preserve PostgreSQL/CAS named volumes.
  seed      Upload the pinned demo capture to Sightline CAS (safe to repeat).
  smoke     Check the gateway, both APIs, and both studio entry routes.
  e2e       Run the full gateway Playwright integration suite.
  reset     Delete Compose volumes, restart, and seed from clean state.
            Requires the literal --yes because it erases database and both CAS stores.
EOF
}

wait_for_http() {
  local url="$1"
  local attempts=0
  until curl --fail --silent --show-error "$url" >/dev/null; do
    attempts=$((attempts + 1))
    if (( attempts >= 30 )); then
      printf 'Timed out waiting for %s\n' "$url" >&2
      return 1
    fi
    sleep 2
  done
}

seed_demo_capture() {
  wait_for_http "$gateway/healthz"
  local expected response actual
  expected="$(sha256sum "$capture" | cut -d ' ' -f 1)"
  response="$(curl --fail --silent --show-error \
    -F "file=@$capture;type=image/svg+xml" \
    -F 'media_type=image' \
    -F 'c2pa_verified=true' \
    "$gateway/sightline-api/v1/assets/upload")"
  actual="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["payload_sha256"])' <<<"$response")"
  if [[ "$actual" != "$expected" ]]; then
    printf 'Seed digest mismatch: expected %s, received %s\n' "$expected" "$actual" >&2
    return 1
  fi
  printf 'Seeded Sightline capture: sha256:%s\n' "$actual"
}

build_images_in_series() {
  if [[ "${FLEET_SKIP_BUILD:-0}" == "1" ]]; then
    printf 'Using existing Compose images (FLEET_SKIP_BUILD=1).\n'
    return
  fi
  local service
  for service in sightline-api lumen-api sightline-web lumen-web studio; do
    "${compose[@]}" build "$service"
  done
}

start_fleet() {
  build_images_in_series
  "${compose[@]}" up --detach --wait
}

case "${1:-}" in
  up)
    start_fleet
    seed_demo_capture
    printf 'Fleet ready and seeded at %s\n' "$gateway"
    ;;
  down)
    "${compose[@]}" down --remove-orphans
    printf 'Fleet stopped; PostgreSQL and CAS volumes were preserved.\n'
    ;;
  seed)
    seed_demo_capture
    ;;
  smoke)
    wait_for_http "$gateway/healthz"
    wait_for_http "$gateway/sightline-api/v1/health"
    wait_for_http "$gateway/lumen-api/v1/health"
    wait_for_http "$gateway/vision/"
    wait_for_http "$gateway/graphics/"
    printf 'Gateway, Sightline, Lumen, and both studios are responding.\n'
    ;;
  e2e)
    cd "$repo_root"
    pnpm exec playwright test --config playwright.compose.config.ts
    ;;
  reset)
    if [[ "${2:-}" != "--yes" ]]; then
    printf 'Reset deletes the Postgres database and both CAS volumes. Rerun with --yes to confirm.\n' >&2
      exit 2
    fi
    "${compose[@]}" down --volumes --remove-orphans
    start_fleet
    seed_demo_capture
    printf 'Fleet reset, started, and seeded.\n'
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
