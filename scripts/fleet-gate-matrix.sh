#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose -f "$repo_root/docker-compose.yml")
if [[ -n "${FLEET_COMPOSE_PROJECT:-}" ]]; then
  compose+=(--project-name "$FLEET_COMPOSE_PROJECT")
fi

project="${FLEET_COMPOSE_PROJECT:-visual-graphics-fleet}"
port="${FLEET_STUDIO_PORT:-3000}"
gateway="${FLEET_COMPOSE_BASE_URL:-http://127.0.0.1:${port}}"
run_id="$(date +%s)-$$"
gates=(surface contact shader motion twin)

restore_nominal_lumen() {
  env -u LUMEN_TEST_GATE_FAULT "${compose[@]}" up \
    --detach --force-recreate --no-deps --wait lumen-api >/dev/null
}
trap restore_nominal_lumen EXIT

cd "$repo_root"
for gate in "${gates[@]}"; do
  printf 'Checking Lumen %s gate through the graphics chain...\n' "$gate"
  LUMEN_TEST_GATE_FAULT="$gate" "${compose[@]}" up \
    --detach --force-recreate --no-deps --wait lumen-api
  FLEET_COMPOSE_PROJECT="$project" \
    FLEET_STUDIO_PORT="$port" \
    FLEET_COMPOSE_BASE_URL="$gateway" \
    FLEET_EXPECT_GATE_FAULT="$gate" \
    FLEET_GATE_RUN_ID="$run_id" \
    pnpm exec playwright test --config playwright.compose.config.ts
done

printf 'All independent Lumen gate failures propagated through Reflex SAFE_HOLD.\n'
