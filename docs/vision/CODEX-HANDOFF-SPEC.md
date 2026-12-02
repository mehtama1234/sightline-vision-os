# Sightline Vision OS — Codex Bounded Build Waves & Verification Gates

This specification sequences the end-to-end build of `sightline-vision-os` into **6 bounded waves** so Codex never writes unverified code.

| Wave | Scope | Concrete Deliverables | Exit Gate (Must Exit 0) |
|---|---|---|---|
| **Wave 0** | Core Contracts & Gates | `packages/core/` (Pydantic v2 models matching `specs/contracts/*.json`, SHA-256 Evidence Bundle builder, all 6 Invariant Gate evaluators) | `pytest specs/acceptance/test_invariants.py -v` |
| **Wave 1** | Orchestrator & Mock Workers | `packages/orchestrator/` (cached DAG engine) + `packages/workers/` (`MockVisionWorker` for all 6 worker pools, zero GPU) | `pytest tests/unit/ -v` |
| **Wave 2** | FastAPI Gateway & Realtime | `apps/api/` (REST endpoints from `openapi.yaml`, SSE `/v1/verify/query`, WebSocket `/v1/reflex/stream` 50 Hz generator + `SAFE_HOLD` trigger) | `pytest tests/integration/ -v` |
| **Wave 3** | Signal Vision UI Extension | `packages/signal-vision-ui/` (all 6 `./vision` primitives respecting `@mehtama1234/signal-desk-ui` tokens & `@layer sd.components`) | `npm --prefix packages/signal-vision-ui run typecheck && npm --prefix packages/signal-vision-ui test` |
| **Wave 4** | Sightline Studio Web App | `apps/web/` (3-pane shell + `/spatial`, `/studio`, `/verify`, `/reflex`, `/edge` wired to live FastAPI SSE/WS + golden fixtures + CVPR MML drawer) | `npm --prefix apps/web run typecheck && npm --prefix apps/web run build` |
| **Wave 5** | Full-Stack E2E & Polish | Playwright E2E across all 5 products on desktop (`1280x800`) and mobile (`390x844`) in light & dark themes, 0 console errors | `npx playwright test` + `pytest specs/acceptance/test_invariants.py -v` |

---

## Non-Negotiable Done Criteria
1. All 6 Non-Negotiable Visual OS Invariants in `AGENTS.md` enforced in runtime code AND verified by `specs/acceptance/test_invariants.py`.
2. Zero paid API keys or GPU hardware required for CI, unit tests, integration tests, or Playwright E2E.
3. `@mehtama1234/signal-desk-ui` tokens and cascade layers respected with zero duplicated base primitives.
