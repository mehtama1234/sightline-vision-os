# Sightline Vision OS — Five North-Star Product Blueprints

Each North-Star product snaps onto the shared **Sightline Vision OS** core ([`SYSTEM-DESIGN-BACKEND.md`](SYSTEM-DESIGN-BACKEND.md) & [`SYSTEM-DESIGN-FRONTEND.md`](SYSTEM-DESIGN-FRONTEND.md)) and is explicitly engineered to overcome one of the **6 Fundamental Limits** identified across 4,073 CVPR 2026 papers.

---

## Product 1 — Sightline Spatial (Living 3D Digital Twin Studio)

- **CVPR Pillars**: `02-threed-geometry-splatting` (1,126 papers, 30.1% lab) + `01-perceive-object-grounding` (277 papers) + `05-generation-controllable-pixels`
- **Fundamental Limit Attacked**: `information` (single flat photos destroy depth and metric scale)
- **North-Star User Promise**: *"Walk through any room, construction site, or retail space with a phone → get a metric-accurate, click-to-segment, relightable 3D Gaussian Splat world in under 15 seconds (zero COLMAP wait)."*
- **Target Personas**:
  - *Leaders*: Architecture, VFX, real-estate, and robotics-sim teams replacing multi-hour photogrammetry pipelines.
  - *Founders*: Vertical digital-twin SaaS with instant mobile capture and semantic object querying.
  - *Builders*: Composable `VGGT -> gsplat -> SAM 2` pipeline with WebGPU progressive streaming.
- **Adopt vs. Build Stack**:
  - **Adopt**: `VGGT` (feed-forward pose + point maps), `Depth Pro` (sharp monocular metric prior), `gsplat` (CUDA 3DGS rasterizer), `SAM 2` (object masks).
  - **Build (Moat)**: Metric-scale calibration gate (reprojection + known-object prior check), reflective/blank-wall confidence heatmap, and chunked WebGPU LOD streaming.
- **Target SLAs & Disproof Gate**:
  - Feed-forward preview `< 1.5 s`; refined `.splat` `< 15 s`; WebGPU viewport `>= 60 FPS`.
  - *Disproof Gate*: Rejects and flags scenes where multi-view reprojection error exceeds threshold or metric scale variance exceeds 5% (verified in `labs/lab02_threed_geometry_splatting.py`).

---

## Product 2 — Sightline Studio (Interactive Controllable Media & Video Engine)

- **CVPR Pillars**: `05-generation-controllable-pixels` (588 papers, 40.2% lab — highest in CVPR) + `03-video-temporal-world-models` (731 papers, 35.2% lab) + `08-frontier-sensors-trust`
- **Fundamental Limit Attacked**: `waiting_or_movement` (50-step curved denoising + quadratic video attention) & `boundary_constraint` (IP/provenance)
- **North-Star User Promise**: *"Sub-second conversational image editing and >5-second controllable video generation on workstation/edge GPUs with locked pose, layout, character identity, and built-in C2PA provenance."*
- **Target Personas**:
  - *Leaders*: Creative studios, e-commerce, and gaming asset pipelines needing brand-safe, predictable generation.
  - *Founders*: Controllable vertical design tools (interior design, fashion try-on, storyboarding) that win on control + provenance rather than base-model pretraining.
  - *Builders*: Composable node-graph runtime (ComfyUI-compatible JSON DAGs) with 4-step rectified flow and hybrid-anchor video blocks.
- **Adopt vs. Build Stack**:
  - **Adopt**: `FLUX`-class rectified flow backbones, `Wan2.1`/`HunyuanVideo` open DiTs, `ControlNet`/`IP-Adapter`.
  - **Build (Moat)**: **Attention Surgery** hybrid global-anchor video runtime (`R=2/4` heterogeneous knapsack block allocation — cutting 7.5s attention compute ~6×–15× and eliminating mobile OOM), multi-constraint layout solver, and automatic C2PA + SynthID signing on every export.
- **Target SLAs & Disproof Gate**:
  - Interactive 4-step image edit `< 600 ms`; 7.5s 720p video clip `< 8 s` on single H100; 100% outputs C2PA-signed.
  - *Disproof Gate*: Verified against `labs/lab03_video_temporal_world_models.py` (memory/FLOP scaling) and `labs/lab05_generation_controllable_pixels.py` (4-step straight vs. curved discretization error).

---

## Product 3 — Sightline Verify (Zero-Hallucination Document, Chart & GUI Agent)

- **CVPR Pillars**: `04-vlm-grounded-reasoning` (628 papers, 29.7% lab; GUI agents = 62.5% lab, Doc/Chart = 55.6% lab) + `01-perceive-object-grounding`
- **Fundamental Limit Attacked**: `incentive_or_proxy_gap` (language priors overriding pixel evidence)
- **North-Star User Promise**: *"Every answer, table number, chart count, or desktop/mobile UI click is pinned to exact pixel coordinates and passes a counterfactual image-swap check—if the model cannot point to it, it cannot claim it."*
- **Target Personas**:
  - *Leaders*: Enterprise document/RAG teams, financial/legal analysts, and RPA/QA automation leaders blocked by VLM hallucinations.
  - *Founders*: High-trust vertical agents (insurance claims, medical intake, compliance review, UI testing) where auditability is the buyer requirement.
  - *Builders*: `vLLM` multimodal serving + crop/zoom visual chain-of-thought + programmatic `GRPO` visual verifiers.
- **Adopt vs. Build Stack**:
  - **Adopt**: `Qwen2.5-VL`/`Qwen3-VL` + `FastVLM` (low-TTFT encoder) + `vLLM`/`SGLang` multimodal prefix caching + `Docling` layout parsing.
  - **Build (Moat)**: Mandatory **Coordinate-Pinned Claim Schema** (`grounded_claims` table), automated **Counterfactual Swap-Image Gate** (re-queries with masked/swapped crop to detect language-prior hallucination), and visual prompt-injection sanitizer (adversarial robustness = 0.0% lab share in CVPR!).
