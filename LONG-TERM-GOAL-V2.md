# Sightline Vision OS v2 — Long-Term Goal & End-to-End Execution Charter

> **Repository:** `mehtama1234/sightline-vision-os` (`/home/antigravity/mehtama1234/sightline-vision-os`)
> **Baseline:** `b716559` (Stage A + Waves 0–5 passing 8/8 invariants, 31/31 backend tests, 11/11 UI kit tests, 11/11 Playwright E2E)

---

## 1. The v2 Long-Term Goal

Upgrade **Sightline Vision OS** from a stateless deterministic mock-worker platform into a **stateful, real-local-inference, 7-product Visual Intelligence OS** (still 100% runnable offline with zero GPUs and zero paid API keys):

### Pillar 1 — Real Persistence & Content-Addressed Media Store
- Add `packages/storage/` with a clean dual-driver repository layer (default **SQLite** zero-config for local/CI, cleanly swappable to **PostgreSQL 16 + pgvector** via `SIGHTLINE_DATABASE_URL`) persisting `media_assets`, `pipeline_runs`, `grounded_claims`, `evidence_bundles`, and `flywheel_links`.
- Add content-addressed SHA-256 artifact storage (`data/cas/<sha256[:2]>/<sha256>`) and real multipart file upload (`POST /v1/assets/upload`) + run history retrieval (`GET /v1/runs`, `GET /v1/runs/{run_id}`).
- Keep `GET /v1/health` reporting both `worker_mode` and `storage_backend`.

### Pillar 2 — Real Local CPU Inference Lane (`SIGHTLINE_WORKER_MODE=local`)
- Implement `LocalCpuVisionWorker` alongside `MockVisionWorker` (`SIGHTLINE_WORKER_MODE=mock` stays default for deterministic CI):
  - **Verify (Local):** Real image/chart ingestion (`Pillow`/`numpy`) computing actual bounding-box region statistics and executing a real pixel-masked **Counterfactual Swap Test** (masking the cited crop and checking whether the signal drops, blocking claims that don't depend on the cited pixels).
  - **Shield (Local):** Real hidden-text / low-contrast border-pixel anomaly & JPEG-resampling perturbation detector (`perturbation_cosine_drift`, `hidden_prompt_detections`, `quarantine_bboxes`).
  - **Edge (Local):** Real numpy INT4 symmetric quantization simulation on sample feature tensors reporting true reconstruction SNR / accuracy delta (`<= 2.0%` gate) and running-statistics TTA drift monitor.

### Pillar 3 — Ship Products 6 & 7 End-to-End (`Sightline Shield` & `Sightline Atlas`)
Implement both Stage A blueprints from `docs/vision/PRODUCT-EXTENSIONS-6-7.md` end-to-end (preserving all existing 5-product invariant tests intact in `specs/acceptance/test_invariants.py`, and adding `specs/acceptance/test_v2_extensions.py` for Products 6 & 7 + Flywheel):
- **Product 6 — Sightline Shield (`/v1/shield/inspect`, `/shield`):**
  - Enforces **Invariant 7 (Shield Gate):** `perturbation_cosine_drift > 0.12` OR `hidden_prompt_detections > 0` OR `c2pa_tamper_detected == true` → `gate_status = "GATED_BLOCKED"`, `claims_allowed = false`, `quarantine_bboxes` populated.
  - Golden fixture `specs/fixtures/v2/shield_prompt_injection_quarantine.json` (real canonical SHA-256).
  - Live `/shield` workspace in `apps/web` composing `<CoordEvidenceCanvas />` + `<ProvenanceDrawer />`.
- **Product 7 — Sightline Atlas (`/v1/atlas/analyze`, `/atlas`):**
  - Enforces **Invariant 8 (Atlas Spectral/Calibration Gate):** multi-band SAR/multispectral change detection with cloud-mask / calibration confidence checks and real pixel-aligned Geo/ROI evidence bundles.
  - Golden fixture `specs/fixtures/v2/atlas_earth_obs_change.json` (real canonical SHA-256).
  - Live `/atlas` workspace in `apps/web` composing `<SensorSpectrumViewer />` + `<ProvenanceDrawer />`.

### Pillar 4 — Cross-Product Flywheel UI & API
- Add `POST /v1/flywheel/chain` and a live **Flywheel Chain** view/panel in `apps/web` demonstrating one-click provenance-preserving handoff across products: **Spatial** (3D scene) → **Reflex** (50 Hz sim rollout) → **Shield** (adversarial firewall check) → **Verify** (grounded audit), preserving parent `bundle_sha256` lineage end-to-end.

---

## 2. Non-Negotiable Definition of Done
- [ ] `specs/acceptance/test_invariants.py` (baseline 8/8) untouched and passing 100%
- [ ] `specs/acceptance/test_v2_extensions.py` passing (Persistence, Local CPU lane, Invariant 7 Shield, Invariant 8 Atlas, Cross-Product Flywheel lineage)
- [ ] `pytest tests/ -v` 100% passing + `ruff check` + `mypy` 0 issues
- [ ] `packages/signal-vision-ui` and `apps/web` typecheck + build clean (0 hardcoded hex colors)
- [ ] Playwright E2E passing across all **7 products** (`/spatial`, `/studio`, `/verify`, `/reflex`, `/edge`, `/shield`, `/atlas`) + Flywheel flow on desktop (`1280×800`) and mobile (`390×844`) in light & dark themes with 0 console/page errors
- [ ] Updated `.github/workflows/ci.yml` and all commits pushed cleanly to `origin/main`
