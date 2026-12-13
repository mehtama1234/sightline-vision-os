"""Unit & API integration tests for ADR-007 Adaptive Geometric Surgeon & Cross-Task Skill Bank."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.main import create_app
from packages.core.agentic_search import sha256_text
from packages.core.crypto import (
    verify_canonical_evidence_bundle,
    verify_evidence_bundle,
)
from packages.products.spatial.adaptive_surgeon import (
    CROSS_TASK_COMPOSITION_STATS,
    TWELVE_TOOL_CONTAINER,
    AdaptiveGeometricSurgeon,
    AdaptiveRouteRequest,
)

SHA_SURGEON = hashlib.sha256(b"sightline_adr007_adaptive_surgeon_01").hexdigest()


def test_tier1_fast_recosplat_routine_corridor_zero_agent_cost() -> None:
    surgeon = AdaptiveGeometricSurgeon()
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="routine_corridor",
            cue_type="routine",
            reprojection_error_px=0.85,
            metric_scale_variance_pct=1.6,
            viewport_fps=92.0,
        )
    )
    assert res["tier"] == "FAST_RECOSPLAT"
    assert res["latency_ms"] == 22.0
    assert res["tools_invoked"] == ["ReCoSplat"]
    assert res["gate_status"] == "PASS"
    assert res["baseline_preserved"] is False
    assert res["anti_degradation_guard"]["triggered"] is False
    assert res["skill_promoted"] is False

    bundle = res["evidence_bundle"]
    assert bundle["review_status"] == "draft_awaiting_meaning_review"
    assert bundle["claims_allowed"] is False
    assert bundle["fundamental_limit"] == "information"
    assert verify_evidence_bundle(bundle) == (True, [])
    assert verify_canonical_evidence_bundle(bundle) == (True, [])


@pytest.mark.parametrize(
    ("cue_type", "expected_tools"),
    [
        ("glass_reflection", ["SAM 3", "AllTracker", "PaneHomography"]),
        ("non_overlapping_views", ["GeoCalib", "StructuralPrior", "PnP"]),
        ("sparse_view_synthesis", ["FoundationStereo", "gsplat"]),
        ("egocentric_2d_tracking", ["MediaPipe", "CoTracker3"]),
    ],
)
def test_tier2_distilled_skill_hit_for_all_four_builtin_skills(
    cue_type: str,
    expected_tools: list[str],
) -> None:
    surgeon = AdaptiveGeometricSurgeon()
    bank = surgeon.get_skill_bank()
    assert bank["builtin_count"] == 4
    assert bank["total_skills"] == 4
    assert tuple(bank["container_tools"]) == TWELVE_TOOL_CONTAINER
    assert len(bank["cross_task_composition"]) == len(CROSS_TASK_COMPOSITION_STATS)

    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id=f"scenario_{cue_type}",
            cue_type=cue_type,
            reprojection_error_px=0.92,
            metric_scale_variance_pct=1.8,
            viewport_fps=90.0,
        )
    )
    assert res["tier"] == "DISTILLED_SKILL_HIT"
    assert res["gate_status"] == "PASS"
    assert res["tools_invoked"] == expected_tools
    assert res["matched_skill_id"] is not None
    assert res["matched_skill_sha256"] == res["script_sha256"]
    assert res["ast_safe"] is True
    assert res["baseline_preserved"] is False

    skill_entry = next(s for s in bank["skills"] if s["cue_type"] == cue_type)
    assert skill_entry["script_sha256"] == sha256_text(skill_entry["script_source"])
    assert res["matched_skill_sha256"] == skill_entry["script_sha256"]

    bundle = res["evidence_bundle"]
    assert verify_evidence_bundle(bundle) == (True, [])
    assert verify_canonical_evidence_bundle(bundle) == (True, [])


def test_tier3_synthesis_promotes_skill_and_subsequent_call_hits_tier2() -> None:
    surgeon = AdaptiveGeometricSurgeon()
    safe_script = (
        "calib = run_geocalib(frames)\n"
        "depth = run_foundation_stereo(frames, calib)\n"
        "residual_px = verify_epipolar_residual(depth)"
    )
    first = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="novel_mirror_hallway",
            cue_type="novel_mirror_hallway",
            candidate_script=safe_script,
            candidate_tools=["GeoCalib", "FoundationStereo", "SAM 3"],
            baseline_error=4.8,
            candidate_error=1.1,
            reprojection_error_px=1.02,
            metric_scale_variance_pct=2.1,
            viewport_fps=88.0,
        )
    )
    assert first["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert first["gate_status"] == "PASS"
    assert first["ast_safe"] is True
    assert first["skill_promoted"] is True
    assert first["promoted_skill_id"] is not None
    assert first["script_sha256"] == sha256_text(safe_script)
    assert verify_canonical_evidence_bundle(first["evidence_bundle"]) == (True, [])

    bank = surgeon.get_skill_bank()
    assert bank["builtin_count"] == 4
    assert bank["promoted_count"] == 1
    assert bank["total_skills"] == 5

    second = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="novel_mirror_hallway_repeat",
            cue_type="novel_mirror_hallway",
            reprojection_error_px=0.95,
            metric_scale_variance_pct=1.9,
            viewport_fps=90.0,
        )
    )
    assert second["tier"] == "DISTILLED_SKILL_HIT"
    assert second["gate_status"] == "PASS"
    assert second["matched_skill_id"] == first["promoted_skill_id"]
    assert second["matched_skill_sha256"] == first["script_sha256"]
    assert second["tools_invoked"] == ["GeoCalib", "FoundationStereo", "SAM 3"]


def test_anti_degradation_guard_blocks_hammer_single_view_scale_regression() -> None:
    surgeon = AdaptiveGeometricSurgeon()
    # Case 1: Candidate error exceeds baseline (HAMMER 0.96x degradation) + scale variance > 5%
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="single_view_metric_depth",
            cue_type="single_view_metric_depth",
            force_tier3=True,
            candidate_tools=["MoGe-3", "GeoCalib"],
            baseline_error=0.96,
            candidate_error=1.04,
            reprojection_error_px=1.1,
            metric_scale_variance_pct=18.5,
            viewport_fps=90.0,
        )
    )
    assert res["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert res["gate_status"] == "CALIBRATION_REQUIRED"
    assert res["baseline_preserved"] is True
    assert res["anti_degradation_guard"]["triggered"] is True
    assert res["anti_degradation_guard"]["baseline_preserved"] is True
    assert res["anti_degradation_guard"]["candidate_error"] == 1.04
    assert res["anti_degradation_guard"]["baseline_error"] == 0.96
    assert res["skill_promoted"] is False
    assert verify_canonical_evidence_bundle(res["evidence_bundle"]) == (True, [])

    # Case 2: Even when Invariant 4 metrics pass, candidate_error > baseline_error triggers guard
    res_err_only = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="hammer_error_regression_only",
            cue_type="hammer_regression",
            force_tier3=True,
            baseline_error=0.96,
            candidate_error=1.02,
            reprojection_error_px=0.9,
            metric_scale_variance_pct=1.8,
            viewport_fps=90.0,
        )
    )
    assert res_err_only["gate_status"] == "CALIBRATION_REQUIRED"
    assert res_err_only["baseline_preserved"] is True
    assert res_err_only["anti_degradation_guard"]["triggered"] is True
    assert res_err_only["skill_promoted"] is False


@pytest.mark.parametrize(
    ("malicious_script", "expected_violation_prefix"),
    [
        ("import os\nos.system('id')", "forbidden_import"),
        ("x = eval('1 + 1')", "forbidden_call:eval"),
        ("cls = ().__class__", "forbidden_dunder_attr:__class__"),
    ],
)
def test_ast_sandbox_hard_blocks_malicious_scripts(
    malicious_script: str,
    expected_violation_prefix: str,
) -> None:
    surgeon = AdaptiveGeometricSurgeon()
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="malicious_candidate",
            cue_type="novel_exploit",
            force_tier3=True,
            candidate_script=malicious_script,
            baseline_error=2.0,
            candidate_error=0.5,
        )
    )
    assert res["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert res["gate_status"] == "GATED_BLOCKED"
    assert res["ast_safe"] is False
    assert expected_violation_prefix in res["ast_violations"]
    assert res["baseline_preserved"] is True
    assert res["anti_degradation_guard"]["triggered"] is True
    assert res["skill_promoted"] is False


def test_low_viewport_fps_hard_blocks_with_gated_blocked() -> None:
    surgeon = AdaptiveGeometricSurgeon()
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="low_fps_scene",
            cue_type="novel_slow_scene",
            force_tier3=True,
            viewport_fps=42.0,
        )
    )
    assert res["gate_status"] == "GATED_BLOCKED"
    assert res["baseline_preserved"] is True
    assert res["skill_promoted"] is False


def test_http_endpoints_and_storage_persistence() -> None:
    app = create_app()
    client = TestClient(app)

    bank_res = client.get("/v1/spatial/skill-bank")
    assert bank_res.status_code == 200
    bank_data = bank_res.json()
    assert bank_data["builtin_count"] == 4
    assert bank_data["promoted_count"] == 0
    assert len(bank_data["container_tools"]) == 12

    route_res = client.post(
        "/v1/spatial/adaptive-route",
        json={
            "asset_sha256": SHA_SURGEON,
            "scenario_id": "non_overlapping_buildings",
            "cue_type": "non_overlapping_views",
            "force_tier3": True,
            "candidate_tools": ["GeoCalib", "StructuralPrior", "PnP"],
            "baseline_error": 65.7,
            "candidate_error": 2.8,
            "reprojection_error_px": 1.05,
            "metric_scale_variance_pct": 2.1,
            "viewport_fps": 90.0,
        },
    )
    assert route_res.status_code == 200
    payload = route_res.json()
    assert payload["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert payload["gate_status"] == "PASS"
    assert payload["skill_promoted"] is True

    run_id = payload["evidence_bundle"]["run_id"]
    stored = app.state.storage.get_run(run_id)
    assert stored is not None
    assert stored["product"] == "spatial"

    updated_bank = client.get("/v1/spatial/skill-bank").json()
    assert updated_bank["promoted_count"] == 1
    assert updated_bank["total_skills"] == 5


def test_scoped_tenant_route_auth_and_skill_isolation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_a = "tenant-a-adaptive-surgeon-token-0123456789"
    token_b = "tenant-b-adaptive-surgeon-token-9876543210"
    principals = [
        {
            "principal_id": "svc-alpha",
            "tenant_principal_id": "tenant-alpha",
            "tokens": [token_a],
            "capabilities": ["assets:write", "product:spatial:execute"],
        },
        {
            "principal_id": "svc-beta",
            "tenant_principal_id": "tenant-beta",
            "tokens": [token_b],
            "capabilities": ["assets:write", "product:spatial:execute"],
        },
    ]
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv("SIGHTLINE_API_SERVICE_PRINCIPALS", json.dumps(principals))
    monkeypatch.setenv("SIGHTLINE_DB_URL", f"sqlite:///{tmp_path / 'adr007_tenant.db'}")
    monkeypatch.setenv("SIGHTLINE_CAS_DIR", str(tmp_path / "cas"))

    app = create_app()
    client = TestClient(app)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Unowned asset rejected with 404
    unowned = client.post(
        "/v1/spatial/adaptive-route",
        json={"asset_sha256": SHA_SURGEON, "scenario_id": "routine_corridor"},
        headers=headers_a,
    )
    assert unowned.status_code == 404

    # Upload owned asset for tenant-alpha
    uploaded = client.post(
        "/v1/assets/upload",
        files={"file": ("facade.png", b"tenant alpha facade frame", "image/png")},
        headers=headers_a,
    )
    assert uploaded.status_code == 201
    alpha_sha = uploaded.json()["payload_sha256"]

    # Promote a novel skill for tenant-alpha
    promoted = client.post(
        "/v1/spatial/adaptive-route",
        json={
            "asset_sha256": alpha_sha,
            "scenario_id": "alpha_private_cue",
            "cue_type": "alpha_private_cue",
            "force_tier3": True,
            "baseline_error": 4.2,
            "candidate_error": 1.1,
            "reprojection_error_px": 0.9,
            "metric_scale_variance_pct": 1.7,
            "viewport_fps": 90.0,
        },
        headers=headers_a,
    )
    assert promoted.status_code == 200
    assert promoted.json()["skill_promoted"] is True
    run_id = promoted.json()["evidence_bundle"]["run_id"]
    assert app.state.storage.get_run(run_id, tenant_principal_id="tenant-alpha") is not None
    assert app.state.storage.get_run(run_id, tenant_principal_id="tenant-beta") is None

    # Tenant-alpha sees 5 skills; tenant-beta sees only the 4 builtins
    bank_a = client.get("/v1/spatial/skill-bank", headers=headers_a)
    bank_b = client.get("/v1/spatial/skill-bank", headers=headers_b)
    assert bank_a.status_code == 200
    assert bank_b.status_code == 200
    assert bank_a.json()["promoted_count"] == 1
    assert bank_b.json()["promoted_count"] == 0
    assert bank_b.json()["total_skills"] == 4


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"baseline_error": float("inf")},
        {"baseline_error": float("-inf")},
        {"baseline_error": float("nan")},
        {"candidate_error": float("inf")},
        {"candidate_error": float("nan")},
        {"reprojection_error_px": float("inf")},
        {"reprojection_error_px": float("nan")},
        {"metric_scale_variance_pct": float("inf")},
        {"metric_scale_variance_pct": float("nan")},
        {"viewport_fps": float("inf")},
        {"viewport_fps": float("nan")},
    ],
)
def test_adaptive_route_request_rejects_non_finite_floats(bad_kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        AdaptiveRouteRequest(asset_sha256=SHA_SURGEON, **bad_kwargs)


@pytest.mark.parametrize(
    "field_name",
    [
        "baseline_error",
        "candidate_error",
        "reprojection_error_px",
        "metric_scale_variance_pct",
        "viewport_fps",
    ],
)
@pytest.mark.parametrize(
    "raw_literal",
    ["Infinity", "-Infinity", "NaN", "1e309", "-1e309"],
)
def test_http_adaptive_route_raw_non_finite_floats_return_422(
    field_name: str,
    raw_literal: str,
) -> None:
    client = TestClient(create_app(), raise_server_exceptions=False)
    body = f'{{"asset_sha256": "{SHA_SURGEON}", "{field_name}": {raw_literal}}}'
    response = client.post(
        "/v1/spatial/adaptive-route",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    payload = response.json()
    assert isinstance(payload.get("detail"), list) and len(payload["detail"]) >= 1


@pytest.mark.parametrize("delta", [1e-6, 4.9e-5])
def test_anti_degradation_guard_catches_sub_1e4_regressions_tier2_and_tier3(
    delta: float,
) -> None:
    surgeon = AdaptiveGeometricSurgeon()
    baseline_err = 1.2
    candidate_err = baseline_err + delta

    # Tier 3: AGENTIC_SURGEON_SYNTHESIS
    res_t3 = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="eps_regression_t3",
            cue_type="eps_regression_t3",
            force_tier3=True,
            baseline_error=baseline_err,
            candidate_error=candidate_err,
            reprojection_error_px=0.9,
            metric_scale_variance_pct=1.5,
            viewport_fps=90.0,
        )
    )
    assert res_t3["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert res_t3["gate_status"] == "CALIBRATION_REQUIRED"
    assert res_t3["baseline_preserved"] is True
    assert res_t3["anti_degradation_guard"]["triggered"] is True
    assert res_t3["anti_degradation_guard"]["baseline_preserved"] is True
    assert res_t3["anti_degradation_guard"]["baseline_error"] == baseline_err
    assert res_t3["anti_degradation_guard"]["candidate_error"] == candidate_err
    assert res_t3["evidence_bundle"]["metrics"]["baseline_error"] == baseline_err
    assert res_t3["evidence_bundle"]["metrics"]["candidate_error"] == candidate_err
    assert res_t3["skill_promoted"] is False
    assert verify_canonical_evidence_bundle(res_t3["evidence_bundle"]) == (True, [])

    # Tier 2: DISTILLED_SKILL_HIT
    res_t2 = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="eps_regression_t2",
            cue_type="glass_reflection",
            baseline_error=baseline_err,
            candidate_error=candidate_err,
            reprojection_error_px=0.9,
            metric_scale_variance_pct=1.5,
            viewport_fps=90.0,
        )
    )
    assert res_t2["tier"] == "DISTILLED_SKILL_HIT"
    assert res_t2["gate_status"] == "CALIBRATION_REQUIRED"
    assert res_t2["baseline_preserved"] is True
    assert res_t2["anti_degradation_guard"]["triggered"] is True
    assert res_t2["anti_degradation_guard"]["baseline_preserved"] is True
    assert res_t2["anti_degradation_guard"]["baseline_error"] == baseline_err
    assert res_t2["anti_degradation_guard"]["candidate_error"] == candidate_err
    assert res_t2["evidence_bundle"]["metrics"]["baseline_error"] == baseline_err
    assert res_t2["evidence_bundle"]["metrics"]["candidate_error"] == candidate_err
    assert res_t2["skill_promoted"] is False
    assert verify_canonical_evidence_bundle(res_t2["evidence_bundle"]) == (True, [])


@pytest.mark.parametrize(
    ("evasion_script", "expected_violation"),
    [
        ("fn = eval\nfn('1+1')", "forbidden_name:eval"),
        ("[open][0]('/etc/passwd')", "forbidden_name:open"),
        ("__builtins__['eval']('1+1')", "forbidden_dunder_name:__builtins__"),
        ("breakpoint()", "forbidden_call:breakpoint"),
        ("vars()", "forbidden_call:vars"),
        ("dir()", "forbidden_call:dir"),
        ("type('X', (), {})", "forbidden_call:type"),
        ("input('prompt')", "forbidden_call:input"),
    ],
)
def test_ast_sandbox_blocks_aliasing_subscripts_builtins_breakpoint_and_vars(
    evasion_script: str,
    expected_violation: str,
) -> None:
    surgeon = AdaptiveGeometricSurgeon()
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="ast_evasion_probe",
            cue_type="ast_evasion_probe",
            force_tier3=True,
            candidate_script=evasion_script,
            baseline_error=2.0,
            candidate_error=0.5,
        )
    )
    assert res["tier"] == "AGENTIC_SURGEON_SYNTHESIS"
    assert res["gate_status"] == "GATED_BLOCKED"
    assert res["ast_safe"] is False
    assert expected_violation in res["ast_violations"]
    assert res["baseline_preserved"] is True
    assert res["anti_degradation_guard"]["triggered"] is True
    assert res["skill_promoted"] is False


def test_input_hardening_candidate_tools_max_length_and_blank_promote_cue() -> None:
    with pytest.raises(ValidationError):
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            candidate_tools=[f"Tool{i}" for i in range(33)],
        )

    surgeon = AdaptiveGeometricSurgeon()
    res = surgeon.route(
        AdaptiveRouteRequest(
            asset_sha256=SHA_SURGEON,
            scenario_id="blank_promote_fallback",
            cue_type="novel_cue_clean",
            force_tier3=True,
            promote_skill_cue="   ",
            baseline_error=3.0,
            candidate_error=1.0,
            reprojection_error_px=0.8,
            metric_scale_variance_pct=1.4,
            viewport_fps=90.0,
        )
    )
    assert res["gate_status"] == "PASS"
    assert res["skill_promoted"] is True
    assert res["promoted_skill_id"] is not None
    assert "novel_cue_clean" in res["promoted_skill_id"]
    bank = surgeon.get_skill_bank()
    promoted = [s for s in bank["skills"] if s["source"] == "promoted"]
    assert len(promoted) == 1
    assert promoted[0]["cue_type"] == "novel_cue_clean"

