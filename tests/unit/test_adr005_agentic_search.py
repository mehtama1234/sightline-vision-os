"""Unit & API integration tests for ADR-005 Agentic Procedure Search & Offline Distillation."""

from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.core.agentic_search import (
    AgenticSpatialSearchRequest,
    SafeHoldDistillRequest,
    distill_safehold_trace,
    run_agentic_spatial_search,
    validate_ast_safety,
)

SHA_A = hashlib.sha256(b"glass_window_reflection_clip").hexdigest()
SHA_B = hashlib.sha256(b"safehold_episode_04").hexdigest()


def test_ast_sandbox_rejects_imports_and_exec() -> None:
    ok, violations = validate_ast_safety("import os\nos.system('rm -rf /')")
    assert ok is False
    assert "forbidden_import" in violations

    ok2, violations2 = validate_ast_safety("x = eval('1+1')")
    assert ok2 is False
    assert "forbidden_call:eval" in violations2


def test_agentic_spatial_search_passes_and_blocks_single_view_scale() -> None:
    safe_script = "mask = detect_reflection(frames)\npane_flow = fit_homography(frames, mask)"
    res_pass = run_agentic_spatial_search(
        AgenticSpatialSearchRequest(
            asset_sha256=SHA_A,
            script_source=safe_script,
            reprojection_error_px=0.85,
            metric_scale_variance_pct=1.9,
            has_reflection_cue=True,
        )
    )
    assert res_pass["gate_status"] == "PASS"
    assert res_pass["ast_safe"] is True
    assert res_pass["evidence_bundle"]["metrics"]["reflection_cue_handled"] is True

    # Single-view uncalibrated scale failure MUST be blocked by Invariant 4
    res_blocked = run_agentic_spatial_search(
        AgenticSpatialSearchRequest(
            asset_sha256=SHA_A,
            script_source=safe_script,
            reprojection_error_px=0.90,
            metric_scale_variance_pct=38.0,
            has_reflection_cue=False,
        )
    )
    assert res_blocked["gate_status"] == "CALIBRATION_REQUIRED"


def test_offline_safehold_distillation_enforces_invariant3_and_endpoints() -> None:
    ok_res = distill_safehold_trace(
        SafeHoldDistillRequest(
            trace_sha256=SHA_B,
            interlock_reason="system2_latency_exceeded_200ms",
            simulated_system1_ms=14.5,
            simulated_system2_ms=125.0,
            kinematic_bounds_ok=True,
        )
    )
    assert ok_res["gate_status"] == "PASS"
    assert ok_res["distilled_checkpoint_approved"] is True
    assert ok_res["online_50hz_agent_in_loop"] is False

    client = TestClient(create_app())
    r1 = client.post(
        "/v1/spatial/agentic-search",
        json={
            "asset_sha256": SHA_A,
            "script_source": "pane = fit_plane(points)",
            "reprojection_error_px": 1.1,
            "metric_scale_variance_pct": 2.2,
            "has_reflection_cue": True,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["gate_status"] == "PASS"

    r2 = client.post(
        "/v1/reflex/distill-safehold",
        json={
            "trace_sha256": SHA_B,
            "interlock_reason": "kinematic_bounds_breach",
            "simulated_system1_ms": 24.0,
            "simulated_system2_ms": 110.0,
            "kinematic_bounds_ok": True,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["gate_status"] == "SAFE_HOLD"
    assert r2.json()["distilled_checkpoint_approved"] is False


def test_scoped_agentic_routes_require_and_persist_tenant_scope(monkeypatch, tmp_path) -> None:
    token = "adr005-tenant-spatial-executor-credential-00000001"
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv(
        "SIGHTLINE_API_SERVICE_PRINCIPALS",
        json.dumps(
            [
                {
                    "principal_id": "tenant-spatial-executor",
                    "tenant_principal_id": "tenant-agentic",
                    "capabilities": [
                        "assets:write",
                        "product:spatial:execute",
                        "product:reflex:execute",
                    ],
                    "tokens": [token],
                }
            ]
        ),
    )
    client = TestClient(
        create_app(
            "mock",
            f"sqlite:///{tmp_path / 'agentic-tenant.sqlite'}",
            cas_dir=tmp_path / "agentic-cas",
        )
    )
    headers = {"Authorization": f"Bearer {token}"}
    request_payload = {
        "asset_sha256": SHA_A,
        "script_source": "pane = fit_plane(points)",
        "reprojection_error_px": 1.1,
        "metric_scale_variance_pct": 2.2,
    }
    missing = client.post("/v1/spatial/agentic-search", json=request_payload, headers=headers)
    assert missing.status_code == 404

    uploaded = client.post(
        "/v1/assets/upload",
        files={"file": ("capture.png", b"tenant agentic capture", "image/png")},
        headers=headers,
    )
    assert uploaded.status_code == 201
    request_payload["asset_sha256"] = uploaded.json()["payload_sha256"]
    result = client.post("/v1/spatial/agentic-search", json=request_payload, headers=headers)
    assert result.status_code == 200
    run_id = result.json()["evidence_bundle"]["run_id"]
    assert (
        client.app.state.storage.get_run(run_id, tenant_principal_id="tenant-agentic") is not None
    )
    assert client.app.state.storage.get_run(run_id, tenant_principal_id="other-tenant") is None

    distillation = client.post(
        "/v1/reflex/distill-safehold",
        json={
            "trace_sha256": SHA_B,
            "interlock_reason": "system2_latency_exceeded_200ms",
            "simulated_system1_ms": 14.5,
            "simulated_system2_ms": 125.0,
            "kinematic_bounds_ok": True,
        },
        headers=headers,
    )
    assert distillation.status_code == 200
    distill_run_id = distillation.json()["evidence_bundle"]["run_id"]
    assert (
        client.app.state.storage.get_run(distill_run_id, tenant_principal_id="tenant-agentic")
        is not None
    )
    assert (
        client.app.state.storage.get_run(distill_run_id, tenant_principal_id="other-tenant") is None
    )
