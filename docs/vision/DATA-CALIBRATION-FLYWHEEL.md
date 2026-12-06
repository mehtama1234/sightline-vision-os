# Sightline Vision OS — Cross-Product Visual Data & Calibration Flywheel

> **Implementation status (2026-12-05):** Tenant-scoped consent grant/revoke, immutable lineage-only dataset revisions, and consent/dataset backup-restore coverage are implemented. Redaction, DP descriptor extraction, materialized training examples, versioned model evaluation/promotion, and unlearning are **not implemented**. `FlywheelOrchestrator` still writes evidence-chain bundles and provenance-only `flywheel_links`; those links do not add artifacts to any calibration or training dataset. No training export or model update path is enabled.

> **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`, `inspection_scope: complete_source_read`)
> - `analysis/ecosystem/trends_radar.json` (`source_sha256`: `c74950fb0ed410385a16723e417f36b343436114a7801877ba4153ead8eddb74`)
> - `analysis/ecosystem/subtheme_intelligence.json` (`source_sha256`: `04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`)
> - `data/exports/lab-verification-results.json` (`source_sha256`: `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)
> **Architecture Decision:** [`specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md`](../../specs/ADRs/ADR-004-flywheel-security-cost-and-extensions.md)
> **Review Lock:** `review_status: "draft_awaiting_meaning_review"`, `claims_allowed: false` (until verified by deterministic gates or human Meaning Review)

---

## 1. Plain-Language First-Principles Thesis (5-Rung Why-Ladder)

| Rung | Cross-Product Visual Calibration Flywheel |
|---|---|
| **1. `what_changed`** | The target design routes **tenant-redacted, SHA-256-pinned geometric priors and failure descriptors** across products: **Spatial 3DGS worlds → Reflex sim rollouts** and **Verify swap-test hard negatives → Edge domain-shift detectors**. This transfer path is not currently implemented. |
| **2. `why_it_helps`** | Every failed swap test or metric-calibrated 3D scan exposes the exact visual boundary where a model's prior diverges from physical reality; feeding those exact failure coordinates and metric meshes into downstream simulation and drift detectors eliminates blind spots before physical robots move or edge sensors encounter uncalibrated shifts. |
| **3. `why_that_matters` + `fundamental_limit`** | **`sample_support`** and **`information`** — Static training sets never cover every warehouse layout, lighting shift, or misleading chart crop. Continuous closed-loop calibration replaces guesswork with measured physical geometry and real failure distributions (`lab02`: 46.8× depth MAE cut from 2.338 m to 0.05 m; `lab04`: hallucination cut from 28.4% to 0.4%; `lab07`: TTA lifted shifted-domain accuracy from 81.3% to 98.7%). |
| **4. `simple_picture`** | Think of a pilot training center where every near-miss recorded by radar automatically updates the flight simulator's weather scenarios and recalibrates cockpit instruments—using anonymous flight coordinates rather than passenger names or photos. |
| **5. `disproof_test`** | If injecting redacted Verify hard-negative descriptors into Edge drift detectors fails to lower false-pass rates on shifted-domain test sets (`perceive-sub-03`, 3.2% lab share), OR if any cross-tenant pixel/PII bytes appear in a shared flywheel artifact, the flywheel link MUST be halted immediately (`GATED_BLOCKED`). |

---

## 2. Closed-Loop Topology Across All 5 Products

