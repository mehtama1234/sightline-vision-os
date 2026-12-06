"""Unit tests for all 6 non-compensatory Visual OS Invariant Gate evaluators."""

from __future__ import annotations

from packages.core.crypto import build_evidence_bundle, compute_params_hash, sha256_bytes
from packages.core.invariants import (
    enforce_claim_gate,
    enforce_reflex_interlock,
    evaluate_invariant_1,
    evaluate_invariant_2,
    evaluate_invariant_3,
    evaluate_invariant_4,
    evaluate_invariant_5,
    evaluate_invariant_6,
    is_valid_normalized_bbox,
)


def test_invariant_1_passes_valid_bundle_and_blocks_tamper() -> None:
    bundle = build_evidence_bundle(
        {
            "run_id": "run-inv1-001",
            "product": "studio",
            "input_sha256": sha256_bytes(b"input"),
            "fundamental_limit": "waiting_or_movement",
            "model_id": "flux-4step",
            "params_hash": compute_params_hash({"steps": 4}),
            "c2pa_verified": True,
            "gate_status": "PASS",
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "05-generation-controllable-pixels",
                "subtheme": "rectified-flow-few-step",
                "lab_receipt": "labs/lab05_generation_controllable_pixels.py",
            },
        }
    )
    res_ok = evaluate_invariant_1(bundle)
    assert res_ok.passed is True
    assert res_ok.gate_status == "PASS"

    bad = bundle.model_dump(mode="json")
    bad["input_sha256"] = "short-invalid"
    res_bad = evaluate_invariant_1(bad)
    assert res_bad.passed is False
    assert res_bad.gate_status == "GATED_BLOCKED"
    assert "invalid_input_sha256" in res_bad.reasons


def test_invariant_2_no_coordinate_no_claim_and_swap_gate() -> None:
    assert is_valid_normalized_bbox([0.1, 0.2, 0.5, 0.8]) is True
    assert is_valid_normalized_bbox([0.5, 0.2, 0.5, 0.8]) is False  # x1 == x2
    assert is_valid_normalized_bbox([0.1, 0.9, 0.5, 0.8]) is False  # y1 > y2
    assert is_valid_normalized_bbox([-0.1, 0.2, 0.5, 0.8]) is False

    # Claim allowed without swap_test_pass MUST fail evaluation
    bad_claim = {
        "claim_id": "clm-bad",
        "claim_text": "Hallucinated footnote.",
        "bbox_norm": [0.1, 0.2, 0.4, 0.5],
        "confidence": 0.99,
        "swap_test_pass": False,
        "claims_allowed": True,
    }
    eval_bad = evaluate_invariant_2([bad_claim])
    assert eval_bad.passed is False
    assert eval_bad.gate_status == "GATED_BLOCKED"
    assert "clm-bad:allowed_without_swap_test_pass" in eval_bad.reasons

    # Enforcer forces claims_allowed=False when swap_test_pass=False
    enforced = enforce_claim_gate(bad_claim)
    assert enforced.claims_allowed is False
    eval_enforced = evaluate_invariant_2([enforced])
    assert eval_enforced.passed is True
    assert eval_enforced.details["grounded_candidates"] == 0
    assert "verified_claims" not in eval_enforced.details


def test_invariant_3_non_compensatory_50hz_safe_hold() -> None:
    # Exact boundary (20.0 ms / 200.0 ms / kinematic ok) -> NOMINAL PASS
    nominal = enforce_reflex_interlock(
        {
            "frame_seq": 0,
            "timestamp_ms": 0.0,
            "system1_latency_ms": 20.0,
            "system2_latency_ms": 200.0,
            "tracking_error_mm": 0.9,
            "safety_state": "NOMINAL",
            "kinematic_bounds_ok": True,
            "interlock_reason": None,
        }
    )
    assert nominal.safety_state == "NOMINAL"
    assert nominal.interlock_reason is None
    assert evaluate_invariant_3(nominal).passed is True

    # System-1 > 20.0 ms -> SAFE_HOLD
    breach_s1 = enforce_reflex_interlock(
        {
            **nominal.model_dump(),
            "system1_latency_ms": 20.01,
        }
    )
    assert breach_s1.safety_state == "SAFE_HOLD"
    assert breach_s1.interlock_reason == "system1_latency_exceeded_20ms"
    eval_s1 = evaluate_invariant_3(breach_s1)
    assert eval_s1.passed is False
    assert eval_s1.gate_status == "SAFE_HOLD"
    assert eval_s1.details["properly_interlocked"] is True

    # System-2 > 200.0 ms -> SAFE_HOLD
    breach_s2 = enforce_reflex_interlock(
        {
            **nominal.model_dump(),
            "system2_latency_ms": 200.01,
        }
    )
    assert breach_s2.safety_state == "SAFE_HOLD"
    assert breach_s2.interlock_reason == "system2_latency_exceeded_200ms"

    # Kinematic bounds breach -> SAFE_HOLD
    breach_kin = enforce_reflex_interlock(
        {
            **nominal.model_dump(),
            "kinematic_bounds_ok": False,
        }
    )
    assert breach_kin.safety_state == "SAFE_HOLD"
    assert breach_kin.interlock_reason == "kinematic_bounds_breached"

    # Uninterlocked breach detected as improperly interlocked
    uninterlocked = evaluate_invariant_3(
        {
            **nominal.model_dump(),
            "system2_latency_ms": 250.0,
            "safety_state": "NOMINAL",
            "interlock_reason": None,
        }
    )
    assert uninterlocked.passed is False
    assert uninterlocked.details["properly_interlocked"] is False


