# Sightline Vision OS — Unit Economics & GPU-Second Cost Governor

> **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, `inspection_scope: complete_source_read`)
> - `data/exports/lab-verification-results.json` (`source_sha256`: `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)
>   - `lab02_threed_geometry_splatting`: `splat_vs_raymarch_op_speedup_x = 49.15`
>   - `lab03_video_temporal_world_models`: `speedup_x = 14.18` (2.0 s) → `15.22` (5.0 s) → **`15.47`** (7.5 s, 30,000 tokens, 57.6 → 3.72 Gops) → `15.73` (15.0 s); attention matrix FP16 memory **`1.8 GB → 0.11 GB`** (`memory_reduction_x = 16.36`)
>   - `lab05_generation_controllable_pixels`: 4-step Rectified Flow vs 50-step curved denoising (**`12.5×`** fewer forward passes; `0.0` vs `0.4712` 4-step error)
>   - `lab07_learning_scarce_data_efficiency`: INT4 compression **`8.0×`** smaller weight memory (`int4_accuracy_drop = 0.01`, i.e., `1.0%` drop, keeping `97.7%` vs `98.7%` FP32 TTA)
> **Architecture Decision:** [`specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md)
> **Review Lock:** `review_status: "draft_awaiting_meaning_review"`, `claims_allowed: false`
> **Implementation status:** Research-backed proposal only. Sightline has no attached GPU backend, per-run `gpu_cost_usd` field, production GPU scheduler, quantized serving integration, tenant budget enforcement, or runtime cost governor. Lab measurements below are experiment results, not savings measured in this platform. This document describes a target policy and must not be read as an available routing or cost guarantee.

---

## 1. Plain-Language First-Principles Thesis (5-Rung Why-Ladder)

| Rung | Unit Economics & GPU-Second Cost Governor |
|---|---|
| **1. `what_changed`** | The proposed **per-run GPU-Second Cost Governor** would route eligible workloads across research-backed compute options such as 4-step rectified flow, `R=4` hybrid-anchor video blocks, verified quantization, and local NPU execution after those adapters and gates are implemented. |
| **2. `why_it_helps`** | In the cited experiments, straightened flow trajectories reduced model passes, hybrid anchors reduced tested video attention operations, and quantization reduced weight memory. These findings motivate evaluation; their benefits are not yet established in Sightline serving. |
| **3. `why_that_matters` + `fundamental_limit`** | **`waiting_or_movement`** and **`boundary_constraint`** — Every unnecessary matrix multiply or off-chip memory fetch consumes GPU-seconds, VRAM, and wall-clock latency. Without a deterministic cost governor, video and multi-view workloads blow past unit-economics ceilings or trigger OOM crashes on edge hardware. |
| **4. `simple_picture`** | Like shipping parcels with a smart postage scale: you do not charter a cargo plane (cloud H100) for a letter going across town (local INT4 NPU), and you do not take 50 zigzag turns when a straight highway gets you there in 4—while still refusing to ship any package that fails safety inspection. |
| **5. `disproof_test`** | If a cost-governor downgrade causes `accuracy_delta_pct > 2.0%` (Invariant 5), `reprojection_error_px > 2.5` (Invariant 4), `swap_test_pass == false` emitted as allowed (Invariant 2), or `system1_latency_ms > 20.0` (Invariant 3), the cost downgrade MUST be rejected and the request blocked or escalated (`GATED_BLOCKED`). |

---

## 2. CVPR 2026 Compute & Memory Experiment Ledger

The figures below come from deterministic zero-GPU research experiments in `data/exports/lab-verification-results.json`. They are not production cost savings or evidence that the optimizations are integrated into Sightline:

| Optimization Lever | Sightline Product(s) | Baseline Cost Driver | Optimized Regime | Verified Lab Receipt (`lab-verification-results.json`) | Invariant Guardrail |
|---|---|---|---|---|---|
| **Explicit 3DGS Rasterization** | Spatial, Reflex | Volumetric raymarching | `gsplat` tile rasterization | `lab02`: **49.15×** fewer render ops; 46.8× depth MAE cut | Invariant 4 (`reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`, `>= 60 FPS`) |
| **4-Step Rectified Flow** | Studio | 50-step curved denoising | 4-step straight-path flow | `lab05`: **12.5×** fewer forward passes (`0.0` vs `0.4712` 4-step discretization error) | Invariant 1 (`c2pa_verified: true`, Evidence Bundle SHA-256) |
| **Attention Surgery Hybrid Anchors (`R=4`)** | Studio, Reflex (`world_sim`) | Full quadratic video attention ($O(N^2)$) | `R=4` global anchors + linear local blocks | `lab03`: **6×–15.47×** FLOP cut (`57.6 → 3.72 Gops` at 7.5 s / 30k tokens); FP16 attention memory **`1.8 GB → 0.11 GB`** (**16.36×** cut) | Invariant 1 + temporal consistency check |
| **FP8 / INT4 / FP4 Quantization** | Edge, Verify (`vlm`) | FP32 / FP16 weight transfers | INT4 / FP4 NPU & FP8 GPU serving | `lab07`: **8.0×** weight memory compression; `1.0%` accuracy drop (`98.7% → 97.7%`) | Invariant 5 (`accuracy_delta_pct <= 2.0%`, `tta_rollback_triggered: false`) |
| **Tenant-Scoped DAG Memoization** | Proposed for all products | Re-running identical inputs | Cache by `(tenant_id, input_sha256, model_version, params_hash)` | No platform benchmark or cost receipt; proposed only | Invariant 1 (exact `bundle_sha256` verification) |

