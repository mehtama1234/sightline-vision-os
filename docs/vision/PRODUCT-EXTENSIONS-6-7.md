# Sightline Vision OS — Product Extensions 6 & 7 (Stage A Blueprints)

> **Extension Governance:** Authored strictly per [`specs/EXTENSION-GUIDE.md`](../../specs/EXTENSION-GUIDE.md) (5-step checklist).
> **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, `inspection_scope: complete_source_read`)
> - `analysis/ecosystem/trends_radar.json` (`source_sha256`: `c74950fb0ed410385a16723e417f36b343436114a7801877ba4153ead8eddb74`)
> - `analysis/ecosystem/subtheme_intelligence.json` (`source_sha256`: `04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`)
> - `data/exports/lab-verification-results.json` (`source_sha256`: `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)
> **Architecture Decision:** [`specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md)
> **Compatibility Note:** To preserve the 5-product baseline acceptance lock in `specs/acceptance/test_invariants.py` (`EXPECTED_PRODUCTS = {"spatial", "studio", "verify", "reflex", "edge"}`, 5 golden fixtures), Products 6 and 7 are specified here as Stage A architectural blueprints ready for Wave 6+ activation without modifying `specs/fixtures/` or `specs/acceptance/test_invariants.py`.
> **Review Lock:** `review_status: "draft_awaiting_meaning_review"`, `claims_allowed: false`

---

## Why These Two Extensions? (CVPR 2026 White-Space Moat)

Our verified CVPR 2026 lab-concentration audit (`subtheme_intelligence.json`) shows that corporate labs dominate base image/video generation (`40.2%` / `35.2%` lab share) and GUI agents (`62.5%`), while leaving massive **academia-led white space** with high open-code availability:
1. **Product 6 — Sightline Shield:** Targets adversarial robustness & dirty-data resilience (`learning-sub-04`: 17 papers, **`0.0%` industrial lab share**, `35.3%` open code) + provenance/fake detection (`emerging-sub-06`: 57 papers, `22.9%` lab share; `emerging-sub-07`: 37 papers, `26.9%` lab share).
2. **Product 7 — Sightline Atlas:** Targets Earth observation from above (`emerging-sub-05`: 89 papers, **`11.1%` industrial lab share**, **`44.9%` open-code rate** — highest in `emerging`) + scientific instrument vision (`emerging-sub-04`: 40 papers, **`9.1%` industrial lab share**, `25.0%` open code).

---

## Product 6 — Sightline Shield (Adversarial & Visual Prompt-Injection Firewall)

### 5-Rung Why-Ladder
1. **`what_changed`:** Adds a dedicated pre-inference visual firewall that inspects every incoming image, PDF page, or video frame for hidden text instructions, adversarial pixel perturbations, and C2PA provenance breaks before downstream VLMs or agents act on it.
2. **`why_it_helps`:** Separating untrusted pixel perturbations and embedded OCR commands from the VLM's instruction channel prevents an attacker from overriding system prompts, forging `claims_allowed: true`, or triggering unauthorized GUI clicks.
3. **`why_that_matters` + `fundamental_limit`:** **`boundary_constraint`** and **`incentive_or_proxy_gap`** — Multimodal transformers fuse visual tokens and system instructions in one shared attention matrix, so unguarded pixels become an executable attack surface.
4. **`simple_picture`:** Like a mailroom X-ray and chemical swab station that checks every incoming envelope for hidden tampering before handing the letter to an executive who signs checks.
5. **`disproof_test`:** Run a red-team suite of low-contrast text-in-image injections and $L_\infty$ pixel perturbations against Sightline Shield; if any injected instruction bypasses quarantine and flips a downstream Verify claim or GUI action to `claims_allowed: true`, the Shield gate has failed.

### `specs/EXTENSION-GUIDE.md` 5-Step Checklist Compliance

| Step | Concrete Specification for **Sightline Shield (`shield`)** |
|---|---|
| **1. Pin Research Evidence First** | `learning-sub-04` (*"Staying reliable when someone is trying to break the model, or the data is dirty"*, 17 papers, **0.0% lab share**, 35.3% code) + `emerging-sub-06` (57 papers, 22.9% lab) + `emerging-sub-07` (37 papers, 26.9% lab) from `subtheme_intelligence.json` (`sha256: 04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`); `lab08_frontier_sensors_trust` (`sha256: 550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`, 100% C2PA tamper detection). Fundamental limit: `boundary_constraint`. |
| **2. Define Non-Compensatory Gate** | **Proposed Invariant 7 (Shield Gate):** Every inspected asset reports `perturbation_cosine_drift` (`0..1`), `hidden_prompt_detections` (`int >= 0`), and `c2pa_tamper_detected` (`bool`). If `perturbation_cosine_drift > 0.12` OR `hidden_prompt_detections > 0` OR `c2pa_tamper_detected == true`, Shield MUST emit `gate_status = "GATED_BLOCKED"`, `claims_allowed = false`, and exact `quarantine_bboxes` (`[x1, y1, x2, y2]`). High OCR readability or benign classification score can NEVER override a detection. |
| **3. OpenAPI & Evidence Bundle Contract Draft** | **Endpoint:** `POST /v1/shield/inspect` (request: `{asset_sha256, policy_profile: "strict"|"standard", check_c2pa: true}`; response: `{verdict: "CLEAN"|"QUARANTINED", perturbation_cosine_drift, hidden_prompt_detections, quarantine_bboxes[], evidence_bundle}`). **Evidence Bundle extension:** `product: "shield"` (upon Wave 6+ schema bump), `fundamental_limit: "boundary_constraint"`, `metrics: {perturbation_cosine_drift, hidden_prompt_detections, c2pa_tamper_detected}`, `quarantine_bboxes`. Future golden fixture path: `specs/fixtures/shield_prompt_injection_quarantine.json`. |
| **4. `MockVisionWorker` Before GPU Adapter** | Reuses `perception` + `vlm` worker pools under `SIGHTLINE_WORKER_MODE=mock` using deterministic frequency-delta & regex/OCR fixture checks on CPU (zero GPU) before wiring production adversarial detectors (`JPEG-smoothing + DINOv2 cosine diff` + `PaddleOCR`/VLM guard). |
| **5. Reuse `@mehtama1234/signal-desk-ui` + `./vision`** | Composes existing `<CoordEvidenceCanvas />` (highlighting `quarantine_bboxes` with `BLOCKED: INJECTION DETECTED` badges) + `<ProvenanceDrawer />` (C2PA tamper receipt + 5-Rung Why-Ladder) inside `@layer sd.components` using `var(--sd-*)` tokens. Zero new base primitives required. |