```mermaid
flowchart LR
  SP["Product 1: Spatial\n(VGGT + gsplat + SAM 2)"]
  RX["Product 4: Reflex\n(NuRec/Cosmos Sim + 50 Hz VLA)"]
  VF["Product 3: Verify\n(Coord-Pinned VLM + Swap Gate)"]
  ED["Product 5: Edge\n(Online TTA + INT4 NPU)"]
  ST["Product 2: Studio\n(4-Step Flow + Layout Control)"]
  REDACT["Tenant Redaction & SHA-256\nProvenance Firewall\n(Zero Raw Pixel Leakage)"]

  SP -->|"1. Metric-Certified .splat +\nCollision Hulls (Inv. 4 PASS)"| REDACT
  REDACT -->|"1b. Geometry-Only Sim Pack"| RX
  VF -->|"2. Swap-Test Hard Negatives\n(swap_test_pass=false descriptors)"| REDACT
  REDACT -->|"2b. Anonymized Shift Embeddings\n(DINOv2/SigLIP2 1024-d)"| ED
  RX -->|"3. SAFE_HOLD Corner-Case\nTrajectory Logs"| REDACT
  REDACT -->|"3b. Synthetic Stress Prompts"| ST
  ST -->|"4. C2PA-Signed Synthetic\nCounterfactual Crops"| VF
```

---

## 3. Loop 1 — Spatial 3DGS Reconstructions → Reflex Sim Rollouts

### 3.1 Contract & Admission Gate (Invariant 1 + Invariant 4)
Only **Spatial** reconstructions that pass **Invariant 4** (`gate_status == "PASS"`, `reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`) are eligible to enter the Reflex simulation flywheel. Uncalibrated or `CALIBRATION_REQUIRED` scenes are strictly blocked so Reflex never trains or stress-tests against warped room geometry.

