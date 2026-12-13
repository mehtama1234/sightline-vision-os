# AGENTS.md — Sightline Vision OS Governance & Architectural Invariants

Every specification, contract, worker, UI component, and research trace in **`mehtama1234/sightline-vision-os`** must obey both the **6 Non-Negotiable Visual OS Invariants** and the **First-Principles Research + Mental-Model-Lab (MML)** standard.

---

## 1. The 6 Non-Negotiable Visual OS Invariants

The code also enforces Invariant 7 (Shield) and Invariant 8 (Atlas) in `packages/core/invariants.py`.

Any PR, Codex wave, or worker implementation that violates any of these 6 invariants MUST fail `pytest specs/acceptance/test_invariants.py`:

1. **Invariant 1 — Zero Unpinned Pixels (SHA-256 Ingest & Provenance Lock)**
   Every visual input (image, video, multi-view set, event stream, SAR/WSI tile) MUST be SHA-256 hashed on ingest before any model touches it. Every generated or modified output MUST emit a deterministic Evidence Bundle (`specs/contracts/evidence-bundle.schema.json`) containing input hashes, model ID, parameter hash, and C2PA signature status.
2. **Invariant 2 — No Coordinate, No Claim (Grounded Reasoning Gate)**
   In **Sightline Verify**, no numeric, entity, chart, or GUI-action claim may be emitted as `claims_allowed: true` unless it carries a valid normalized bounding box `[x1, y1, x2, y2]` (`0 <= x1 < x2 <= 1`, `0 <= y1 < y2 <= 1`) AND passes the Counterfactual Image-Swap Gate (`swap_test_pass: true`).
3. **Invariant 3 — Non-Compensatory Physical Latency & `SAFE_HOLD` Interlock**
   In **Sightline Reflex**, System-1 local reflex cycles MUST stay within `<= 20.0 ms` (`50 Hz`). If System-2 planning latency exceeds `200.0 ms` or kinematic/collision envelopes are breached, the controller MUST transition to `SAFE_HOLD` immediately—high average reward or semantic confidence can NEVER compensate for a safety/latency violation.
4. **Invariant 4 — Metric Scale & Geometry Sanity Gate**
   In **Sightline Spatial**, every 3D Gaussian Splat reconstruction MUST report multi-view reprojection error (px) and metric scale variance (%). Scenes exceeding `reprojection_error_px > 2.5` or `metric_scale_variance_pct > 5.0`, or with `viewport_fps < 60.0`, MUST be flagged `gated_blocked` or `calibration_required`, never silently served as metric-accurate.
5. **Invariant 5 — Bounded Online TTA & Quantization Drift Guard**
   In **Sightline Edge**, on-device Test-Time Adaptation (TTA) MUST enforce bounded feature-shift limits and automatic rollback on entropy collapse. INT4/FP4 quantized models MUST record accuracy delta vs. FP32 baseline (`<= 2.0%` drop for deployment approval) and verify C2PA capture integrity.
6. **Invariant 6 — Deterministic Zero-GPU Offline Contract & Signal Desk UI Cascade Isolation**
   100% of API endpoints, DAG orchestrations, acceptance tests, and UI flows MUST run deterministically offline via `MockVisionWorker` with zero paid API keys and zero GPUs. All frontend components MUST consume `@mehtama1234/signal-desk-ui` tokens and respect its CSS cascade layers (`@layer sd.tokens, sd.components, sd.boards`) without duplicating base kit primitives.

---

## 2. First-Principles Research + MML Standard

- **Evidence Pinning:** Every research claim traces back to pinned artifacts in `mehtama1234/cv-conference-analysis` (commit `8e5fe24` or newer) with SHA-256 hashes and truthful `inspection_scope`. Never invent paper counts, lab shares, or benchmark numbers.
- **Human-Review Lock:** Every auto-generated MML packet or unverified VLM claim stays `review_status: "draft_awaiting_meaning_review"` and `claims_allowed: false` until verified by deterministic gates or human review.
- **5-Rung Why-Ladder:** Every mechanism explanation climbs all 5 rungs (`what_changed` → `why_it_helps` with zero circular result-words → `why_that_matters` + one of the 6 `fundamental_limit`s → `simple_picture` → `disproof_test`).
- **6 Fundamental Limits:** `information`, `waiting_or_movement`, `feedback_or_delay`, `sample_support`, `boundary_constraint`, `incentive_or_proxy_gap`.
