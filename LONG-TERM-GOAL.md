# Sightline Vision OS — Long-Term Goal & End-to-End Execution Charter

> **Repository:** `mehtama1234/sightline-vision-os` (`/home/antigravity/mehtama1234/sightline-vision-os`)
> **Design System Upstream:** `mehtama1234/signal-desk-ui` (`@mehtama1234/signal-desk-ui` v0.3.0)
> **Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, 4,073 CVPR 2026 papers, 65 subthemes, 8 Zero-GPU labs)

---

## 1. The Long-Term Goal (North Star)

Build, verify, and ship **Sightline Vision OS** end-to-end as a production-grade, composable, multi-product Visual Intelligence Platform unifying **5 North-Star Products** (`Spatial`, `Studio`, `Verify`, `Reflex`, `Edge`) on one 4-Plane architecture—where:

1. **Every pixel, claim, trajectory, and model weight is governed by the 6 Non-Negotiable Visual OS Invariants** (`AGENTS.md`):
   - Invariant 1: Zero unpinned pixels (SHA-256 ingest + canonical Evidence Bundle + C2PA status)
   - Invariant 2: No coordinate, no claim (`[x1, y1, x2, y2]` + Counterfactual Image-Swap Gate)
   - Invariant 3: Non-compensatory 50 Hz (`<= 20.0 ms`) local reflex + `<= 200.0 ms` System-2 `SAFE_HOLD` interlock
   - Invariant 4: Spatial metric scale (`<= 5.0%` variance) & reprojection (`<= 2.5 px`) gate
   - Invariant 5: Edge bounded online TTA drift guard & INT4/FP4 quantization (`<= 2.0%` delta) gate
   - Invariant 6: 100% deterministic offline Zero-GPU execution + strict `@mehtama1234/signal-desk-ui` cascade-layer isolation (`@layer sd.tokens, sd.components, sd.boards`)
2. **All 6 `@mehtama1234/signal-desk-ui/vision` extension primitives** (`<SplatViewport />`, `<CoordEvidenceCanvas />`, `<ControlGraphStage />`, `<ReflexTelemetryHUD />`, `<SensorSpectrumViewer />`, `<ProvenanceDrawer />`) are implemented cleanly in `packages/signal-vision-ui` and ready to upstream into `mehtama1234/signal-desk-ui`.
3. **The entire platform runs end-to-end offline with zero GPUs and zero paid API keys** (via `MockVisionWorker`), with clean environment-variable seams (`SIGHTLINE_WORKER_MODE=gpu`) for real `VGGT`/`gsplat`/`FLUX`/`Qwen2.5-VL`/`Cosmos`/`ONNX` workers.

---

## 2. End-to-End Execution Plan (Stage A + Waves 0 → 5)

### Stage A — Deepen Vision & Architecture
- Deepen `docs/vision/` with:
  - Cross-product **Visual Data & Calibration Flywheel** (Spatial → Reflex sim, Verify swap-test hard negatives → Edge drift detectors)
  - **Multi-Tenant Media Security & Failure Recovery** (content-addressed SHA-256 storage, visual prompt-injection sanitizer, idempotent DAG retries)
  - **Unit Economics & GPU-Second Cost Governor** (4-step vs 50-step flow, Attention Surgery 6×–15× video FLOP cut, INT4/FP4 memory savings)
  - **2 Product 6 / 7 Extensions** following `specs/EXTENSION-GUIDE.md` + new `specs/ADRs/ADR-004-*.md`

### Wave 0 — Core Contracts, Evidence Bundles & 6 Invariant Gates (`packages/core/`)
- Pydantic v2 models matching `specs/contracts/openapi.yaml`, `ws-telemetry.schema.json`, and `evidence-bundle.schema.json`
- Canonical SHA-256 Evidence Bundle builder & tamper verifier
- Deterministic C2PA mock signer/verifier
- All 6 non-compensatory Invariant Gate evaluators

