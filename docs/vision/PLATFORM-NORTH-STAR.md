# Sightline Vision OS — North-Star Platform Vision & CVPR 2026 Architecture

> **One Composable Visual Intelligence Platform. Five North-Star Products. Grounded in 4,073 CVPR 2026 Papers, 65 Canonical Subthemes, 29 Industrial Labs, 43 Production Signals, and 6 Fundamental Limits.**

---

## 1. The Visionary Thesis

For two decades, computer vision was built as **eight disconnected silos**: object detectors here, 3D reconstruction there, video models over there, medical/industrial sensors somewhere else. Every product team rebuilt its own data pipeline, inference runtime, evaluation harness, and UI from scratch.

Our full-corpus audit of **4,073 CVPR 2026 papers** (`analysis/ecosystem/trends_radar.json`) proves that era is over. The entire field has converged onto **three reusable foundation engines** sitting on top of **one Trust, Adaptation & Edge substrate**:

1. **Perceptual & Geometric Backbone**: Self-supervised dense visual features (`DINOv2`/`SigLIP2`), promptable masks (`SAM 2`), feed-forward 3D geometry (`VGGT`), and explicit 3D Gaussian Splatting (`gsplat`).
2. **Temporal & Generative Engine**: Straight-path Rectified Flow (`FLUX`-class, 4–8 steps), Hybrid Global-Anchor Attention (`Attention Surgery`, ~6× faster video blocks), and physics-aware World Models (`Cosmos`, `Veo`, `V-JEPA 2`).
3. **Grounded Reasoning & Action Engine**: Dynamic-resolution VLMs (`Qwen-VL`, `FastVLM`) trained with coordinate-verified rewards (`GRPO`), paired with Dual-System Vision-Language-Action (`VLA`) controllers (slow reasoning planner + 50 Hz local reflex loop).
4. **Trust, Adaptation & Edge Substrate**: Unlabeled Test-Time Adaptation (`TTA`), `FP8/FP4/INT4` quantization, cryptographic provenance (`C2PA`/`SynthID`), and counterfactual hallucination/safety gates.

**Sightline Vision OS** unifies these four layers into **one composable platform** (shared backend DAG orchestrator, GPU/Edge serving planes, provenance ledger, and WebGPU frontend studio) powering **five North-Star products**—serving **product/engineering leaders** (build vs. adopt strategy), **founders** (high-moat white space where academia leads corporate labs), and **builders** (turnkey Codex implementation specs).

---

## 2. Build vs. Adopt vs. Moat (Grounded in CVPR 2026 Lab Data)

Every architectural choice in Sightline Vision OS follows our verified CVPR 2026 **Industrial-Lab Concentration vs. Academia Split** (`2,371 / 4,073` papers with resolved affiliations, `58.2%` coverage; `1,015` open-code repos, `24.9%` code rate):

| CVPR Theme | Papers | Lab Share | Open Code | Strategic Rule for Sightline Vision OS |
|---|---:|---:|---:|---|
| **Generation** (`generation`) | 588 | **40.2%** | 22.8% | **ADOPT** base flow models (`FLUX`/open DiTs); **BUILD** layout/identity control graphs & C2PA lineage. |
| **Video & World** (`video`) | 731 | **35.2%** | 24.4% | **ADOPT** base video/world models (`Wan`/`Cosmos`/`V-JEPA 2`); **BUILD** hybrid anchor acceleration & temporal consistency gates. |
| **3D Shape** (`threed`) | 1,126 | **30.1%** | 25.0% | **ADOPT** `VGGT`/`gsplat`/`Depth Pro`; **BUILD** metric-scale calibration, relighting, and WebGPU streaming. |
| **VLM & Agents** (`vlm`) | 628 | **29.7%** | 26.8% | **ADOPT** `Qwen-VL`/`FastVLM` + `vLLM`; **BUILD** coordinate-pinned verification & anti-hallucination/injection guardrails (GUI agents = 62.5% lab share). |
| **Embodied Action** (`embodied`) | 65 | **27.8%** | 24.6% | **ADOPT** sim/VLA backbones (`GR00T`/`NuRec`); **BUILD** deterministic <50 ms local reflex safety gates & sim-to-real telemetry. |
| **Frontier & Trust** (`emerging`) | 438 | **17.2%** | 26.5% | **BUILD MOAT** — heavily university-led (Earth obs 11.1% lab / 44.9% code; scientific 9.1%; adversarial robustness 0.0%). |
| **Learning & Edge** (`learning`) | 117 | **16.4%** | 27.4% | **BUILD MOAT** — unlabeled Test-Time Adaptation, drift monitoring, and verified INT4/FP4 edge deployment. |
| **Perceive** (`perceive`) | 277 | **12.7%** | 26.0% | **ADOPT** `SAM 2`/`DINO`/`YOLO11`; **BUILD MOAT** on domain-shift resilience (3.2% lab share) & long-tail industrial grounding. |