---

## 3. Cloud GPU vs. Local NPU Routing Thresholds

The target Plane 2 router would evaluate modality, latency SLA, privacy tier, and memory footprint to choose between **Local NPU / Edge** and **Cloud GPU** providers. The thresholds below are proposed policy values, not active routing behavior:

| Routing Dimension | Route to **Local NPU / Edge** | Route to **Cloud GPU Pool** | Hard Tie-Breaker Rule |
|---|---|---|---|
| **Control Loop Latency SLA** | `<= 20.0 ms` (`50 Hz` Reflex System-1) or `< 30 ms` offline Edge | `200 ms – 15 s` (System-2 VLA, Spatial 3DGS fit, Studio 7.5 s video) | System-1 reflex NEVER crosses a network boundary (Invariant 3) |
| **Model Weight Footprint** | `<= 4 GB` at INT4/FP4 (`8×` compressed from `<= 32 GB` FP32) | `> 4 GB` (e.g., full `VGGT` + `gsplat`, `Wan2.1`/`Cosmos` video DiTs, 72B VLM) | If local NPU quantization causes `accuracy_delta_pct > 2.0%`, block local deploy (Invariant 5) |
| **Privacy / Offline Boundary** | Air-gapped factory, digital pathology WSI, defense SAR, zero-egress tenant | Cloud-permitted tenant with KMS-isolated S3 prefix | Air-gapped / zero-egress tenants NEVER route to cloud GPU |
| **Video / Multi-View Token Budget** | Short local preview (`<= 8,000` tokens, `attention_surgery_hybrid`, `<= 0.11 GB` attn) | Full `>= 30,000` tokens (7.5 s–15 s 720p video) or `>= 12` multi-view 3DGS frames | Above `1.8 GB` raw attention matrix, `attention_surgery_hybrid` is mandatory on all tiers |

---

## 4. Proposed Per-Run Cost Governor Policy Engine

The current `pipeline_runs` schema has no estimated or actual GPU-cost field, and no runtime cost governor is attached. The target design would record estimated and actual cost, then run this deterministic pre-dispatch check when a GPU provider is integrated:

1. **Pre-Flight Estimate:** Compute `estimated_gpu_cost_usd = worker_pool_rate_per_sec * estimated_latency_sec` (using `steps`, `attention_mode`, `view_count`, and `quantization_precision`).
2. **Tenant Budget Check:** Compare against `tenant.max_cost_per_run_usd` and `tenant.daily_budget_remaining_usd`.
3. **Policy Action (Strict Non-Compensatory Rule):**
   - **Within budget:** Dispatch as requested.
   - **Exceeds soft cap (`> 80%` of run cap):** Automatically apply **safe compute-saving optimizations** only if they preserve all invariants:
     - Studio: clamp `steps` from `50 → 4` (`12.5×` cut) and force `attention_mode = "attention_surgery_hybrid"` (`15.47×` cut).
     - Edge/Verify: select verified `FP8` or `INT4` replica only if its calibration receipt proves `accuracy_delta_pct <= 2.0%`.
   - **Exceeds hard cap (`> 100%` of run cap or daily budget exhausted):** Reject immediately with `402 Payment Required` / `429 Budget Exceeded` and emit a `GATED_BLOCKED` receipt.

> **Non-Compensatory Cost Invariant:** The Cost Governor MUST **NEVER** save GPU-seconds by skipping the Counterfactual Image-Swap Gate (Invariant 2), disabling the 50 Hz `SAFE_HOLD` interlock (Invariant 3), skipping Spatial metric calibration (Invariant 4), skipping Edge TTA drift checks (Invariant 5), or omitting C2PA/SHA-256 Evidence Bundle signing (Invariant 1).
