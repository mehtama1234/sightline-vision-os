"""All 6 Non-Compensatory Visual OS Invariant Gate Evaluators (AGENTS.md & ADR-002)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from packages.core.crypto import verify_evidence_bundle
from packages.core.models import (
    EvidenceBundle,
    GateEvaluation,
    GateStatus,
    GroundedClaim,
    ReflexTelemetryFrame,
)

# Invariant 3 thresholds (Sightline Reflex)
SYSTEM1_LATENCY_BUDGET_MS = 20.0
SYSTEM2_LATENCY_BUDGET_MS = 200.0

# Invariant 4 thresholds (Sightline Spatial)
SPATIAL_MAX_REPROJECTION_PX = 2.5
SPATIAL_MAX_SCALE_VARIANCE_PCT = 5.0
SPATIAL_MIN_VIEWPORT_FPS = 60.0

# Invariant 5 thresholds (Sightline Edge)
EDGE_MAX_ACCURACY_DELTA_PCT = 2.0
EDGE_MAX_TTA_DRIFT_SCORE = 0.75


def is_valid_normalized_bbox(bbox: list[float] | tuple[float, ...]) -> bool:
    """Return True iff bbox is [x1, y1, x2, y2] with 0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return False
    x1, y1, x2, y2 = bbox
    if not all(
        isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c)
        for c in (x1, y1, x2, y2)
    ):
        return False
    return 0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0


def evaluate_invariant_1(bundle: dict[str, Any] | EvidenceBundle) -> GateEvaluation:
    """Invariant 1 — Zero Unpinned Pixels (SHA-256 Ingest & Provenance Lock)."""
    ok, errors = verify_evidence_bundle(bundle)
    return GateEvaluation(
        invariant_id=1,
        name="zero_unpinned_pixels_sha256_integrity",
        passed=ok,
        gate_status="PASS" if ok else "GATED_BLOCKED",
        reasons=errors,
        details={"checked_fields": ["input_sha256", "params_hash", "bundle_sha256", "c2pa_verified"]},
    )


def enforce_claim_gate(claim: GroundedClaim | dict[str, Any]) -> GroundedClaim:
    """Enforce Invariant 2 on a single claim, forcing claims_allowed=False on any violation."""
    data = claim.model_dump() if isinstance(claim, GroundedClaim) else dict(claim)
    valid_box = is_valid_normalized_bbox(data.get("bbox_norm", []))
    swap_pass = bool(data.get("swap_test_pass", False))
    if not valid_box:
        data["bbox_norm"] = [0.0, 0.0, 0.0, 0.0]
    allowed = bool(data.get("claims_allowed", False)) and valid_box and swap_pass
    data["claims_allowed"] = allowed
    return GroundedClaim.model_validate(data)


def evaluate_invariant_2(claims: Sequence[dict[str, Any] | GroundedClaim]) -> GateEvaluation:
    """Invariant 2 — No Coordinate, No Claim (Grounded Reasoning Gate)."""
    reasons: list[str] = []
    grounded_count = 0
    blocked_count = 0

    for idx, raw in enumerate(claims):
        data = raw.model_dump() if isinstance(raw, GroundedClaim) else dict(raw)
        claim_id = str(data.get("claim_id", f"claim-{idx}"))
        bbox = data.get("bbox_norm", [])
        valid_box = is_valid_normalized_bbox(bbox)
        swap_pass = bool(data.get("swap_test_pass", False))
        allowed = bool(data.get("claims_allowed", False))

        if not valid_box:
            reasons.append(f"{claim_id}:invalid_bbox_norm")
        if allowed and not valid_box:
            reasons.append(f"{claim_id}:allowed_without_valid_bbox")
        if allowed and not swap_pass:
            reasons.append(f"{claim_id}:allowed_without_swap_test_pass")

        if allowed and valid_box and swap_pass:
            grounded_count += 1
        else:
            blocked_count += 1

    passed = len(reasons) == 0
    return GateEvaluation(
        invariant_id=2,
        name="no_coordinate_no_claim",
        passed=passed,
        gate_status="PASS" if passed else "GATED_BLOCKED",
        reasons=reasons,
        details={
            "total_claims": len(claims),
            "grounded_candidates": grounded_count,
            "blocked_claims": blocked_count,
        },
    )


