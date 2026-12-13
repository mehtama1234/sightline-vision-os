# ADR-007: Sightline Adaptive Geometric Surgeon & Cross-Task Skill Bank

- **Status:** Accepted (Stage A Deterministic Contract & Zero-GPU Router Implementation)
- **Date:** 2026-12-13
- **Note on Numbering:** Tracks the Spatial/Vision OS ADR track alongside upstream learning-policy `ADR-007-attested-learning-evaluation-runners.md` without modifying or removing existing ADR files.
- **Research Grounding:** `arXiv:2612.06322` (*Agentic Geometric Perception*, `https://agentic-geometric-perception.github.io/`), `ADR-005` (*AST-Sandboxed Agentic Procedure Search*), `ADR-006` (*ReCoSplat Online Causal 3DGS*), and Pillar 09 (*Agentic Test-Time Procedure Search*).

## Context

Fixed feed-forward geometric pipelines such as `ReCoSplat` (`ADR-006`) and `VGGT-Omega` execute in roughly `22 ms` per update on routine scenes, yet fail sharply on in-the-wild edge cases where a single model lacks geometric cues (transparent glass reflections, non-overlapping building views, sparse-view synthesis, or heavy egocentric occlusion). Conversely, running an LLM coding agent over a 12-tool vision container on every incoming frame incurs high latency and can actively degrade calibrated single-tool baselines — as seen on HAMMER single-view metric depth (`0.96x`), where an uncalibrated agentic adjustment worsens scale error compared to the baseline predictor.

This creates two coupled limits:

1. **`information` (missing cross-task geometric cues):** A single fixed predictor cannot exploit complementary signals from orthogonal tools (e.g., calling `GeoCalib` for camera intrinsics/gravity during relative rotation, or `SAM 3` + `AllTracker` to separate glass reflection planes from background motion).
2. **`boundary_constraint` (unverified agentic overwrites):** Without a non-compensatory verifier and baseline comparison guard, an agentic procedure search can overwrite an accurate baseline estimate with a higher-error candidate or execute unsafe Python code.

## Decision

Adopt a 3-tier **Adaptive Geometric Surgeon & Cross-Task Skill Bank** architecture inside `packages/products/spatial/adaptive_surgeon.py`, exposed via `POST /v1/spatial/adaptive-route` and `GET /v1/spatial/skill-bank`:

### 1. Twelve-Tool Container & Empirical Cross-Task Composition Priors
Anchor tool composition to the 12-tool container and empirical cross-task invocation frequencies measured in `arXiv:2612.06322` (16 settings: Claude Opus 5.5 `16/16`, GPT-6 Astra `15/16`, Gemini 4 Argon `14/16`, Kimi K3.1 Pro `5/16`):

- **12-Tool Container:** `VGGT-Omega`, `MoGe-3`, `GeoCalib`, `DPV-SLAM`, `CoTracker3`, `AllTracker`, `FoundationStereo`, `SEA-RAFT`, `LightGlue`, `SAM 3`, `SAM 3D Body`, `MediaPipe`.
- **Verified Cross-Task Composition Priors:**
  - `GeoCalib`: invoked in **99%** of Relative Rotation (MegaUnScene, `1.5x`, `2.8 deg vs 65.7 deg` on non-overlapping buildings), **99%** of DIODE Metric Depth (`1.02x`), and **97%** of HAMMER Metric Depth.
  - `FoundationStereo`: invoked in **100%** of Static View Synthesis (Mip-NeRF 360 `+1.15 dB` at 12 views / `+0.97 dB` at 24 views).
  - `AllTracker`: invoked in **57%** of Optical Flow (LayeredFlow `5.8x`).
  - `MediaPipe`: invoked in **84%** of 2D EgoPoints Tracking.

### 2. 3-Tier Adaptive Compute Router
Route every spatial request to the lowest compute tier that satisfies Sightline Invariant 4:

- **Tier 1 (`FAST_RECOSPLAT`, ~`22 ms`):** Routine scenes (`cue_type` absent or `"routine"`, no custom candidate script, `force_tier3=false`) that pass Invariant 4 directly (`reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`, `viewport_fps >= 60.0`) bypass agentic search entirely at zero agent cost.
- **Tier 2 (`DISTILLED_SKILL_HIT`, ~`45 ms`):** Known hard failure cues match a SHA-256 verified skill in the Cross-Task Skill Bank, verify `script_sha256 == sha256_text(script_source)`, invoke the distilled cross-task tool chain, and evaluate Invariant 4:
  - `glass_reflection` -> `SAM 3 + AllTracker + PaneHomography` (`5.8x` LayeredFlow)
  - `non_overlapping_views` -> `GeoCalib + StructuralPrior + PnP` (`1.5x` MegaUnScene / `2.8 deg vs 65.7 deg`)
  - `sparse_view_synthesis` -> `FoundationStereo + gsplat` (`+1.15 dB` Mip-NeRF 360 12v)
  - `egocentric_2d_tracking` -> `MediaPipe + CoTracker3` (`84%` EgoPoints composition)
- **Tier 3 (`AGENTIC_SURGEON_SYNTHESIS`, ~`185-320 ms`):** Novel failure cues or explicit `force_tier3=true` runs AST-sandboxed procedure synthesis (`packages.core.agentic_search.validate_ast_safety`) guarded by the non-compensatory Anti-Degradation Guard.

