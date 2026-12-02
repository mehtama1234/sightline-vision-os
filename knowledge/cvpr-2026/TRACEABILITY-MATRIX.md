# Sightline Vision OS — Research-to-Platform Traceability Matrix

> **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, `inspection_scope: complete_source_read`)
> - `analysis/ecosystem/trends_radar.json` (`source_sha256`: `c74950fb0ed410385a16723e417f36b343436114a7801877ba4153ead8eddb74`)
> - `data/exports/lab-verification-results.json` (`source_sha256`: `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)

Every product decision, system gate, and Build-vs-Adopt rule in **Sightline Vision OS** traces directly to verified primary artifacts in `mehtama1234/cv-conference-analysis`.

---

## 1. Subsystem → CVPR 2026 Evidence Map

| Platform Product / Subsystem | Primary CVPR Pillar(s) | Papers / Lab Share / Code | Fundamental Limit | Deep Survey & MML Brief | Zero-GPU Verification Lab |
|---|---|---|---|---|---|
| **Sightline Spatial** (`VGGT` + `gsplat` + `SAM 2` + metric gate) | `threed` + `perceive` | 1,126 (30.1% lab, 25.0% code) + 277 (12.7% lab, 26.0% code) | `information` | [02-threed](../../research/deep-surveys/02-threed-geometry-splatting.md) · [mml/02](../../mml/02-threed-geometry-splatting.md) · [01-perceive](../../research/deep-surveys/01-perceive-object-grounding.md) | [lab02](../../labs/lab02_threed_geometry_splatting.py) (46.8× MAE cut, 49.15× splat speedup) + [lab01](../../labs/lab01_perceive_object_grounding.py) |
| **Sightline Studio** (`FLUX` 4-step flow + Attention Surgery video + C2PA) | `generation` + `video` | 588 (40.2% lab, 22.8% code) + 731 (35.2% lab, 24.4% code) | `waiting_or_movement` | [05-generation](../../research/deep-surveys/05-generation-controllable-pixels.md) · [mml/05](../../mml/05-generation-controllable-pixels.md) · [03-video](../../research/deep-surveys/03-video-temporal-world-models.md) | [lab05](../../labs/lab05_generation_controllable_pixels.py) (12.5× fewer passes) + [lab03](../../labs/lab03_video_temporal_world_models.py) (15.47× compute cut, 1.8→0.11 GB) |
| **Sightline Verify** (Coord-pinned VLM + swap-image gate + GUI agent) | `vlm` + `perceive` | 628 (29.7% lab, 26.8% code; GUI agents 62.5% lab) | `incentive_or_proxy_gap` | [04-vlm](../../research/deep-surveys/04-vlm-grounded-reasoning.md) · [mml/04](../../mml/04-vlm-grounded-reasoning.md) | [lab04](../../labs/lab04_vlm_grounded_reasoning.py) (hallucination 28.4% → 0.4%, exact count 33.2% → 89.6%) |
| **Sightline Reflex** (`NuRec`/`Cosmos` sim + 50 Hz local reflex VLA) | `embodied` + `video` + `threed` | 65 (27.8% lab; robot control 66.7% lab, driving 50.0% lab) | `feedback_or_delay` | [06-embodied](../../research/deep-surveys/06-embodied-vision-action.md) · [mml/06](../../mml/06-embodied-vision-action.md) | [lab06](../../labs/lab06_embodied_vision_action.py) (20 ms stable 0.0 error vs. 400 ms overshoot 16.59) |
| **Sightline Edge** (Sensor-native + online TTA + INT4 NPU + C2PA/unlearning) | `emerging` + `learning` | 438 (17.2% lab; Earth obs 44.9% code) + 117 (16.4% lab, 27.4% code) | `sample_support` + `boundary_constraint` | [07-learning](../../research/deep-surveys/07-learning-scarce-data-efficiency.md) · [08-frontier](../../research/deep-surveys/08-frontier-sensors-trust.md) · [mml/07](../../mml/07-learning-scarce-data-efficiency.md) · [mml/08](../../mml/08-frontier-sensors-trust.md) | [lab07](../../labs/lab07_learning_scarce_data_efficiency.py) (TTA 81.3%→98.7%, INT4 8× smaller) + [lab08](../../labs/lab08_frontier_sensors_trust.py) (200× sharper event blur + 100% C2PA tamper detect) |

---

## 2. Authoritative Local Data Sources (Read by Platform APIs & UI)

When Codex builds `/v1/research/trace/{product}` and the Frontend **"Why This Works"** drawer, it reads directly from these existing JSON artifacts in this repository:
1. `analysis/ecosystem/trends_radar.json` — Master v2.0.0 dataset (8 themes, 65 subthemes, 29 industrial labs, 43 non-CVPR industry signals, 5 sister conferences).
2. `analysis/ecosystem/subtheme_intelligence.json` — Exact paper counts, lab shares, code rates, and sector lean (`lab_heavy` / `balanced` / `academia_led`) for all 65 subthemes.
3. `data/exports/lab-verification-results.json` — Live deterministic receipts from all 8 Zero-GPU labs.
4. `mml/01-*.json` through `mml/08-*.json` — Validated 5-Rung Why-Ladder + 3-Layer MML packets (`review_status: "draft_awaiting_meaning_review"`, `claims_allowed: false` until human Meaning Review via `why_ladder.py promote`).
5. `data/exports/notebooklm/INDEX.md` — 24 NotebookLM podcast kits synced to Google Drive (`Signal-Desk-NotebookLM/cv-conference-analysis/`).
