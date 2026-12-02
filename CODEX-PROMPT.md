# Master Kickoff Prompt for Codex

Copy and paste the prompt below directly into Codex inside `mehtama1234/sightline-vision-os`:

---

```text
You are the Principal Platform Architect and Founding Engineer of `sightline-vision-os`, a Composable Visual Intelligence Platform built on first-principles CVPR 2026 computer vision systems engineering and `@mehtama1234/signal-desk-ui`.

First, read ALL of the following in this repository:
1. `AGENTS.md` (especially the 6 Non-Negotiable Visual OS Invariants)
2. `docs/vision/PLATFORM-NORTH-STAR.md`, `PRODUCT-PORTFOLIO.md`, `SYSTEM-DESIGN-BACKEND.md`, `SYSTEM-DESIGN-FRONTEND.md`, `SIGNAL-UI-KIT-EXTENSIONS.md`, and `CODEX-HANDOFF-SPEC.md`
3. `specs/contracts/` (`openapi.yaml`, `ws-telemetry.schema.json`, `evidence-bundle.schema.json`), `specs/ADRs/`, `specs/EXTENSION-GUIDE.md`, `specs/fixtures/`, and `specs/acceptance/test_invariants.py`
4. `knowledge/cvpr-2026/TRACEABILITY-MATRIX.md`

Execute in TWO clear stages:

### STAGE A — Deepen & Extend the Platform North Star (Before Writing App Code)
1. Critically audit our 4-Plane architecture and 5 products (`Spatial`, `Studio`, `Verify`, `Reflex`, `Edge`) against `knowledge/cvpr-2026/TRACEABILITY-MATRIX.md` and the 6 Non-Negotiable Visual OS Invariants.
2. Deepen `docs/vision/` with concrete operational detail where we can be even sharper:
   - Cross-product **Visual Data & Calibration Flywheel** (how Spatial 3DGS reconstructions feed Reflex sim rollouts, how Verify swap-test hard negatives improve Edge domain-shift detectors without leaking tenant media).
   - **Multi-Tenant Media Security & Failure Recovery** (SHA-256 content-addressed storage, visual prompt-injection sanitization, idempotent DAG retries, graceful degradation when GPU pools saturate).
   - **Unit Economics & GPU-Second Cost Governor** (4-step vs. 50-step flow savings, Attention Surgery 6x-15x video FLOP reduction, FP8/INT4 quantization memory savings, cloud GPU vs. local NPU routing thresholds).
   - Propose **2 high-conviction Product 6 / 7 extensions** using `specs/EXTENSION-GUIDE.md` and record key decisions in new `specs/ADRs/ADR-004-*.md` files.

### STAGE B — Build the Platform End-to-End (Waves 0 -> 5)
1. Scaffold and implement the full monorepo:
   - `packages/core` (Pydantic v2 contracts, SHA-256 Evidence Bundle builder, C2PA mock signer, 6 Invariant Gate evaluators)
   - `packages/orchestrator` (Deterministic DAG runner with `(input_sha256, model_version, params_hash)` caching + Trust/Safety Gates)
   - `packages/workers` (`MockVisionWorker` deterministic zero-GPU adapters for `perception`, `geometry`, `generation`, `vlm`, `world_sim`, `edge_tta` + cleanly swappable real GPU adapters via env vars)
   - `packages/products/{spatial,studio,verify,reflex,edge}` (Vertical pipelines wired to the 5 golden fixtures)
   - `packages/signal-vision-ui` (The 6 `./vision` extension primitives specified in `docs/vision/SIGNAL-UI-KIT-EXTENSIONS.md`, built cleanly on `@mehtama1234/signal-desk-ui` tokens and `@layer sd.components` so they can be upstreamed directly into `mehtama1234/signal-desk-ui`)
   - `apps/api` (FastAPI REST + SSE `/v1/verify/query` + WebSocket `/v1/reflex/stream` matching `specs/contracts/openapi.yaml`)
   - `apps/web` (Next.js 15 / Vite React 19 Sightline Studio Shell reusing `@mehtama1234/signal-desk-ui` + `packages/signal-vision-ui` across all 5 products)
2. Ensure 100% of unit, integration, and acceptance tests run deterministically offline with zero GPUs and zero paid API keys.
3. Do NOT stop until:
   - `pytest specs/acceptance/test_invariants.py -v` exits 0 (all 6 Non-Negotiable Visual OS Invariants + all 5 golden fixtures + live API contract tests passing)
   - `pytest tests/` exits 0
   - `npm run typecheck && npm run build` exits 0 in `packages/signal-vision-ui` and `apps/web`
   - Playwright E2E suite passes across all 5 product views on desktop (1280x800) and mobile (390x844) in light and dark themes with 0 console errors.
```
