# ADR-004: Cross-Product Calibration Flywheel, Multi-Tenant Security, Cost Governor & Product Extensions 6–7

- **Status:** Accepted
- **Date:** 2026-12-02
- **Implementation status:** Accepted as architecture direction; the decisions below are not proof of deployed controls. See [`UNIFIED-FLEET-NORTH-STAR.md`](../../docs/vision/UNIFIED-FLEET-NORTH-STAR.md) and [`PLATFORM-THREAT-MODEL.md`](../../docs/vision/PLATFORM-THREAT-MODEL.md) for current implementation evidence and open gates.
- **Pinned Research Upstream:** `mehtama1234/cv-conference-analysis` (commit `8e5fe24`; `trends_radar.json` SHA-256 `c74950fb0ed410385a16723e417f36b343436114a7801877ba4153ead8eddb74`, `subtheme_intelligence.json` SHA-256 `04e8c36da2d380d01477af573403b9dbc9aec335436109eed499626b3e015902`, `lab-verification-results.json` SHA-256 `550e2884475d53d06a5a436b5db1d636b96c4985f2a178f88ed98c95feeac286`)

## Context
Before implementing Waves 0–5 application code, four operational and strategic gaps in the initial Sightline Vision OS specification needed concrete architectural decisions:
1. **Cross-Product Data Flywheel:** Spatial 3DGS reconstructions, Verify swap-test failures, Reflex `SAFE_HOLD` logs, and Edge drift events were isolated per product, leaving calibration value unused—yet naive cross-product data sharing risks leaking tenant media.
2. **Multi-Tenant Security & Failure Recovery:** Global `UNIQUE(sha256)` on `media_assets` creates a cross-tenant existence oracle; VLMs lack a pre-inference visual prompt-injection sanitizer (CVPR 2026 adversarial robustness = `0.0%` industrial lab share, `learning-sub-04`); and GPU pool saturation needed a fail-closed degradation policy.
3. **Unit Economics & Cost Governance:** Without explicit routing thresholds across 4-step rectified flow (`12.5×` fewer passes, `lab05`), Attention Surgery hybrid anchors (`15.47×` FLOP cut & `1.8 → 0.11 GB` memory cut at 7.5 s, `lab03`), INT4/FP4 quantization (`8.0×` smaller, `lab07`), and local NPU vs. cloud GPU pools, compute costs could spiral or tempt teams into bypassing safety gates.
4. **Platform Extensibility (Products 6 & 7) & Worker Pool Alignment:** Plane 3 needed alignment to all 6 worker pools (`perception`, `geometry`, `generation`, `vlm`, `world_sim`, `edge_tta`), and the next two academia-led CVPR 2026 white-space products needed formal specification per `specs/EXTENSION-GUIDE.md` without breaking the 5-product baseline acceptance lock in `specs/acceptance/test_invariants.py`.

## Decision
1. **Tenant-Safe Cross-Product Calibration Flywheel (`docs/vision/DATA-CALIBRATION-FLYWHEEL.md`):**
   - Only Invariant-4 `PASS` Spatial 3DGS scenes (`reprojection_error_px <= 2.5`, `metric_scale_variance_pct <= 5.0`) feed Reflex sim rollouts after stripping readable text/faces/logos and raw RGB frames.
   - Verify swap-test hard negatives (`swap_test_pass == false`) feed Edge domain-shift detectors solely as irreversible, DP-noised (`epsilon <= 2.0`) 1024-d residual descriptors—defaulting to `tenant_private_only` with opt-in federated aggregation and verifiable unlearning revocation.
2. **Multi-Tenant Isolation, Sanitizer & Fail-Closed Recovery (`docs/vision/SECURITY-AND-RECOVERY.md`):**
   - Enforce composite `UNIQUE (tenant_id, sha256)` + PostgreSQL Row-Level Security + per-tenant KMS-encrypted S3 prefixes, and key DAG retries/caches strictly by `(tenant_id, input_sha256, model_version, params_hash)`.
   - Insert a deterministic pre-VLM **Visual Prompt-Injection Sanitizer** in Plane 2; `SUSPECT_INJECTION` forces `gate_status = "GATED_BLOCKED"` and `claims_allowed = false`.
   - Enforce a 4-level circuit-breaker ladder on GPU saturation that degrades compute cleanly (4-step flow, `R=4` hybrid anchors, verified FP8/INT4) and fails closed (`SAFE_HOLD` / `503` / `GATED_BLOCKED`) rather than relaxing any invariant.
3. **Non-Compensatory GPU-Second Cost Governor (`docs/vision/UNIT-ECONOMICS-COST-GOVERNOR.md`):**
   - Enforce pre-flight `gpu_cost_usd` budgeting and deterministic Cloud GPU vs. Local NPU routing (`<= 20 ms` Reflex System-1 and air-gapped Edge workloads never cross a network boundary).
   - **Hard Rule:** Cost governance may NEVER skip Invariant 1 (SHA-256/C2PA), Invariant 2 (Coord+Swap), Invariant 3 (50 Hz `SAFE_HOLD`), Invariant 4 (Metric Scale), or Invariant 5 (TTA/Quantization Guard).
4. **Product Extensions 6 & 7 (`docs/vision/PRODUCT-EXTENSIONS-6-7.md`) & 6-Pool Plane 3 Alignment (`docs/vision/SYSTEM-DESIGN-BACKEND.md`):**
   - Align Plane 3 explicitly to all 6 worker pools (`perception`, `geometry`, `generation`, `vlm`, `world_sim`, `edge_tta`).
   - Specify **Product 6: Sightline Shield** (Adversarial & Visual Prompt-Injection Firewall; `learning-sub-04`, `0.0%` lab share) and **Product 7: Sightline Atlas** (Earth Observation & Scientific Instrument Discovery; `emerging-sub-05` `11.1%` lab / `44.9%` code & `emerging-sub-04` `9.1%` lab) following all 5 steps of `specs/EXTENSION-GUIDE.md`, keeping `specs/fixtures/` at the 5 golden baseline fixtures until Wave 6+ activation.

## Consequences
- All 6 Visual OS Invariants (`AGENTS.md`, `ADR-002`, `ADR-003`) remain strictly non-compensatory across flywheel, security, recovery, and cost-control paths.
- `pytest specs/acceptance/test_invariants.py -v` remains 100% passing (8/8 tests, 5 baseline golden fixtures preserved).
- Waves 0–5 builders receive unambiguous multi-tenant keying, 6-pool worker boundaries, and cost/security guardrails before writing runtime code.
