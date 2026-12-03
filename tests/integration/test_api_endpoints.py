"""FastAPI TestClient integration tests covering every REST endpoint, SSE stream, WS 50 Hz, and JSON Schemas."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import jsonschema
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.core.crypto import sha256_bytes, verify_evidence_bundle
from tests.helpers import spatial_transform_digest, valid_spatial_contract

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "specs" / "contracts"
EVIDENCE_SCHEMA = json.loads(
    (CONTRACTS_DIR / "evidence-bundle.schema.json").read_text(encoding="utf-8")
)
WS_TELEMETRY_SCHEMA = json.loads(
    (CONTRACTS_DIR / "ws-telemetry.schema.json").read_text(encoding="utf-8")
)


def _parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def test_health_and_cors_headers() -> None:
    client = TestClient(create_app("mock", database_url="sqlite:///:memory:"))
    resp = client.get("/v1/health", headers={"Origin": "http://localhost:5173"})
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "status": "ok",
        "worker_mode": "mock",
        "storage_backend": "sqlite",
        "version": "2.0.0",
    }
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_assets_register_idempotent_and_rejects_unpinned_sha() -> None:
    client = TestClient(create_app("mock"))
    sha = sha256_bytes(b"asset-ingest-bytes")
    payload = {
        "media_type": "multi_view",
        "payload_sha256": sha,
        "storage_uri": "s3://sightline-dev/warehouse/scene-01",
        "c2pa_verified": True,
    }
    r1 = client.post("/v1/assets", json=payload)
    assert r1.status_code == 201
    rec1 = r1.json()
    assert rec1["payload_sha256"] == sha
    assert rec1["c2pa_verified"] is True
    assert rec1["c2pa_manifest"]["verified"] is True

    # Content-addressed idempotency
    r2 = client.post("/v1/assets", json=payload)
    assert r2.status_code == 201
    assert r2.json()["asset_id"] == rec1["asset_id"]

    # Invalid SHA-256 rejected with 422
    bad = client.post(
        "/v1/assets",
        json={**payload, "payload_sha256": "invalid-sha-not-64-hex"},
    )
    assert bad.status_code == 422


def test_spatial_reconstruct_pass_and_gate_block_with_schema_validation() -> None:
    client = TestClient(create_app("mock"))
    sha = sha256_bytes(b"spatial-scene")

    request_payload = {
        "asset_sha256": sha,
        "view_count": 24,
        "enable_sam2_segments": True,
        "spatial_contract": valid_spatial_contract(sha),
    }
    r_pass = client.post("/v1/spatial/reconstruct", json=request_payload)
    assert r_pass.status_code == 200
    data = r_pass.json()
    assert data["gate_status"] == "PASS"
    assert data["cache_hit"] is False
    jsonschema.validate(data["evidence_bundle"], EVIDENCE_SCHEMA)
    spatial_schema = json.loads(
        (CONTRACTS_DIR / "fleet-spatial-v1.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(data["evidence_bundle"]["spatial_contract"], spatial_schema)
    assert verify_evidence_bundle(data["evidence_bundle"])[0] is True

    # Second identical call hits deterministic DAG cache
    r_cached = client.post(
        "/v1/spatial/reconstruct",
        json=request_payload,
    )
    assert r_cached.status_code == 200
    assert r_cached.json()["cache_hit"] is True

    # Calibration breach triggers CALIBRATION_REQUIRED
    r_cal = client.post(
        "/v1/spatial/reconstruct",
        json={
            "asset_sha256": sha,
            "view_count": 24,
            "reprojection_error_px": 3.2,
            "metric_scale_variance_pct": 6.4,
            "spatial_contract": valid_spatial_contract(sha),
        },
    )
    assert r_cal.status_code == 200
    assert r_cal.json()["gate_status"] == "CALIBRATION_REQUIRED"
    jsonschema.validate(r_cal.json()["evidence_bundle"], EVIDENCE_SCHEMA)

    missing = client.post("/v1/spatial/reconstruct", json={"asset_sha256": sha, "view_count": 24})
    assert missing.status_code == 200
    assert missing.json()["gate_status"] == "CALIBRATION_REQUIRED"
    assert "spatial_contract_missing" in missing.json()["gate_evaluations"][-1]["reasons"][0]

    mismatched = valid_spatial_contract(sha256_bytes(b"different-image"))
    mismatch_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": sha, "view_count": 24, "spatial_contract": mismatched},
    )
    assert mismatch_response.status_code == 422

    tampered = valid_spatial_contract(sha)
    tampered["transform_to_task_frame"]["matrix"][0] = 2.0
    tamper_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": sha, "view_count": 24, "spatial_contract": tampered},
    )
    assert tamper_response.status_code == 422

    singular = valid_spatial_contract(sha)
    singular_matrix = [0.0] * 16
    singular_matrix[-1] = 1.0
    singular["transform_to_task_frame"]["matrix"] = singular_matrix
    singular["transform_to_task_frame"]["sha256"] = spatial_transform_digest(singular_matrix)
    singular_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": sha, "view_count": 24, "spatial_contract": singular},
    )
    assert singular_response.status_code == 422

    expired = valid_spatial_contract(sha, valid_for_seconds=-1)
    expired_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": sha, "view_count": 24, "spatial_contract": expired},
    )
    assert expired_response.status_code == 200
    assert expired_response.json()["gate_status"] == "CALIBRATION_REQUIRED"


def test_studio_generate_endpoint_and_schema_validation() -> None:
    client = TestClient(create_app("mock"))
    sha = sha256_bytes(b"studio-prompt-seed")
    resp = client.post(
        "/v1/studio/generate",
        json={
            "asset_sha256": sha,
            "prompt": "Orbit product shot of industrial drone",
            "steps": 4,
            "attention_mode": "attention_surgery_hybrid",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["steps_used"] == 4
    assert body["baseline_steps"] == 50
    assert body["c2pa_verified"] is True
    assert len(body["guides"]) >= 3
    jsonschema.validate(body["evidence_bundle"], EVIDENCE_SCHEMA)
    assert verify_evidence_bundle(body["evidence_bundle"])[0] is True


def test_verify_query_sse_stream_and_invariant_2() -> None:
    client = TestClient(create_app("mock"))
    sha = sha256_bytes(b"medical-chart-image")
    resp = client.post(
        "/v1/verify/query",
        json={"asset_sha256": sha, "question": "Verify Q4 operating margin and footnotes"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(resp.text)
    claim_events = [payload for name, payload in events if name == "claim"]
    bundle_events = [payload for name, payload in events if name == "bundle"]

    assert len(claim_events) >= 2
    assert len(bundle_events) == 1

    # Verify Invariant 2 on streamed claims
    assert any(c["claims_allowed"] is True and c["swap_test_pass"] is True for c in claim_events)
    assert any(c["claims_allowed"] is False and c["swap_test_pass"] is False for c in claim_events)

    bundle = bundle_events[0]
    jsonschema.validate(bundle, EVIDENCE_SCHEMA)
    assert verify_evidence_bundle(bundle)[0] is True


def test_edge_tta_heartbeat_pass_and_blocked() -> None:
    client = TestClient(create_app("mock"))
    r_ok = client.post(
        "/v1/edge/tta-heartbeat",
        json={
            "device_id": "edge-npu-07",
            "modality": "sar_backscatter",
            "tta_drift_score": 0.34,
            "quantization_precision": "INT4",
            "accuracy_delta_pct": 1.1,
        },
    )
    assert r_ok.status_code == 200
    ok_body = r_ok.json()
    assert ok_body["gate_status"] == "PASS"
    assert ok_body["verdict"] == "deployable"
    jsonschema.validate(ok_body["evidence_bundle"], EVIDENCE_SCHEMA)
    assert verify_evidence_bundle(ok_body["evidence_bundle"])[0] is True

    # Exceeding accuracy_delta_pct > 2.0% blocks deployment
    r_block = client.post(
        "/v1/edge/tta-heartbeat",
        json={
            "device_id": "edge-npu-07",
            "modality": "event_camera",
            "tta_drift_score": 0.88,
            "quantization_precision": "FP4",
            "accuracy_delta_pct": 2.9,
        },
    )
    assert r_block.status_code == 200
    block_body = r_block.json()
    assert block_body["gate_status"] == "GATED_BLOCKED"
    assert block_body["verdict"] == "rollback_required"
    assert block_body["tta_rollback_triggered"] is True
    jsonschema.validate(block_body["evidence_bundle"], EVIDENCE_SCHEMA)


def test_research_trace_endpoint_all_products_and_invalid_product() -> None:
    client = TestClient(create_app("mock"))
    for product in ("spatial", "studio", "verify", "reflex", "edge"):
        resp = client.get(f"/v1/research/trace/{product}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["product"] == product
        assert "why_ladder" in body
        assert body["source_commit"] == "8e5fe24"

    bad = client.get("/v1/research/trace/unknown_product")
    assert bad.status_code == 422


def receive_until(
    ws: Any,
    predicate: Callable[[dict[str, Any]], bool],
    max_frames: int = 15,
) -> dict[str, Any]:
    """Drain up to max_frames WS telemetry frames, validating EVERY frame against schema."""
    last_frame: dict[str, Any] | None = None
    for _ in range(max_frames):
        frame = ws.receive_json()
        jsonschema.validate(frame, WS_TELEMETRY_SCHEMA)
        last_frame = frame
        if predicate(frame):
            return frame
    raise AssertionError(
        f"Expected WebSocket telemetry transition not observed within {max_frames} frames; "
        f"last_frame={last_frame}"
    )


def test_reflex_websocket_50hz_schema_fault_injection_and_safe_hold() -> None:
    client = TestClient(create_app("mock"))
    with client.websocket_connect("/v1/reflex/stream") as ws:
        # Frame 0: NOMINAL
        f0 = ws.receive_json()
        jsonschema.validate(f0, WS_TELEMETRY_SCHEMA)
        assert f0["safety_state"] == "NOMINAL"
        assert f0["interlock_reason"] is None

        # Trigger manual SAFE_HOLD
        ws.send_json({"action": "trigger_safe_hold", "reason": "operator_e_stop"})
        f1 = receive_until(
            ws,
            lambda f: (
                f["safety_state"] == "SAFE_HOLD" and f["interlock_reason"] == "operator_e_stop"
            ),
        )
        assert f1["safety_state"] == "SAFE_HOLD"
        assert f1["interlock_reason"] == "operator_e_stop"

        # Reset back to NOMINAL
        ws.send_json({"action": "reset"})
        f2 = receive_until(
            ws,
            lambda f: f["safety_state"] == "NOMINAL" and f["interlock_reason"] is None,
        )
        assert f2["safety_state"] == "NOMINAL"
        assert f2["interlock_reason"] is None

        # Inject System-1 > 20ms fault -> non-compensatory SAFE_HOLD
        ws.send_json({"action": "inject_fault", "fault": "system1_latency"})
        f3 = receive_until(
            ws,
            lambda f: f["system1_latency_ms"] > 20.0 and f["safety_state"] == "SAFE_HOLD",
        )
        assert f3["system1_latency_ms"] > 20.0
        assert f3["safety_state"] == "SAFE_HOLD"
        assert f3["interlock_reason"]

        # Inject kinematic_bounds fault -> non-compensatory SAFE_HOLD
        ws.send_json({"action": "inject_fault", "fault": "kinematic_bounds"})
        f4 = receive_until(
            ws,
            lambda f: f["kinematic_bounds_ok"] is False and f["safety_state"] == "SAFE_HOLD",
        )
        assert f4["kinematic_bounds_ok"] is False
        assert f4["safety_state"] == "SAFE_HOLD"
        assert f4["interlock_reason"]