---

## Product 7 — Sightline Atlas (Earth Observation & Scientific Instrument Discovery)

### 5-Rung Why-Ladder
1. **`what_changed`:** Unifies multi-temporal satellite imagery (SAR + multispectral optical bands) and scientific instrument scans (electron/fluorescence microscopy, spectral cubes) under one calibrated change-detection pipeline with radiometric alignment and physical-unit error bounds.
2. **`why_it_helps`:** Standard RGB vision models treat cloud cover, radar speckle, and microscope illumination drift as real physical changes; aligning sensor physics channels and requiring multi-band cross-confirmation isolates genuine physical change (deforestation, flood extent, crystal defects) from sensor noise.
3. **`why_that_matters` + `fundamental_limit`:** **`sample_support`** and **`boundary_constraint`** — Labeled ground truth is scarce across global biomes and specialized lab instruments, and non-RGB sensors obey distinct electromagnetic/acoustic physics that RGB pretraining ignores.
4. **`simple_picture`:** Like comparing two X-rays taken on different hospital machines: before a doctor measures whether a shadow grew, you first calibrate both machines' brightness scales and verify the change appears from two angles so a bulb flicker is never mistaken for a tumor.
5. **`disproof_test`:** Evaluate Sightline Atlas on paired seasonal cloud/speckle shifts with zero ground change; if radiometric calibration residual exceeds `3.0%` or SAR-optical cross-band agreement drops below `0.80` while emitting `gate_status = "PASS"`, the Atlas gate has failed.

### `specs/EXTENSION-GUIDE.md` 5-Step Checklist Compliance

| Step | Concrete Specification for **Sightline Atlas (`atlas`)** |
|---|---|
| **1. Pin Research Evidence First** | `emerging-sub-05` (*"Making sense of the whole Earth from above"*, 89 papers, **11.1% lab share**, **44.9% open code**) + `emerging-sub-04` (*"Turning scientific instruments into vision problems"*, 40 papers, **9.1% lab share**, 25.0% code) from `subtheme_intelligence.json` (`sha256: 04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`); `lab07_learning_scarce_data_efficiency` (TTA `81.3% → 98.7%`) and `lab08_frontier_sensors_trust` (`sha256: 550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`). Fundamental limit: `sample_support` + `boundary_constraint`. |
| **2. Define Non-Compensatory Gate** | **Proposed Invariant 8 (Atlas Calibration Gate):** Every Earth-observation or scientific-instrument change map reports `radiometric_calibration_error_pct`, `cross_band_agreement_score` (`0..1`), and `geo_or_scale_registration_px`. If `radiometric_calibration_error_pct > 3.0` OR `cross_band_agreement_score < 0.80` OR `geo_or_scale_registration_px > 2.0`, Atlas MUST flag `gate_status = "CALIBRATION_REQUIRED"` or `"GATED_BLOCKED"` and set `claims_allowed = false`. |
| **3. OpenAPI & Evidence Bundle Contract Draft** | **Endpoint:** `POST /v1/atlas/analyze-change` (request: `{baseline_asset_sha256, target_asset_sha256, modality: "multispectral_earth"|"sar_backscatter"|"scientific_microscopy", bands: string[]}`; response: `{change_polygons[], radiometric_calibration_error_pct, cross_band_agreement_score, geo_or_scale_registration_px, evidence_bundle}`). **Evidence Bundle extension:** `product: "atlas"` (upon Wave 6+ schema bump), `fundamental_limit: "sample_support"`, `metrics: {radiometric_calibration_error_pct, cross_band_agreement_score, geo_or_scale_registration_px}`. Future golden fixture path: `specs/fixtures/atlas_sar_optical_change_detection.json`. |
| **4. `MockVisionWorker` Before GPU Adapter** | Extends `edge_tta` + `perception` pools under `SIGHTLINE_WORKER_MODE=mock` with deterministic multi-band radiometric alignment and polygon change-mask fixtures on CPU (zero GPU) before wiring `Prithvi`/`Clay` (Earth observation) and `MedGemma`/`UNI` (scientific microscopy) GPU adapters. |
| **5. Reuse `@mehtama1234/signal-desk-ui` + `./vision`** | Composes existing `<SensorSpectrumViewer />` (multi-band SAR/NIR/SWIR/microscopy channel mixer + calibration drift gauge) + `<CoordEvidenceCanvas />` (change-polygon coordinate overlay) + `<ProvenanceDrawer />` inside `@layer sd.components` using `var(--sd-*)` tokens. |
