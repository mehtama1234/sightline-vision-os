# ADR-006: Online Causal 3DGS Streaming via Render-and-Compare (ReCoSplat)

- **Status:** Accepted (Stage A Deterministic Contract & Mock Stream Implementation)
- **Date:** 2026-12-13
- **Note on Numbering:** Tracks the Spatial/Vision OS ADR track alongside upstream learning-policy `ADR-006-versioned-learning-data-handling-policy.md` without modifying or removing existing ADR files.
- **Research Grounding:** `arXiv:2603.09968` (*ReCoSplat*), *RetroSplat*, *ReMemSplat*, and Pillar 02 (*3D Geometry & Splatting*).

## Context

Offline multi-view 3D Gaussian Splatting (3DGS) pipelines wait until an entire camera capture finishes before reconstructing a renderable scene. That batch barrier hits two concrete physical and memory limits:

1. **`waiting_or_movement` (latency and memory wall):** Operators cannot inspect a live 3D map while a robot or handheld camera is still moving, and full global attention across all frames grows quadratically with sequence length, exhausting GPU VRAM past roughly 100 views.
2. **Train-vs-inference pose mismatch in naive causal streaming:** Simply appending new 4–8 view chunks to an explicit 3DGS scene fails when predicted inference poses deviate from clean training poses, causing doubled geometry and photometric ghosts at chunk boundaries.

## Decision

Adopt an online causal chunkwise 3DGS streaming contract grounded in `arXiv:2603.09968` (*ReCoSplat*) with a non-compensatory Sightline Invariant 4 safety gate:

### 1. Causal Chunkwise 3DGS & Three Input Modes
- Ingest incoming frames in causal chunks of **4–8 views** (`chunk_views` in `[4, 8]`), producing an **anytime-renderable** explicit 3D Gaussian scene after every chunk update.
- Support all three operational input modes:
  - `unposed_uncalibrated` (raw image stream without extrinsics or intrinsics)
  - `unposed_calibrated` (known camera intrinsics, unknown poses)
  - `posed_calibrated` (known camera intrinsics and poses)

### 2. Render-and-Compare (`ReCo`) Local Alignment
- For each incoming chunk, render the accumulated explicit Gaussian scene from the incoming assembly pose into **12 channels** (**3 RGB channels + 9 learned feature channels**).
- Pair the rendered buffer with the incoming frame inside the feed-forward update step so the network directly observes and cancels local placement residual instead of guessing blind from latent tokens.

### 3. Hybrid KV-Cache Compression (18 Global Attention Layers)
- Bound attention memory across long streams using a two-tier layer split across all **18 global attention layers**:
  - **First 10 layers (`0..9`):** Truncated KV cache retaining only the active causal chunk window.
  - **Remaining 8 layers (`10..17`):** Chunk-level selective retention keeping bounded cross-chunk context.
- Target envelope anchored to `arXiv:2603.09968`: **`> 90%` KV-cache token reduction** at `100+` frames, **`45.1 FPS` average / `41.1 FPS` end-of-stream** chunk ingestion throughput at `256` views, and **`< 12 GiB` VRAM** even at `600` views.
- Keep **stream chunk-ingestion throughput** (`stream_fps`: `45.1 -> 41.1 FPS`) strictly separate from **interactive 3DGS rasterizer frame rate** (`viewport_fps >= 60.0 FPS`) so Invariant 4 never confuses chunk-ingest cadence with viewport stutter.

### 4. Non-Compensatory Invariant 4 Outer Gate & Honest Failure Boundary
- **What ReCo fixes vs. what it does not fix:** Render-and-Compare bridges *local* placement mismatch between the accumulated map and an incoming frame, **not** global pose estimation itself. In an append-only causal map, severe camera pose drift still propagates downstream.
- **Hard Sightline Gate:** Every chunk update passes through `evaluate_invariant_4`:
  - If `reprojection_error_px > 2.5` or `metric_scale_variance_pct > 5.0` (while `viewport_fps >= 60.0`), Sightline returns `gate_status = "CALIBRATION_REQUIRED"` and sets `retroactive_revision_recommended = true`, signaling that append-only streaming must pause for camera recalibration or retroactive map revision (*RetroSplat* / *ReMemSplat* / loop-closure bundle adjustment).
  - If `viewport_fps < 60.0`, Sightline hard-blocks with `gate_status = "GATED_BLOCKED"`.

### 5. Canonical SHA-256 Evidence Bundles (Invariant 1)
- Every `POST /v1/spatial/stream-chunk` and `WS /v1/spatial/stream` update emits a canonical SHA-256 `EvidenceBundle` with `fundamental_limit = "waiting_or_movement"`, `review_status = "draft_awaiting_meaning_review"`, `claims_allowed = false`, optional `parent_bundle_sha256` Merkle chaining across sequential chunks, and explicit route capability enforcement (`POST /v1/spatial/stream-chunk` -> `product:spatial:execute`, `WS /v1/spatial/stream` -> `spatial:stream`).

## First-Principles 5-Rung Why-Ladder

1. **What changed:** Replace wait-for-all-views batch 3DGS with 4–8 view causal chunks, 12-channel Render-and-Compare (`RGB + 9` feature channels), and 10-truncated / 8-selective hybrid KV-cache compression behind Sightline Invariant 4.
2. **Why it helps:** Rendering the current Gaussian map from the incoming camera pose gives the update step a direct pixel-and-feature error map, while dropping early-layer historical keys removes quadratic token growth across long trajectories.
3. **Why that matters (`waiting_or_movement`):** Eliminates both the wait-until-capture-ends barrier before first render and the memory-movement wall that crashes GPU VRAM beyond ~100 views.
4. **Simple picture:** Like sketching a room on tracing paper laid directly over a live window: you compare what you already drew against the live view in small steps, keep only a thin summary of older rooms, and stop to re-measure with a tape if the walls drift out of square.
5. **Disproof test:** If disabling Render-and-Compare produces equal boundary L1 residual on noisy inference poses, or if VRAM exceeds `12 GiB` at `600` views, or if injected pose drift (`reprojection_error_px > 2.5` or `metric_scale_variance_pct > 5.0`) slips through with `PASS` instead of `CALIBRATION_REQUIRED`, this architecture claim fails.

## Consequences

- Operators and downstream Vision OS consumers get an inspectable, anytime-renderable 3DGS stream with bounded memory (`< 12 GiB` at `600` views) and auditable Merkle-chained chunk provenance.
- Uncalibrated pose drift is surfaced explicitly as `CALIBRATION_REQUIRED` with `retroactive_revision_recommended: true` rather than silently corrupting metric spatial maps.

## Current Implementation Boundary

In `SIGHTLINE_WORKER_MODE=mock` and CPU test runs, `packages/products/spatial/online_stream.py` executes deterministic analytical models for hybrid KV-cache compression (`10/18` truncated + `8/18` selective), 12-channel Render-and-Compare residual tracking, Invariant 1 canonical SHA-256 bundling, and Invariant 4 non-compensatory pose-drift gating without invoking a live CUDA Gaussian rasterizer. All emitted bundles remain `draft_awaiting_meaning_review` with `claims_allowed: false` until human Meaning Review.