### Wave 1 — Cached DAG Orchestrator & Zero-GPU Workers (`packages/orchestrator/`, `packages/workers/`, `packages/products/`)
- Deterministic DAG runner cached by `(input_sha256, model_version, params_hash)`
- `MockVisionWorker` adapters for `perception`, `geometry`, `generation`, `vlm`, `world_sim`, `edge_tta`
- Vertical product pipelines for `spatial`, `studio`, `verify`, `reflex`, `edge` wired to `specs/fixtures/*.json`
- Live research trace loader reading pinned CVPR 2026 subthemes & Why-Ladder briefs

### Wave 2 — FastAPI Gateway, SSE & 50 Hz WebSocket Realtime (`apps/api/`)
- Complete FastAPI implementation of every endpoint in `specs/contracts/openapi.yaml`:
  - `GET /v1/health`
  - `POST /v1/assets`
  - `POST /v1/spatial/reconstruct`
  - `POST /v1/studio/generate`
  - `POST /v1/verify/query` (SSE coordinate-grounded stream + swap-test gate)
  - `WS /v1/reflex/stream` (50 Hz dual-speed telemetry + live `SAFE_HOLD` interlock trigger)
  - `POST /v1/edge/tta-heartbeat`
  - `GET /v1/research/trace/{product}`
- Full `pytest` unit + FastAPI `TestClient` integration tests (including SSE & WebSocket tests)

### Wave 3 — Signal Vision UI Extension Package (`packages/signal-vision-ui/`)
- TypeScript + React 18/19 component library implementing all 6 `./vision` primitives from `docs/vision/SIGNAL-UI-KIT-EXTENSIONS.md`
- Strict `@layer sd.components` CSS using `--sd-*` tokens (with bundled fallback token CSS matching `@mehtama1234/signal-desk-ui/tokens.css` so it builds cleanly standalone or alongside the private npm package)
- Optional `three` peer dependency with deterministic Canvas/SVG fallback in headless CI
- `vitest` + Testing Library component tests + `tsc --noEmit` + Vite library build

### Wave 4 — Sightline Studio Web App (`apps/web/`)
- React + TypeScript + Vite (or Next.js 15) 3-pane Sightline Studio Shell with light/dark theme toggle
- All 5 interactive product workspaces (`/spatial`, `/studio`, `/verify`, `/reflex`, `/edge`) connected to `apps/api` REST, SSE, and WebSocket endpoints
- Shared `<ProvenanceDrawer />` right inspector with live Gate Scorecard, SHA-256 Evidence Bundle JSON viewer, C2PA badge, and CVPR 2026 5-Rung Why-Ladder tab

### Wave 5 — Full-Stack Verification, Playwright E2E, CI & GitHub Push
- Update `.github/workflows/ci.yml` to run Python unit/integration/invariant tests, frontend typecheck/build/unit tests, and Playwright E2E
- Run Playwright E2E across all 5 product views on desktop (`1280×800`) and mobile (`390×844`) in light and dark themes with **0 console errors**
- Verify `pytest specs/acceptance/test_invariants.py -v` and `pytest tests/ -v` both exit 0
- Commit cleanly and push all completed work to `origin/main`

---

## 3. Non-Negotiable Definition of Done
- [ ] Stage A architecture deepenings + `ADR-004` committed
- [ ] `packages/core`, `packages/orchestrator`, `packages/workers`, `packages/products/*`, `apps/api` implemented and tested (`pytest` 100% passing)
- [ ] `packages/signal-vision-ui` implemented with all 6 `./vision` primitives, typechecked, built, and unit-tested
- [ ] `apps/web` built and verified via Playwright E2E across all 5 products (desktop + mobile, light + dark, 0 console errors)
- [ ] `pytest specs/acceptance/test_invariants.py -v` exits 0
- [ ] All commits pushed cleanly to `https://github.com/mehtama1234/sightline-vision-os` (`main`)