def test_invariant_4_spatial_metric_scale_and_reprojection_gate() -> None:
    ok = evaluate_invariant_4(
        reprojection_error_px=2.5,
        metric_scale_variance_pct=5.0,
        viewport_fps=60.0,
    )
    assert ok.passed is True
    assert ok.gate_status == "PASS"

    reproj_fail = evaluate_invariant_4(
        reprojection_error_px=2.51,
        metric_scale_variance_pct=1.8,
        viewport_fps=62.0,
    )
    assert reproj_fail.passed is False
    assert reproj_fail.gate_status == "CALIBRATION_REQUIRED"

    scale_fail = evaluate_invariant_4(
        reprojection_error_px=1.2,
        metric_scale_variance_pct=5.01,
        viewport_fps=62.0,
    )
    assert scale_fail.passed is False
    assert scale_fail.gate_status == "CALIBRATION_REQUIRED"

    fps_fail = evaluate_invariant_4(
        reprojection_error_px=1.0,
        metric_scale_variance_pct=1.0,
        viewport_fps=59.9,
    )
    assert fps_fail.passed is False
    assert fps_fail.gate_status == "GATED_BLOCKED"


def test_invariant_5_edge_bounded_tta_and_quantization_guard() -> None:
    ok = evaluate_invariant_5(
        accuracy_delta_pct=2.0,
        tta_drift_score=0.75,
        tta_rollback_triggered=False,
        c2pa_verified=True,
    )
    assert ok.passed is True
    assert ok.gate_status == "PASS"

    acc_fail = evaluate_invariant_5(
        accuracy_delta_pct=2.01,
        tta_drift_score=0.2,
        tta_rollback_triggered=False,
        c2pa_verified=True,
    )
    assert acc_fail.passed is False
    assert acc_fail.gate_status == "GATED_BLOCKED"

    rollback_fail = evaluate_invariant_5(
        accuracy_delta_pct=1.0,
        tta_drift_score=0.82,
        tta_rollback_triggered=True,
        c2pa_verified=True,
    )
    assert rollback_fail.passed is False
    assert rollback_fail.gate_status == "GATED_BLOCKED"

    c2pa_fail = evaluate_invariant_5(
        accuracy_delta_pct=1.0,
        tta_drift_score=0.2,
        tta_rollback_triggered=False,
        c2pa_verified=False,
    )
    assert c2pa_fail.passed is False
    assert "c2pa_verified=False" in c2pa_fail.reasons


def test_invariant_6_offline_zero_gpu_contract() -> None:
    ok = evaluate_invariant_6(worker_mode="mock", offline_ready=True, ui_cascade_isolated=True)
    assert ok.passed is True

    bad_mode = evaluate_invariant_6(worker_mode="invalid", offline_ready=True)
    assert bad_mode.passed is False
    assert bad_mode.gate_status == "GATED_BLOCKED"

    bad_ui = evaluate_invariant_6(worker_mode="mock", offline_ready=True, ui_cascade_isolated=False)
    assert bad_ui.passed is False


def test_invariant_2_sanitizes_oob_nan_and_rejects_bool_bboxes() -> None:
    # Boolean coordinates must be rejected (in Python isinstance(True, int) is True)
    assert is_valid_normalized_bbox([False, False, True, True]) is False
    assert is_valid_normalized_bbox([0.1, float("nan"), 0.5, 0.8]) is False
    assert is_valid_normalized_bbox([0.1, float("inf"), 0.5, 0.8]) is False
    assert is_valid_normalized_bbox([0.1, -0.01, 0.5, 1.01]) is False

    # OOB, NaN, and bool bboxes must NEVER crash enforce_claim_gate; they sanitize and block
    for bad_bbox in (
        [0.1, -0.01, 0.5, 1.01],
        [0.1, float("nan"), 0.5, 0.8],
        [False, False, True, True],
    ):
        enforced = enforce_claim_gate(
            {
                "claim_id": "clm-oob",
                "claim_text": "Out-of-bounds VLM prediction.",
                "bbox_norm": bad_bbox,
                "confidence": 1.0,
                "swap_test_pass": True,
                "claims_allowed": True,
            }
        )
        assert enforced.claims_allowed is False
        assert enforced.bbox_norm == [0.0, 0.0, 0.0, 0.0]
        assert is_valid_normalized_bbox(enforced.bbox_norm) is False
        eval_res = evaluate_invariant_2([enforced])
        assert eval_res.passed is False
        assert eval_res.gate_status == "GATED_BLOCKED"


def test_invariant_5_blocks_negative_accuracy_delta_drop() -> None:
    neg_fail = evaluate_invariant_5(
        accuracy_delta_pct=-3.5,
        tta_drift_score=0.2,
        tta_rollback_triggered=False,
        c2pa_verified=True,
    )
    assert neg_fail.passed is False
    assert neg_fail.gate_status == "GATED_BLOCKED"

    neg_ok = evaluate_invariant_5(
        accuracy_delta_pct=-1.5,
        tta_drift_score=0.2,
        tta_rollback_triggered=False,
        c2pa_verified=True,
    )
    assert neg_ok.passed is True
    assert neg_ok.gate_status == "PASS"