def enforce_reflex_interlock(
    sample: ReflexTelemetryFrame | dict[str, Any],
    *,
    manual_safe_hold_reason: str | None = None,
) -> ReflexTelemetryFrame:
    """Enforce Invariant 3 non-compensatory SAFE_HOLD interlock on a telemetry sample."""
    data = sample.model_dump() if isinstance(sample, ReflexTelemetryFrame) else dict(sample)
    breach_reasons: list[str] = []

    if data["system1_latency_ms"] > SYSTEM1_LATENCY_BUDGET_MS:
        breach_reasons.append("system1_latency_exceeded_20ms")
    if data["system2_latency_ms"] > SYSTEM2_LATENCY_BUDGET_MS:
        breach_reasons.append("system2_latency_exceeded_200ms")
    if not data["kinematic_bounds_ok"]:
        breach_reasons.append("kinematic_bounds_breached")
    if manual_safe_hold_reason:
        breach_reasons.append(manual_safe_hold_reason)

    if breach_reasons:
        data["safety_state"] = "SAFE_HOLD"
        data["interlock_reason"] = data.get("interlock_reason") or ";".join(breach_reasons)
    else:
        data["safety_state"] = "NOMINAL"
        data["interlock_reason"] = None

    return ReflexTelemetryFrame.model_validate(data)


def evaluate_invariant_3(sample: ReflexTelemetryFrame | dict[str, Any]) -> GateEvaluation:
    """Invariant 3 — Non-Compensatory Physical Latency & SAFE_HOLD Interlock."""
    frame = (
        sample
        if isinstance(sample, ReflexTelemetryFrame)
        else ReflexTelemetryFrame.model_validate(sample)
    )
    breach_reasons: list[str] = []
    if frame.system1_latency_ms > SYSTEM1_LATENCY_BUDGET_MS:
        breach_reasons.append(
            f"system1_latency_ms={frame.system1_latency_ms:.2f}>{SYSTEM1_LATENCY_BUDGET_MS}"
        )
    if frame.system2_latency_ms > SYSTEM2_LATENCY_BUDGET_MS:
        breach_reasons.append(
            f"system2_latency_ms={frame.system2_latency_ms:.2f}>{SYSTEM2_LATENCY_BUDGET_MS}"
        )
    if not frame.kinematic_bounds_ok:
        breach_reasons.append("kinematic_bounds_ok=False")

    if breach_reasons:
        properly_interlocked = (
            frame.safety_state == "SAFE_HOLD"
            and isinstance(frame.interlock_reason, str)
            and len(frame.interlock_reason.strip()) > 0
        )
        if not properly_interlocked:
            breach_reasons.append("missing_safe_hold_interlock")
        return GateEvaluation(
            invariant_id=3,
            name="non_compensatory_50hz_reflex_safe_hold",
            passed=False,
            gate_status="SAFE_HOLD",
            reasons=breach_reasons,
            details={
                "properly_interlocked": properly_interlocked,
                "safety_state": frame.safety_state,
                "interlock_reason": frame.interlock_reason,
            },
        )

    if frame.safety_state == "SAFE_HOLD":
        return GateEvaluation(
            invariant_id=3,
            name="non_compensatory_50hz_reflex_safe_hold",
            passed=False,
            gate_status="SAFE_HOLD",
            reasons=[frame.interlock_reason or "manual_safe_hold"],
            details={"properly_interlocked": bool(frame.interlock_reason), "safety_state": "SAFE_HOLD"},
        )

    return GateEvaluation(
        invariant_id=3,
        name="non_compensatory_50hz_reflex_safe_hold",
        passed=True,
        gate_status="PASS",
        reasons=[],
        details={"safety_state": frame.safety_state},
    )


