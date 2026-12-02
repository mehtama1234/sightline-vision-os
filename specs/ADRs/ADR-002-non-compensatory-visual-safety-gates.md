# ADR-002: Non-Compensatory Visual Safety, Grounding & Calibration Gates

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Across 4,073 CVPR 2026 papers, high average benchmark accuracy routinely hides catastrophic failure modes: VLM language-prior hallucinations (28.4% baseline in `lab04`), 400 ms control-loop overshoot (`lab06`), uncalibrated 3D scale drift (`lab02`), and online TTA entropy collapse (`lab07`).

## Decision
Every Sightline product enforces **non-compensatory gates**—a high aggregate score never overrides a hard invariant violation:
- **Verify (Invariant 2):** Missing `[x1, y1, x2, y2]` or `swap_test_pass == false` forces `claims_allowed = false`.
- **Reflex (Invariant 3):** `system1_latency_ms > 20.0` or `system2_latency_ms > 200.0` or `kinematic_bounds_ok == false` forces `safety_state = "SAFE_HOLD"`.
- **Spatial (Invariant 4):** `reprojection_error_px > 2.5` or `metric_scale_variance_pct > 5.0` blocks metric certification (`CALIBRATION_REQUIRED`).
- **Edge (Invariant 5):** `accuracy_delta_pct > 2.0` or TTA entropy collapse blocks deployment (`GATED_BLOCKED`).

## Consequences
Slightly higher rejection rate on ambiguous inputs, completely eliminating silent hallucinations, metric lies, and delayed robot crashes.