### 3. Non-Compensatory Anti-Degradation Guard & Honest Failure Boundary
- **AST Sandbox Hard Block:** Any candidate script containing forbidden imports, calls (`eval`, `exec`, `compile`, `open`, `__import__`, `getattr`, `setattr`, `delattr`, `globals`, `locals`), or dunder attributes is rejected immediately with `gate_status = "GATED_BLOCKED"`, `baseline_preserved = true`, and `skill_promoted = false`.
- **Viewport Frame-Rate Block:** If `viewport_fps < 60.0`, Invariant 4 returns `gate_status = "GATED_BLOCKED"` with `baseline_preserved = true`.
- **Anti-Degradation Guard (`CALIBRATION_REQUIRED`):** If Invariant 4 fails (`reprojection_error_px > 2.5` or `metric_scale_variance_pct > 5.0`) **or** `candidate_error > baseline_error` (explicitly modeling the HAMMER `0.96x` single-view uncalibrated scale failure mode), the guard blocks overwrite (`gate_status = "CALIBRATION_REQUIRED"`, `baseline_preserved = true`, `anti_degradation_guard.triggered = true`, `skill_promoted = false`) so the agent never degrades a verified baseline prediction.
- **Skill Bank Promotion:** Only when AST safety passes, Invariant 4 passes, `candidate_error <= baseline_error`, and the canonical SHA-256 Evidence Bundle passes Invariant 1 does Tier 3 return `PASS` and promote the SHA-256 verified skill into the tenant-scoped Skill Bank for future Tier 2 hits.

### 4. Canonical SHA-256 Evidence Bundles & Route Security
- Every `POST /v1/spatial/adaptive-route` call emits a canonical SHA-256 `EvidenceBundle` via `packages.core.crypto.build_evidence_bundle`, verified by `evaluate_invariant_1`, with `fundamental_limit = "information"`, `review_status = "draft_awaiting_meaning_review"`, and `claims_allowed = false`.
- Route security (`packages/core/route_security.py`) maps `POST /v1/spatial/adaptive-route` and `GET /v1/spatial/skill-bank` to `product:spatial:execute` (failing closed as `api:unclassified` for all other HTTP methods), enforces `require_tenant_owned_asset`, persists runs via `_persist_pipeline_result`, and isolates promoted skills per `tenant_principal_id`.
- Request models enforce `ConfigDict(extra="forbid", allow_inf_nan=False)` so raw `NaN`, `Infinity`, `-Infinity`, or `1e309` values return HTTP `422`.

## First-Principles 5-Rung Why-Ladder

1. **What changed:** Place a 3-tier adaptive router (`FAST_RECOSPLAT` -> `DISTILLED_SKILL_HIT` -> `AGENTIC_SURGEON_SYNTHESIS`) and a SHA-256 Cross-Task Skill Bank in front of the 12-tool geometric container, wrapped in an AST sandbox and non-compensatory Anti-Degradation Guard.
2. **Why it helps:** Routine scenes avoid multi-step agent latency, recurring hard scenes replay verified cross-task tool chains at fixed ~`45 ms` cost, and comparing candidate error plus Invariant 4 against the baseline prevents uncalibrated edits from replacing accurate tool outputs.
3. **Why that matters (`information`):** Removes the single-model information blind spot on edge cases (reflections, non-overlapping facades, sparse views) while blocking hallucinated scale guesses when monocular cues lack metric information.
4. **Simple picture:** Like a workshop with three benches: everyday cuts go straight through the fast saw (`22 ms`), known tricky joints use a pinned shop jig (`45 ms`), and a custom master carpenter only steps in for a brand-new problem — and if the custom piece measures worse on the gauge than the standard cut, the inspector keeps the original piece and refuses to save the jig.
5. **Disproof test:** If an uncalibrated single-view candidate with `candidate_error > baseline_error` or `metric_scale_variance_pct > 5.0` overwrites the baseline with `PASS`, or if a malicious `import os` script executes instead of returning `GATED_BLOCKED`, or if a promoted Tier 3 skill fails to match Tier 2 (`DISTILLED_SKILL_HIT`) on the next identical cue, this architecture claim fails.

## Consequences

- Routine spatial traffic stays at `22 ms` zero-agent cost while recurring edge cases amortize agentic discoveries into `45 ms` SHA-256 verified skills.
- Calibration-limited failures such as single-view metric depth (`HAMMER 0.96x`) are caught explicitly as `CALIBRATION_REQUIRED` with `baseline_preserved: true` instead of silently regressing downstream 3D maps.
- Multi-tenant deployments isolate dynamically promoted skills per authenticated `tenant_principal_id` while sharing the 4 immutable builtin skills.

## Current Implementation Boundary

In `SIGHTLINE_WORKER_MODE=mock` and CPU test runs, `packages/products/spatial/adaptive_surgeon.py` executes deterministic zero-GPU routing, real Python AST sandbox validation (`validate_ast_safety`), real SHA-256 script pinning and verification, real Invariant 1 canonical Evidence Bundle hashing (`build_evidence_bundle`), and real non-compensatory Invariant 4 + Anti-Degradation Guard enforcement without launching live GPU tool containers. All emitted bundles remain `draft_awaiting_meaning_review` with `claims_allowed: false` until human Meaning Review.