- **Target SLAs & Disproof Gate**:
  - Time-to-first-token `< 250 ms`; 100% of numeric/entity claims carry `[x1, y1, x2, y2]` bounding boxes; counterfactual hallucination rate `< 2%` (verified in `labs/lab04_vlm_grounded_reasoning.py`).

---

## Product 4 — Sightline Reflex (Sim-to-Real Physical-AI & Dual-System Robot Platform)

- **CVPR Pillars**: `06-embodied-vision-action` (65 papers, 27.8% lab; robot control subtheme = 66.7% lab, driving = 50.0% lab) + `03-video-temporal-world-models` + `02-threed-geometry-splatting`
- **Fundamental Limit Attacked**: `feedback_or_delay` (sensing-to-action latency compounds errors into physical collisions/drops)
- **North-Star User Promise**: *"Turn real warehouse/factory camera logs into interactive 3DGS + World-Model stress-test rollouts, then deploy a dual-system robot brain (1–2 Hz VLM planner + 50 Hz local safety-gated reflex controller)."*
- **Target Personas**:
  - *Leaders*: Warehouse automation, manufacturing robotics, and autonomous fleet engineering teams.
  - *Founders*: Simulation-to-deployment verification platforms and brownfield factory pick-and-place / manipulation stacks.
  - *Builders*: `NuRec`/`gsplat` log-to-sim + `Cosmos`/`V-JEPA 2` rollout generator + Rust/ONNX 50 Hz local reflex runtime.
- **Adopt vs. Build Stack**:
  - **Adopt**: `NVIDIA Cosmos` / `V-JEPA 2` world models, `Omniverse NuRec`, `pi0`/`GR00T N1` VLA backbones.
  - **Build (Moat)**: Deterministic **< 20 ms Local Reflex & Safety Envelope** decoupled from cloud/System-2 latency, stage-by-stage pick-and-place drop/crush verification, and automated corner-case sim replay.
- **Target SLAs & Disproof Gate**:
  - Local reflex loop `50 Hz` (`<= 20 ms` p99); graceful safe-stop if System-2 stalls `> 200 ms`; zero silent stage failures (verified in `labs/lab06_embodied_vision_action.py`).

---

## Product 5 — Sightline Edge (Offline Scientific, Medical & Industrial Vision Copilot)

- **CVPR Pillars**: `08-frontier-sensors-trust` (438 papers, 17.2% lab) + `07-learning-scarce-data-efficiency` (117 papers, 16.4% lab) + `01-perceive-object-grounding` (12.7% lab)
- **Fundamental Limit Attacked**: `sample_support` (domain shift & scarce labels) & `boundary_constraint` (non-RGB sensor physics, edge power, privacy/unlearning)
- **North-Star User Promise**: *"Private, offline domain-specialist vision for digital pathology, satellite Earth observation, and event-camera factory inspection that adapts to weather/equipment shift on-device without cloud round-trips."*
- **Why This Is the #1 Startup White Space**: Our CVPR 2026 audit proves giant labs under-invest here—domain-shift perception (`3.2%` lab share), adversarial robustness (`0.0%` lab share), scientific instruments (`9.1%` lab share), and Earth observation (`11.1%` lab share, **`44.9%` open-source code rate**) are overwhelmingly university-led with rich open-source foundations ready to productize.
- **Adopt vs. Build Stack**:
  - **Adopt**: `MedGemma`/`UNI` (pathology), `Prithvi`/`Clay` (multispectral/SAR), `Prophesee`/`Sony` event sensors, `TensorRT Model Optimizer` / `CoreML` / `Qualcomm AI Hub` (INT4/FP4).
  - **Build (Moat)**: Bounded **Online Test-Time Adaptation (TTA)** with automatic drift-collapse guardrails, sensor-native preprocessing (microsecond event streams, gigapixel WSI pyramids), verifiable machine-unlearning audit logs, and C2PA capture-time signing.
- **Target SLAs & Disproof Gate**:
  - Offline NPU inference `< 30 ms` at INT4 (`8×` smaller weights, `< 2%` accuracy drop vs. FP32); event-camera temporal blur `< 1 px`; 100% tamper detection on signed captures (verified in `labs/lab07_learning_scarce_data_efficiency.py` and `labs/lab08_frontier_sensors_trust.py`).

---

## Stage A Extensions & Shared Operational Architecture

- **Product Extensions 6 & 7:** [`PRODUCT-EXTENSIONS-6-7.md`](PRODUCT-EXTENSIONS-6-7.md) — Stage A blueprints for **Product 6: Sightline Shield** (Adversarial & Visual Prompt-Injection Firewall, `0.0%` CVPR lab share) and **Product 7: Sightline Atlas** (Earth Observation & Scientific Instrument Discovery, `11.1%` / `9.1%` lab share) following [`specs/EXTENSION-GUIDE.md`](../../specs/EXTENSION-GUIDE.md).
- **Cross-Product Flywheel:** [`DATA-CALIBRATION-FLYWHEEL.md`](DATA-CALIBRATION-FLYWHEEL.md)
- **Multi-Tenant Security & Failure Recovery:** [`SECURITY-AND-RECOVERY.md`](SECURITY-AND-RECOVERY.md)
- **Unit Economics & GPU-Second Cost Governor:** [`UNIT-ECONOMICS-COST-GOVERNOR.md`](UNIT-ECONOMICS-COST-GOVERNOR.md)
- **Architecture Decision Record:** [`ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md)

