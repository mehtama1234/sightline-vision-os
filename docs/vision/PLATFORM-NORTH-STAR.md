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

This repository is organized with the **Platform & Product Vision in the foreground** and **Verified CVPR 2026 Research Evidence in the background**:

```text
cv-conference-analysis/
├── NORTH-STAR-PLATFORM.md                  # You are here — Executive Vision & Repo Map
├── platform/                               # FOREGROUND: Product & System Design Specs (Codex-Ready)
│   ├── 01-SYSTEM-ARCHITECTURE.md           # Full Frontend + Backend + Edge + Data System Design
│   ├── 02-FIVE-NORTH-STAR-PRODUCTS.md      # Deep Product Specs for all 5 North-Star Products
│   ├── 03-RESEARCH-TO-PLATFORM-TRACEABILITY.md  # Exact links from subsystems -> CVPR papers & labs
│   └── CODEX-BUILD-HANDOFF.md              # Turnkey 6-Wave Build Playbook & Acceptance Tests for Codex
│
├── research/deep-surveys/                  # BACKGROUND RESEARCH: 8 Deep Technical Surveys (45k+ words)
├── mml/                                    # FIRST-PRINCIPLES: 8 Validated 5-Rung Why-Ladder + MML Briefs
├── labs/                                   # VERIFICATION: 8 Deterministic Zero-GPU Labs (8/8 PASS)
├── analysis/
│   ├── ecosystem/                          # 4,073-paper lab matrix, 65 subthemes, 43 industry signals
│   ├── per-paper/                          # 4,073 structured CVPR 2026 paper JSON extracts
│   ├── themes/                             # 8 canonical themes & 65 subtheme contracts
│   └── mml/subthemes/                      # 65 validated subtheme-level Why-Ladder drafts
├── data/exports/notebooklm/                # 24 NotebookLM Podcast Kits (synced to Google Drive)
└── site/learn.html                         # Active Learning Workbench
```

---

## 4. Reading Order

- **Product & Engineering Leaders**: Read this page → [02-FIVE-NORTH-STAR-PRODUCTS.md](platform/02-FIVE-NORTH-STAR-PRODUCTS.md) → [03-RESEARCH-TO-PLATFORM-TRACEABILITY.md](platform/03-RESEARCH-TO-PLATFORM-TRACEABILITY.md).
- **System Architects**: Read [01-SYSTEM-ARCHITECTURE.md](platform/01-SYSTEM-ARCHITECTURE.md) for the full backend, frontend, edge, storage, and API contracts.
- **Codex / Implementation Teams**: Start directly with [CODEX-BUILD-HANDOFF.md](platform/CODEX-BUILD-HANDOFF.md) — it defines the monorepo layout, mockable zero-GPU worker interfaces, 6 bounded build waves, and exact verification commands.
