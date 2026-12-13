"""Unit & API integration tests for ADR-006 Online Causal 3DGS Streaming (ReCoSplat)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.main import create_app
from packages.core.crypto import (
    verify_canonical_evidence_bundle,
    verify_evidence_bundle,
)
from packages.products.spatial.online_stream import (
    OnlineStreamChunkRequest,
    OnlineStreamInputMode,
    process_online_stream_chunk,
)

SHA_STREAM = hashlib.sha256(b"warehouse_online_causal_stream_01").hexdigest()


def test_all_three_input_modes_produce_valid_evidence_bundles() -> None:
    modes: list[OnlineStreamInputMode] = [
        "unposed_uncalibrated",
        "unposed_calibrated",
        "posed_calibrated",
    ]
    for mode in modes:
        res = process_online_stream_chunk(
            OnlineStreamChunkRequest(
                asset_sha256=SHA_STREAM,
                input_mode=mode,
                chunk_index=4,
                chunk_views=8,
                accumulated_views=64,
            )
        )
        assert res["gate_status"] == "PASS"
        assert res["anytime_renderable"] is True
        assert res["retroactive_revision_recommended"] is False
        assert res["revision_reason"] is None

        bundle = res["evidence_bundle"]
        assert bundle["review_status"] == "draft_awaiting_meaning_review"
        assert bundle["claims_allowed"] is False
        assert bundle["fundamental_limit"] == "waiting_or_movement"
        assert verify_evidence_bundle(bundle) == (True, [])
        assert verify_canonical_evidence_bundle(bundle) == (True, [])


def test_hybrid_kv_cache_compression_exceeds_90_pct_and_vram_under_12_gib() -> None:
    prev_reduction = 0.0
    for views in (32, 64, 100, 128, 256, 600):
        res = process_online_stream_chunk(
            OnlineStreamChunkRequest(
                asset_sha256=SHA_STREAM,
                input_mode="unposed_calibrated",
                chunk_views=8,
                accumulated_views=views,
            )
        )
        kv = res["kv_cache"]
        assert kv["total_global_attention_layers"] == 18
        assert kv["truncated_layers"] == 10
        assert kv["selective_retention_layers"] == 8
        assert kv["kv_reduction_pct"] >= prev_reduction
        prev_reduction = kv["kv_reduction_pct"]

        if views >= 100:
            assert kv["kv_reduction_pct"] > 90.0
        if views in (32, 64):
            assert res["stream_fps"] == 45.1
        if views == 256:
            assert res["stream_fps"] == 41.1
        if views == 600:
            assert kv["estimated_vram_gib"] < 12.0


def test_render_and_compare_channels_and_residual_reduction() -> None:
    res = process_online_stream_chunk(
        OnlineStreamChunkRequest(
            asset_sha256=SHA_STREAM,
            input_mode="posed_calibrated",
            chunk_views=6,
            accumulated_views=128,
        )
    )
    reco = res["render_and_compare"]
    assert reco["rendered_rgb_channels"] == 3
    assert reco["rendered_feature_channels"] == 9
    assert reco["total_reco_channels"] == 12
    assert reco["post_reco_residual_l1"] < reco["pre_reco_residual_l1"]
    assert reco["residual_reduction_pct"] > 50.0


def test_invariant4_pose_drift_blocks_with_calibration_required_and_retroactive_revision() -> None:
    triggers: list[dict[str, Any]] = [
        {"simulate_pose_drift": True},
        {"reprojection_error_px": 2.8},
        {"metric_scale_variance_pct": 6.2},
    ]
    for kwargs in triggers:
        res = process_online_stream_chunk(
            OnlineStreamChunkRequest(
                asset_sha256=SHA_STREAM,
                input_mode="unposed_calibrated",
                accumulated_views=128,
                **kwargs,
            )
        )
        assert res["gate_status"] == "CALIBRATION_REQUIRED"
        assert res["retroactive_revision_recommended"] is True
        assert isinstance(res["revision_reason"], str) and len(res["revision_reason"]) > 10
        assert res["evidence_bundle"]["gate_status"] == "CALIBRATION_REQUIRED"

    # Non-compensatory viewport FPS breach must hard-block with GATED_BLOCKED
    low_fps = process_online_stream_chunk(
        OnlineStreamChunkRequest(
            asset_sha256=SHA_STREAM,
            accumulated_views=128,
            viewport_fps=45.0,
        )
    )
    assert low_fps["gate_status"] == "GATED_BLOCKED"


def test_http_stream_chunk_and_websocket_stream_endpoints() -> None:
    app = create_app()
    client = TestClient(app)

    r_pass = client.post(
        "/v1/spatial/stream-chunk",
        json={
            "asset_sha256": SHA_STREAM,
            "session_id": "recosplat-http-01",
            "input_mode": "unposed_calibrated",
            "chunk_index": 1,
            "chunk_views": 8,
            "accumulated_views": 128,
        },
    )
    assert r_pass.status_code == 200
    body_pass = r_pass.json()
    assert body_pass["gate_status"] == "PASS"
    assert body_pass["kv_cache"]["kv_reduction_pct"] > 90.0
    assert app.state.storage.get_run(body_pass["run_id"]) is not None

    r_drift = client.post(
        "/v1/spatial/stream-chunk",
        json={
            "asset_sha256": SHA_STREAM,
            "session_id": "recosplat-http-01",
            "input_mode": "unposed_uncalibrated",
            "chunk_index": 2,
            "chunk_views": 8,
            "accumulated_views": 256,
            "simulate_pose_drift": True,
        },
    )
    assert r_drift.status_code == 200
    body_drift = r_drift.json()
    assert body_drift["gate_status"] == "CALIBRATION_REQUIRED"
    assert body_drift["retroactive_revision_recommended"] is True

    with client.websocket_connect("/v1/spatial/stream") as ws:
        ws.send_text("not-valid-json{{{")
        err_msg = ws.receive_json()
        assert err_msg["error"] == "invalid_chunk_request"

        ws.send_text(
            json.dumps(
                {
                    "asset_sha256": SHA_STREAM,
                    "session_id": "recosplat-ws-01",
                    "input_mode": "posed_calibrated",
                    "chunk_index": 0,
                    "chunk_views": 8,
                    "accumulated_views": 32,
                }
            )
        )
        chunk0 = ws.receive_json()
        assert chunk0["gate_status"] == "PASS"
        chunk0_sha = chunk0["evidence_bundle"]["bundle_sha256"]

        ws.send_text(
            json.dumps(
                {
                    "asset_sha256": SHA_STREAM,
                    "session_id": "recosplat-ws-01",
                    "input_mode": "posed_calibrated",
                    "chunk_index": 1,
                    "chunk_views": 8,
                    "accumulated_views": 128,
                }
            )
        )
        chunk1 = ws.receive_json()
        assert chunk1["gate_status"] == "PASS"
        assert chunk1["kv_cache"]["kv_reduction_pct"] > 90.0
        assert chunk1["evidence_bundle"]["parent_bundle_sha256"] == chunk0_sha


def test_scoped_tenant_route_auth_for_stream_chunk_and_ws(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    token = "adr006-tenant-spatial-stream-credential-00000001"
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv(
        "SIGHTLINE_API_SERVICE_PRINCIPALS",
        json.dumps(
            [
                {
                    "principal_id": "tenant-spatial-streamer",
                    "tenant_principal_id": "tenant-recosplat",
                    "capabilities": [
                        "assets:write",
                        "product:spatial:execute",
                        "spatial:stream",
                    ],
                    "tokens": [token],
                }
            ]
        ),
    )
    app = create_app(
        "mock",
        f"sqlite:///{tmp_path / 'recosplat-tenant.sqlite'}",
        cas_dir=tmp_path / "recosplat-cas",
    )
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}

    payload: dict[str, Any] = {
        "asset_sha256": SHA_STREAM,
        "session_id": "tenant-stream-01",
        "input_mode": "unposed_calibrated",
        "chunk_views": 8,
        "accumulated_views": 128,
    }
    unowned_payload = dict(payload)
    missing = client.post("/v1/spatial/stream-chunk", json=unowned_payload, headers=headers)
    assert missing.status_code == 404

    uploaded = client.post(
        "/v1/assets/upload",
        files={"file": ("stream_frame.png", b"tenant recosplat frame", "image/png")},
        headers=headers,
    )
    assert uploaded.status_code == 201
    payload["asset_sha256"] = uploaded.json()["payload_sha256"]

    ok_res = client.post("/v1/spatial/stream-chunk", json=payload, headers=headers)
    assert ok_res.status_code == 200
    run_id = ok_res.json()["evidence_bundle"]["run_id"]
    assert app.state.storage.get_run(run_id, tenant_principal_id="tenant-recosplat") is not None
    assert app.state.storage.get_run(run_id, tenant_principal_id="other-tenant") is None

    with client.websocket_connect("/v1/spatial/stream", headers=headers) as ws:
        # Unowned asset must be rejected with asset_not_authorized (404) without dropping the socket
        ws.send_text(json.dumps(unowned_payload))
        denied_msg = ws.receive_json()
        assert denied_msg["error"] == "asset_not_authorized"
        assert denied_msg["status_code"] == 404
        assert "gate_status" not in denied_msg

        # Owned asset succeeds immediately on the same WebSocket connection
        ws.send_text(json.dumps(payload))
        ws_msg = ws.receive_json()
        assert ws_msg["gate_status"] == "PASS"
        first_bundle_sha = ws_msg["evidence_bundle"]["bundle_sha256"]

        # Mid-stream unowned asset must not corrupt last_bundle_sha256 Merkle chaining
        ws.send_text(json.dumps(unowned_payload))
        denied_mid = ws.receive_json()
        assert denied_mid["error"] == "asset_not_authorized"
        assert denied_mid["status_code"] == 404

        next_payload = dict(payload, chunk_index=1, accumulated_views=136)
        ws.send_text(json.dumps(next_payload))
        ws_next = ws.receive_json()
        assert ws_next["gate_status"] == "PASS"
        assert ws_next["evidence_bundle"]["parent_bundle_sha256"] == first_bundle_sha


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"reprojection_error_px": float("inf")},
        {"reprojection_error_px": float("-inf")},
        {"reprojection_error_px": float("nan")},
        {"metric_scale_variance_pct": float("inf")},
        {"metric_scale_variance_pct": float("nan")},
        {"viewport_fps": float("inf")},
        {"viewport_fps": float("nan")},
        {"chunk_views": 8, "accumulated_views": 4},
        {"chunk_views": 6, "accumulated_views": 5},
    ],
)
def test_online_stream_chunk_request_rejects_non_finite_and_invalid_view_counts(
    bad_kwargs: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        OnlineStreamChunkRequest(
            asset_sha256=SHA_STREAM,
            **bad_kwargs,
        )


@pytest.mark.parametrize(
    "field_name",
    [
        "reprojection_error_px",
        "metric_scale_variance_pct",
        "viewport_fps",
    ],
)
@pytest.mark.parametrize(
    "raw_literal",
    ["Infinity", "-Infinity", "NaN", "1e309", "-1e309"],
)
def test_http_stream_chunk_raw_non_finite_floats_return_422(
    field_name: str,
    raw_literal: str,
) -> None:
    client = TestClient(create_app(), raise_server_exceptions=False)
    body = f'{{"asset_sha256": "{SHA_STREAM}", "{field_name}": {raw_literal}}}'
    response = client.post(
        "/v1/spatial/stream-chunk",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    payload = response.json()
    assert isinstance(payload.get("detail"), list) and len(payload["detail"]) >= 1