### 3.2 Data Transformation & Tenant Isolation
1. **Input Artifact:** Spatial Evidence Bundle (`bundle_sha256`), metric `.splat` geometry, and SAM 2 semantic segment centroids (`segments[]`).
2. **Tenant Redaction Pass (Mandatory before cross-tenant or sim-pool export):**
   - Strip all readable text, human faces, license plates, and proprietary logos from splat spherical harmonics (replacing texture channels on flagged segments with neutral Lambertian albedo while preserving exact 3D metric geometry and collision bounding volumes).
   - Drop raw camera RGB frames (`media_assets.storage_uri` never leaves the tenant's isolated prefix).
   - Emit a new derived `sim_scene_sha256` pinned to the parent `spatial_bundle_sha256` via a one-way tenant-salted lineage token (auditable by the originating tenant, non-invertible by any other tenant).
3. **Reflex Consumption (`world_sim` pool):**
   - `NuRec`/`Cosmos` rollout workers ingest the geometry-only 3DGS scene + collision envelopes and run counterfactual lighting/occlusion stress tests.
   - Any rollout where `system1_latency_ms > 20.0`, `system2_latency_ms > 200.0`, or `kinematic_bounds_ok == false` records a `SAFE_HOLD` corner-case receipt (Invariant 3).

---

## 4. Loop 2 — Verify Swap-Test Hard Negatives → Edge Domain-Shift Detectors

### 4.1 Why Swap-Test Failures Are High-Signal Drift Anchors
In **Sightline Verify**, every claim whose counterfactual image swap fails (`swap_test_pass == false`, forcing `claims_allowed == false` per Invariant 2) pinpoints an input region where visual evidence was ambiguous, low-contrast, occluded, or dominated by language priors. Across CVPR 2026, domain-shift perception (`perceive-sub-03`, 66 papers, **3.2% industrial lab share**) is heavily academia-led, making real-world failure distributions a primary platform moat.

### 4.2 Zero-Leakage Hard-Negative Distillation Protocol
Raw tenant documents, medical slides, or factory frames MUST NEVER leave the tenant boundary. Instead, Verify extracts **irreversible statistical descriptors**:

| Exported Field | Type / Constraint | Privacy Guarantee |
|---|---|---|
| `descriptor_sha256` | `^[a-f0-9]{64}$` | Content-addressed hash of the redacted descriptor record |
| `parent_lineage_hmac` | `HMAC-SHA256(tenant_kms_key, run_id)` | Auditable by originating tenant only; zero cross-tenant correlation |
| `modality` | `image \| document \| chart \| gui \| pathology_wsi \| sar` | Coarse modality tag |
| `feature_centroid_delta` | Quantized 1024-d `DINOv2`/`SigLIP2` residual vector + Gaussian DP noise (`epsilon <= 2.0`, `delta <= 1e-6`) | Non-invertible embedding shift; cannot reconstruct source pixels or text |
| `swap_confidence_gap` | `float` in `[0.0, 1.0]` | Scalar gap between original and counterfactual crop confidence |
| `bbox_area_ratio` | `float` in `(0.0, 1.0]` | Relative spatial scale of the ambiguous target (no raw coordinates or text) |
| `opt_in_tier` | `tenant_private_only \| federated_dp_aggregate` | Default is `tenant_private_only`; cross-tenant aggregation requires explicit opt-in |

### 4.3 Edge Consumption (`edge_tta` pool)
- **Sightline Edge** uses these anonymized shift distributions to tighten `tta_drift_score` warning thresholds and calibrate entropy-collapse rollback triggers (`tta_rollback_triggered`, Invariant 5) before a field device encounters the same visual ambiguity offline.
- **Unlearning & Revocation (`emerging-sub-08`, 38 papers, 24.0% lab share):** If a tenant revokes consent or requests deletion, all flywheel descriptors tagged with that tenant's `parent_lineage_hmac` are purged from the calibration index and a verifiable unlearning audit receipt is appended to the tenant's provenance log.

---

## 5. Flywheel Governance Rules (Non-Negotiable)

1. **Invariant 1 Pinning:** Every future dataset record must carry `source_bundle_sha256`, `review_receipt_sha256`, `parent_lineage`, `redaction_policy_version`, and `artifact_sha256`. Unpinned records must be rejected at ingestion (`422`).
2. **Human Review and Lineage Admission:** Only an authenticated `approve` receipt for the exact source bundle may be admitted. Recompute the bundle and receipt digests, follow every parent to a valid root, and require all relevant upstream gates to pass. Rejected, revised, draft, missing-parent, cyclic, or digest-invalid evidence is never eligible.
3. **Consent and Tenant Policy:** Require a trusted, revocable consent/policy record bound to tenant, purpose, source digest, retention tier, and policy version. Default to tenant-private use; cross-tenant aggregation requires explicit separately recorded opt-in. A client-supplied boolean is not proof of consent.
4. **Versioned and Reversible Learning:** Each admission records dataset ID/version, parent dataset version, model/asset target, evaluation suite/version and result, consent/policy state, admission/revocation timestamps, and rollback target. Revocation must prevent future reads and produce a verifiable removal receipt from every derived dataset version.
5. **No Silent Gate Relaxation:** Dataset updates MUST NEVER loosen any threshold in `AGENTS.md` (`reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`, `system1_latency_ms <= 20.0`, `system2_latency_ms <= 200.0`, `accuracy_delta_pct <= 2.0`). New model/asset versions must pass every existing independent gate before rollout.
6. **Zero-GPU Offline Verification:** Every future redaction and admission rule MUST run deterministically on CPU in `MockVisionWorker` mode (Invariant 6).

**Current fail-closed boundary:** `POST /v1/learning/consents` records a separately authorized tenant grant/revoke chain; `POST/GET /v1/learning/datasets/{dataset_id}/revisions` admits and reads immutable lineage manifests after checking active consent and current approved review lineage. Manifests bind a consent event, Evidence Bundle, claim, review receipt, use scope, policy revision, tenant, actor, and parent revision digest. They contain no feature descriptor or training example payload. The authenticated recovery drill preserves consent and dataset tips in coordinated local snapshots. No source image, text, descriptor, or training payload is exported; no model is trained, evaluated, or activated. `flywheel_links` remain provenance-only and must not be interpreted as consent or dataset eligibility. The target DP descriptor pipeline, versioned hard-threshold evaluation, promotion/rollback, and verifiable unlearning are future work.