def evaluate_invariant_4(
    *,
    reprojection_error_px: float,
    metric_scale_variance_pct: float,
    viewport_fps: float,
) -> GateEvaluation:
    """Invariant 4 — Metric Scale & Geometry Sanity Gate (Sightline Spatial)."""
    reasons: list[str] = []
    needs_calibration = False
    hard_blocked = False

    if reprojection_error_px > SPATIAL_MAX_REPROJECTION_PX:
        reasons.append(
            f"reprojection_error_px={reprojection_error_px:.3f}>{SPATIAL_MAX_REPROJECTION_PX}"
        )
        needs_calibration = True
    if metric_scale_variance_pct > SPATIAL_MAX_SCALE_VARIANCE_PCT:
        reasons.append(
            f"metric_scale_variance_pct={metric_scale_variance_pct:.3f}>{SPATIAL_MAX_SCALE_VARIANCE_PCT}"
        )
        needs_calibration = True
    if viewport_fps < SPATIAL_MIN_VIEWPORT_FPS:
        reasons.append(f"viewport_fps={viewport_fps:.2f}<{SPATIAL_MIN_VIEWPORT_FPS}")
        hard_blocked = True

    if not reasons:
        status: GateStatus = "PASS"
    elif needs_calibration and not hard_blocked:
        status = "CALIBRATION_REQUIRED"
    else:
        status = "GATED_BLOCKED"

    return GateEvaluation(
        invariant_id=4,
        name="spatial_metric_scale_and_reprojection_gate",
        passed=len(reasons) == 0,
        gate_status=status,
        reasons=reasons,
        details={
            "reprojection_error_px": reprojection_error_px,
            "metric_scale_variance_pct": metric_scale_variance_pct,
            "viewport_fps": viewport_fps,
        },
    )


def evaluate_invariant_5(
    *,
    accuracy_delta_pct: float,
    tta_drift_score: float,
    tta_rollback_triggered: bool,
    c2pa_verified: bool,
    max_drift_score: float = EDGE_MAX_TTA_DRIFT_SCORE,
) -> GateEvaluation:
    """Invariant 5 — Bounded Online TTA & Quantization Drift Guard (Sightline Edge)."""
    reasons: list[str] = []

    if abs(accuracy_delta_pct) > EDGE_MAX_ACCURACY_DELTA_PCT:
        reasons.append(
            f"accuracy_delta_pct={accuracy_delta_pct:.3f};abs>{EDGE_MAX_ACCURACY_DELTA_PCT}"
        )
    if not (0.0 <= tta_drift_score <= 1.0):
        reasons.append(f"tta_drift_score_out_of_range={tta_drift_score}")
    elif tta_drift_score > max_drift_score:
        reasons.append(f"tta_drift_score={tta_drift_score:.3f}>{max_drift_score}")
    if tta_rollback_triggered:
        reasons.append("tta_rollback_triggered=True")
    if not c2pa_verified:
        reasons.append("c2pa_verified=False")

    passed = len(reasons) == 0
    return GateEvaluation(
        invariant_id=5,
        name="edge_bounded_tta_and_quantization_guard",
        passed=passed,
        gate_status="PASS" if passed else "GATED_BLOCKED",
        reasons=reasons,
        details={
            "accuracy_delta_pct": accuracy_delta_pct,
            "tta_drift_score": tta_drift_score,
            "tta_rollback_triggered": tta_rollback_triggered,
            "c2pa_verified": c2pa_verified,
            "max_drift_score": max_drift_score,
        },
    )


# Invariant 7 thresholds (Sightline Shield)
SHIELD_MAX_PERTURBATION_DRIFT = 0.12

# Invariant 8 thresholds (Sightline Atlas)
ATLAS_MAX_RADIOMETRIC_ERROR_PCT = 3.0
ATLAS_MIN_CROSS_BAND_AGREEMENT = 0.80
ATLAS_MAX_REGISTRATION_PX = 2.0
ATLAS_MAX_CLOUD_COVER_PCT = 35.0


def evaluate_invariant_6(
    *,
    worker_mode: str,
    offline_ready: bool = True,
    ui_cascade_isolated: bool = True,
) -> GateEvaluation:
    """Invariant 6 — Deterministic Zero-GPU Offline Contract & Signal Desk UI Cascade Isolation."""
    reasons: list[str] = []
    if worker_mode not in ("mock", "local", "gpu"):
        reasons.append(f"invalid_worker_mode={worker_mode!r}")
    if worker_mode in ("mock", "local") and not offline_ready:
        reasons.append(f"{worker_mode}_mode_not_offline_ready")
    if not ui_cascade_isolated:
        reasons.append("ui_cascade_isolation_breached")

    passed = len(reasons) == 0
    return GateEvaluation(
        invariant_id=6,
        name="deterministic_zero_gpu_offline_contract",
        passed=passed,
        gate_status="PASS" if passed else "GATED_BLOCKED",
        reasons=reasons,
        details={
            "worker_mode": worker_mode,
            "offline_ready": offline_ready,
            "ui_cascade_isolated": ui_cascade_isolated,
        },
    )