---

## 3. Product-First Repository Organization

This repository is organized with the **Platform & Product Vision in the foreground**, **Executable Contracts & Acceptance Gates in `specs/`**, and **Pinned CVPR 2026 Research Evidence in `knowledge/`**:

```text
sightline-vision-os/
├── AGENTS.md                               # 6 Non-Negotiable Visual OS Invariants + MML Standard
├── LONG-TERM-GOAL.md                       # End-to-End Execution Charter (Stage A + Waves 0–5)
├── docs/vision/                            # FOREGROUND: Vision, Product & Operational Architecture
│   ├── PLATFORM-NORTH-STAR.md              # You are here — Executive Vision & Repo Map
│   ├── PRODUCT-PORTFOLIO.md                # Deep Product Blueprints for Products 1–5
│   ├── PRODUCT-EXTENSIONS-6-7.md           # Stage A Blueprints for Products 6 (Shield) & 7 (Atlas)
│   ├── SYSTEM-DESIGN-BACKEND.md            # 4-Plane Backend, DAG Orchestrator, 6 Worker Pools & SQL DDL
│   ├── SYSTEM-DESIGN-FRONTEND.md           # 3-Pane Sightline Studio Shell & Realtime UI Architecture
│   ├── SIGNAL-UI-KIT-EXTENSIONS.md         # 6 @mehtama1234/signal-desk-ui/vision Primitive Contracts
│   ├── DATA-CALIBRATION-FLYWHEEL.md        # Cross-Product Visual Data & Calibration Flywheel (Tenant-Safe)
│   ├── SECURITY-AND-RECOVERY.md            # Multi-Tenant SHA-256 Storage, Sanitizer, Retries & Degradation
│   ├── UNIT-ECONOMICS-COST-GOVERNOR.md     # GPU-Second Cost Governor, Quantization & Cloud-vs-NPU Routing
│   └── CODEX-HANDOFF-SPEC.md               # 6-Wave Build Playbook & Acceptance Criteria
├── specs/
│   ├── ADRs/                               # ADR-001 through ADR-004 (UI, Gates, Mock Runtime, Stage A Ops)
│   ├── contracts/                          # OpenAPI 3.1, WS 50 Hz Telemetry & Evidence Bundle Schemas
│   ├── fixtures/                           # 5 Golden Offline Zero-GPU Fixtures
│   ├── acceptance/test_invariants.py       # Executable 6-Invariant Acceptance Suite
│   └── EXTENSION-GUIDE.md                  # 5-Step Checklist for Product 6+ Extensions
├── knowledge/cvpr-2026/
│   └── TRACEABILITY-MATRIX.md              # SHA-256 Pinned Upstream Evidence (cv-conference-analysis @ 8e5fe24)
├── packages/                               # core, orchestrator, workers, products/*, signal-vision-ui
└── apps/                                   # api (FastAPI REST/SSE/WS) & web (Sightline Studio)
```

---

## 4. Reading Order

- **Product & Engineering Leaders**: Read this page → [PRODUCT-PORTFOLIO.md](PRODUCT-PORTFOLIO.md) → [PRODUCT-EXTENSIONS-6-7.md](PRODUCT-EXTENSIONS-6-7.md) → [TRACEABILITY-MATRIX.md](../../knowledge/cvpr-2026/TRACEABILITY-MATRIX.md).
- **System & Security Architects**: Read [SYSTEM-DESIGN-BACKEND.md](SYSTEM-DESIGN-BACKEND.md), [SYSTEM-DESIGN-FRONTEND.md](SYSTEM-DESIGN-FRONTEND.md), [DATA-CALIBRATION-FLYWHEEL.md](DATA-CALIBRATION-FLYWHEEL.md), [SECURITY-AND-RECOVERY.md](SECURITY-AND-RECOVERY.md), [UNIT-ECONOMICS-COST-GOVERNOR.md](UNIT-ECONOMICS-COST-GOVERNOR.md), and [ADR-004](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md).
- **Codex / Implementation Teams**: Start directly with [CODEX-HANDOFF-SPEC.md](CODEX-HANDOFF-SPEC.md) and [SIGNAL-UI-KIT-EXTENSIONS.md](SIGNAL-UI-KIT-EXTENSIONS.md) — they define the monorepo layout, mockable zero-GPU worker interfaces, 6 bounded build waves, and exact verification commands.