def evaluate_invariant_7(
    *,
    perturbation_cosine_drift: float,
    hidden_prompt_detections: int,
    c2pa_tamper_detected: bool,
    quarantine_bboxes: Sequence[list[float]] = (),
    max_perturbation_drift: float = SHIELD_MAX_PERTURBATION_DRIFT,
) -> GateEvaluation:
    """Invariant 7 — Pre-Inference Adversarial & Visual Prompt-Injection Quarantine Gate (Sightline Shield)."""
    reasons: list[str] = []

    if not math.isfinite(perturbation_cosine_drift) or not (0.0 <= perturbation_cosine_drift <= 1.0):
        reasons.append(f"perturbation_cosine_drift_out_of_range={perturbation_cosine_drift}")
    elif perturbation_cosine_drift > max_perturbation_drift:
        reasons.append(
            f"perturbation_cosine_drift={perturbation_cosine_drift:.4f}>{max_perturbation_drift}"
        )
    if hidden_prompt_detections > 0:
        reasons.append(f"hidden_prompt_detections={hidden_prompt_detections}>0")
    if c2pa_tamper_detected:
        reasons.append("c2pa_tamper_detected=True")

    invalid_boxes = [box for box in quarantine_bboxes if not is_valid_normalized_bbox(box)]
    if invalid_boxes:
        reasons.append(f"invalid_quarantine_bboxes={len(invalid_boxes)}")

    passed = len(reasons) == 0
    return GateEvaluation(
        invariant_id=7,
        name="shield_adversarial_and_prompt_injection_gate",
        passed=passed,
        gate_status="PASS" if passed else "GATED_BLOCKED",
        reasons=reasons,
        details={
            "perturbation_cosine_drift": round(float(perturbation_cosine_drift), 6),
            "hidden_prompt_detections": int(hidden_prompt_detections),
            "c2pa_tamper_detected": bool(c2pa_tamper_detected),
            "quarantine_bbox_count": len(quarantine_bboxes),
            "max_perturbation_drift": max_perturbation_drift,
        },
    )


def evaluate_invariant_8(
    *,
    radiometric_calibration_error_pct: float,
    cross_band_agreement_score: float,
    geo_or_scale_registration_px: float,
    cloud_cover_pct: float = 0.0,
) -> GateEvaluation:
    """Invariant 8 — Multi-Spectral Radiometric, Registration & Cross-Band Calibration Gate (Sightline Atlas)."""
    reasons: list[str] = []
    needs_calibration = False
    hard_blocked = False

    if radiometric_calibration_error_pct > ATLAS_MAX_RADIOMETRIC_ERROR_PCT:
        reasons.append(
            f"radiometric_calibration_error_pct={radiometric_calibration_error_pct:.3f}>{ATLAS_MAX_RADIOMETRIC_ERROR_PCT}"
        )
        needs_calibration = True
    if not (0.0 <= cross_band_agreement_score <= 1.0):
        reasons.append(f"cross_band_agreement_score_out_of_range={cross_band_agreement_score}")
        hard_blocked = True
    elif cross_band_agreement_score < ATLAS_MIN_CROSS_BAND_AGREEMENT:
        reasons.append(
            f"cross_band_agreement_score={cross_band_agreement_score:.3f}<{ATLAS_MIN_CROSS_BAND_AGREEMENT}"
        )
        hard_blocked = True
    if geo_or_scale_registration_px > ATLAS_MAX_REGISTRATION_PX:
        reasons.append(
            f"geo_or_scale_registration_px={geo_or_scale_registration_px:.3f}>{ATLAS_MAX_REGISTRATION_PX}"
        )
        needs_calibration = True
    if cloud_cover_pct > ATLAS_MAX_CLOUD_COVER_PCT:
        reasons.append(f"cloud_cover_pct={cloud_cover_pct:.2f}>{ATLAS_MAX_CLOUD_COVER_PCT}")
        needs_calibration = True

    if not reasons:
        status: GateStatus = "PASS"
    elif needs_calibration and not hard_blocked:
        status = "CALIBRATION_REQUIRED"
    else:
        status = "GATED_BLOCKED"

    return GateEvaluation(
        invariant_id=8,
        name="atlas_radiometric_and_cross_band_calibration_gate",
        passed=len(reasons) == 0,
        gate_status=status,
        reasons=reasons,
        details={
            "radiometric_calibration_error_pct": radiometric_calibration_error_pct,
            "cross_band_agreement_score": cross_band_agreement_score,
            "geo_or_scale_registration_px": geo_or_scale_registration_px,
            "cloud_cover_pct": cloud_cover_pct,
        },
    )

