"""FastAPI TestClient integration tests covering every REST endpoint, SSE stream, WS 50 Hz, and JSON Schemas."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import shutil
import sqlite3
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import httpx
import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from PIL import Image
from starlette.websockets import WebSocketDisconnect

from apps.api.main import REFLEX_TICK_SECONDS, RouteBearerAuthMiddleware, create_app
from packages.core.crypto import compute_bundle_sha256, sha256_bytes, verify_evidence_bundle
from packages.core.service_identity import ServicePrincipalRegistry
from packages.observability.tracing import configure_request_tracing
from packages.products.reflex import ReflexController
from tests.helpers import (
    spatial_transform_digest,
    upload_calibration_evidence,
    valid_spatial_contract,
)

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "specs" / "contracts"
EVIDENCE_SCHEMA = json.loads(
    (CONTRACTS_DIR / "evidence-bundle.schema.json").read_text(encoding="utf-8")
)
WS_TELEMETRY_SCHEMA = json.loads(
    (CONTRACTS_DIR / "ws-telemetry.schema.json").read_text(encoding="utf-8")
)


def test_fleet_spatial_contract_schema_digests_are_pinned() -> None:
    expected = {
        "canonical-evidence-bundle.schema.json": "0b2410afb3c4acf0bb7ca78d7a93837c1f089d9d13bec1dc5e2128511ee0ff62",
        "fleet-spatial-v1.schema.json": "73ffa4743e2bbbf6e534d56600ae3a1811357bc7828e8b7212796e3ac041c2ba",
        "fleet-spatial-v2.schema.json": "2a3ef6b7f9e5bf7f9959b0ec0a2a1fa9fa79f414228039cadb24bc4902aeff08",
    }
    for filename, digest in expected.items():
        assert hashlib.sha256((CONTRACTS_DIR / filename).read_bytes()).hexdigest() == digest
    openapi = yaml.safe_load((CONTRACTS_DIR / "openapi.yaml").read_text(encoding="utf-8"))
    image_auth = openapi["components"]["securitySchemes"]["ImageAdapterBearerAuth"]
    assert "SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS" in image_auth["description"]
    upload = openapi["paths"]["/v1/assets/upload"]["post"]
    runtime_upload = create_app("mock", "sqlite:///:memory:").openapi()["paths"]["/v1/assets/upload"][
        "post"
    ]
    assert "128 MiB" in upload["description"]
    assert "130 MiB" in upload["description"]
    for status_code in ("400", "413"):
        assert status_code in upload["responses"]
        assert status_code in runtime_upload["responses"]


def test_canonical_evidence_bundle_schema_accepts_sightline_provenance() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[2]
        / "specs"
        / "fixtures"
        / "verify_medical_claim_bundle.json"
    )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    shared_schema = json.loads(
        (CONTRACTS_DIR / "canonical-evidence-bundle.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(instance=fixture, schema=shared_schema)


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
        "meaning_review_available": False,
    }
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_strict_route_auth_perimeter_covers_api_except_explicit_public_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "route-perimeter-test-secret-" + "x" * 32
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv("SIGHTLINE_API_ACCESS_TOKEN", token)
    client = TestClient(create_app("mock", database_url="sqlite:///:memory:"))

    assert client.get("/v1/health").status_code == 200
    assert client.get("/v1/research/trace/spatial").status_code == 200
    preflight = client.options(
        "/v1/runs",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    for path in ("/v1/runs", "/v1/assets"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"

    response = client.get("/v1/runs", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert client.get("/v1/research/trace/not-a-product").status_code == 422
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/v1/reflex/stream"):
            pass
    assert closed.value.code == 4401
    with client.websocket_connect(
        "/v1/reflex/stream", headers={"Authorization": f"Bearer {token}"}
    ) as websocket:
        assert websocket.receive_json()["safety_state"] == "NOMINAL"


def test_production_profile_defaults_to_tenant_principal_route_auth(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    invalid_runtime_db = tmp_path / "invalid-runtime-must-not-initialize.sqlite"
    monkeypatch.setenv("SIGHTLINE_RUNTIME_ENVIRONMENT", "production-ish")
    with pytest.raises(RuntimeError, match="must be development, test, or production"):
        create_app("mock", database_url=f"sqlite:///{invalid_runtime_db}")
    assert not invalid_runtime_db.exists()

    monkeypatch.setenv("SIGHTLINE_RUNTIME_ENVIRONMENT", "production")
    monkeypatch.delenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", raising=False)
    monkeypatch.delenv("SIGHTLINE_API_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("SIGHTLINE_API_SERVICE_PRINCIPALS", raising=False)
    database_path = tmp_path / "must-not-initialize.sqlite"
    with pytest.raises(RuntimeError, match="requires SIGHTLINE_API_SERVICE_PRINCIPALS"):
        create_app("mock", database_url=f"sqlite:///{database_path}")
    assert not database_path.exists()

    token = "production-runs-reader-principal-" + "p" * 40
    monkeypatch.setenv(
        "SIGHTLINE_API_SERVICE_PRINCIPALS",
        json.dumps(
            [
                {
                    "principal_id": "production-runs-reader",
                    "tenant_principal_id": "tenant-production-a",
                    "capabilities": ["runs:read"],
                    "tokens": [token],
                }
            ]
        ),
    )
    client = TestClient(create_app("mock", database_url="sqlite:///:memory:"))
    assert client.get("/v1/health").status_code == 200
    assert client.get("/v1/runs").status_code == 401
    assert client.get(
        "/v1/runs", headers={"Authorization": f"Bearer {token}"}
    ).status_code == 200

    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "false")
    with pytest.raises(RuntimeError, match="Production runtime cannot disable"):
        create_app("mock", database_url="sqlite:///:memory:")


def test_strict_route_auth_perimeter_denies_every_registered_private_http_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "route-audit-test-secret-" + "x" * 32
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv("SIGHTLINE_API_ACCESS_TOKEN", token)
    app = create_app("mock", database_url="sqlite:///:memory:")
    client = TestClient(app)
    checked = 0

    for route in app.routes:
        path_template = getattr(route, "path", "")
        methods = getattr(route, "methods", None)
        if not path_template.startswith("/v1/"):
            continue
        path = "/".join(
            "audit-placeholder" if segment.startswith("{") and segment.endswith("}") else segment
            for segment in path_template.split("/")
        )
        if methods is None:
            with pytest.raises(WebSocketDisconnect) as closed:
                with client.websocket_connect(path):
                    pass
            assert closed.value.code == 4401, f"WebSocket route escaped perimeter: {path}"
            checked += 1
            continue
        for method in methods:
            if method == "OPTIONS":
                continue
            response = client.request(method, path)
            if method == "GET" and (
                path == "/v1/health" or path.startswith("/v1/research/trace/")
            ):
                assert response.status_code != 401, f"public route unexpectedly denied: {method} {path}"
            else:
                assert response.status_code == 401, f"private route escaped perimeter: {method} {path}"
                checked += 1

    assert checked >= 20


def test_scoped_route_principals_enforce_server_bound_tenant_and_capability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant_a_token = "route-tenant-a-service-token-" + "a" * 32
    tenant_b_token = "route-tenant-b-service-token-" + "b" * 32
    principals = [
        {
            "principal_id": "tenant-a-reader",
            "tenant_principal_id": "tenant-a",
            "capabilities": ["runs:read"],
            "tokens": [tenant_a_token],
        },
        {
            "principal_id": "tenant-b-studio",
            "tenant_principal_id": "tenant-b",
            "capabilities": ["product:studio:execute"],
            "tokens": [tenant_b_token],
        },
    ]
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.delenv("SIGHTLINE_API_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("SIGHTLINE_API_SERVICE_PRINCIPALS", json.dumps(principals))
    client = TestClient(create_app("mock", database_url="sqlite:///:memory:"))

    assert client.get("/v1/runs", headers={"Authorization": f"Bearer {tenant_a_token}"}).status_code == 200
    wrong_capability = client.get(
        "/v1/runs",
        headers={"Authorization": f"Bearer {tenant_b_token}", "X-Tenant-ID": "tenant-a"},
    )
    assert wrong_capability.status_code == 403
    unclassified = client.post(
        "/v1/new-product/execute",
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert unclassified.status_code == 403
    assert client.get("/v1/health").status_code == 200



def test_scoped_run_reads_hide_other_tenant_history(monkeypatch: pytest.MonkeyPatch) -> None:
    token_a = "tenant-a-run-reader-token-" + "a" * 32
    token_b = "tenant-b-run-reader-token-" + "b" * 32
    principals = [
        {"principal_id": "tenant-a-reader", "tenant_principal_id": "tenant-a", "capabilities": ["runs:read"], "tokens": [token_a]},
        {"principal_id": "tenant-b-reader", "tenant_principal_id": "tenant-b", "capabilities": ["runs:read"], "tokens": [token_b]},
    ]
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.delenv("SIGHTLINE_API_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("SIGHTLINE_API_SERVICE_PRINCIPALS", json.dumps(principals))
    app = create_app("mock", database_url="sqlite:///:memory:")
    client = TestClient(app)
    bundle = {
        "run_id": "tenant-a-private-run", "bundle_sha256": "a" * 64,
        "input_sha256": "b" * 64, "model_id": "test-model", "params_hash": "c" * 64,
        "gate_status": "GATED_BLOCKED", "review_status": "draft_awaiting_meaning_review", "claims_allowed": False,
    }
    app.state.storage.save_run(
        run_id=bundle["run_id"], product="verify", worker_mode="mock", bundle=bundle,
        response_payload={"evidence_bundle": bundle}, tenant_principal_id="tenant-a",
    )
    response_a = client.get("/v1/runs", headers={"Authorization": f"Bearer {token_a}"})
    response_b = client.get("/v1/runs", headers={"Authorization": f"Bearer {token_b}"})
    assert response_a.status_code == response_b.status_code == 200
    assert response_a.json()["total"] == 1
    assert response_b.json()["total"] == 0
    hidden = client.get(
        f"/v1/runs/{bundle['run_id']}", headers={"Authorization": f"Bearer {token_b}"}
    )
    assert hidden.status_code == 404


def test_route_middleware_propagates_configured_tenant_not_caller_header() -> None:
    token = "route-principal-propagation-secret-" + "p" * 32
    registry = ServicePrincipalRegistry.from_json(
        json.dumps(
            [
                {
                    "principal_id": "tenant-b-reader",
                    "tenant_principal_id": "tenant-b",
                    "capabilities": ["runs:read"],
                    "tokens": [token],
                }
            ]
        )
    )

    class PrincipalCapture:
        captured: dict[str, Any] | None = None

        async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
            self.captured = scope["state"]["verified_service_principal"]

    inner = PrincipalCapture()
    middleware = RouteBearerAuthMiddleware(
        inner, token=None, principal_registry=registry
    )
    scope: dict[str, Any] = {
        "type": "http",
        "method": "GET",
        "path": "/v1/runs",
        "headers": [
            (b"authorization", f"Bearer {token}".encode()),
            (b"x-tenant-id", b"tenant-a"),
        ],
    }

    async def send(_message: dict[str, Any]) -> None:
        return None

    asyncio.run(middleware(scope, lambda: None, send))
    assert inner.captured is not None
    assert inner.captured["tenant_principal_id"] == "tenant-b"
    assert inner.captured["principal_id"] == "tenant-b-reader"


def test_asset_registration_and_pixel_derivation_are_tenant_scoped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tenant_a_token = "tenant-a-asset-service-token-" + "a" * 32
    tenant_b_token = "tenant-b-asset-service-token-" + "b" * 32
    principals = [
        {
            "principal_id": f"{tenant}-asset-service",
            "tenant_principal_id": tenant,
            "capabilities": [
                "assets:write",
                "spatial:derive",
                "runs:read",
                "product:studio:execute",
                "product:flywheel:execute",
                "product:edge:execute",
            ],
            "tokens": [token],
        }
        for tenant, token in (("tenant-a", tenant_a_token), ("tenant-b", tenant_b_token))
    ]
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.delenv("SIGHTLINE_API_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", raising=False)
    monkeypatch.setenv("SIGHTLINE_API_SERVICE_PRINCIPALS", json.dumps(principals))
    app = create_app("mock", database_url="sqlite:///:memory:", cas_dir=tmp_path / "tenant-cas")
    client = TestClient(app)

    metadata_only = client.post(
        "/v1/assets",
        json={
            "media_type": "image",
            "payload_sha256": sha256_bytes(b"metadata-only asset"),
            "storage_uri": "s3://shared/known-digest",
            "c2pa_verified": True,
        },
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert metadata_only.status_code == 409

    image = Image.new("RGB", (16, 12), (30, 60, 90))
    image_bytes = io.BytesIO()
    image.save(image_bytes, format="PNG")
    uploaded = client.post(
        "/v1/assets/upload",
        files={"file": ("tenant-a.png", image_bytes.getvalue(), "image/png")},
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert uploaded.status_code == 201
    source_sha256 = uploaded.json()["payload_sha256"]
    request_payload = {
        "source_asset_sha256": source_sha256,
        "crop_xyxy": [0, 0, 16, 12],
        "resized_pixel_dimensions": [8, 6],
    }

    denied = client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert denied.status_code == 404

    derived = client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert derived.status_code == 200
    assert derived.json()["source_asset_sha256"] == source_sha256

    studio_payload = {
        "asset_sha256": source_sha256,
        "prompt": "Describe the captured scene",
        "steps": 8,
        "attention_mode": "attention_surgery_hybrid",
    }
    own_input = client.post(
        "/v1/studio/generate",
        json=studio_payload,
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert own_input.status_code == 200
    cross_tenant_input = client.post(
        "/v1/studio/generate",
        json=studio_payload,
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert cross_tenant_input.status_code == 404
    assert cross_tenant_input.json()["detail"] == "Input asset is not available to this tenant."

    tenant_b_upload = client.post(
        "/v1/assets/upload",
        files={"file": ("tenant-b.png", image_bytes.getvalue(), "image/png")},
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert tenant_b_upload.status_code == 201
    assert tenant_b_upload.json()["payload_sha256"] == source_sha256

    own_input_b = client.post(
        "/v1/studio/generate",
        json=studio_payload,
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert own_input_b.status_code == 200
    bundle_a = own_input.json()["evidence_bundle"]
    bundle_b = own_input_b.json()["evidence_bundle"]
    assert bundle_a["params_hash"] == bundle_b["params_hash"]
    assert bundle_a["run_id"] != bundle_b["run_id"]
    assert bundle_a["bundle_sha256"] != bundle_b["bundle_sha256"]
    cross_tenant_run = client.get(
        f"/v1/runs/{bundle_a['run_id']}",
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert cross_tenant_run.status_code == 404

    flywheel_payload = {"asset_sha256": source_sha256, "view_count": 24}
    flywheel_a = client.post(
        "/v1/flywheel/chain",
        json=flywheel_payload,
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    flywheel_b = client.post(
        "/v1/flywheel/chain",
        json=flywheel_payload,
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert flywheel_a.status_code == flywheel_b.status_code == 200
    steps_a = flywheel_a.json()["steps"]
    steps_b = flywheel_b.json()["steps"]
    assert len(steps_a) == len(steps_b) == 4
    for step_a, step_b in zip(steps_a, steps_b, strict=True):
        assert step_a["run_id"] != step_b["run_id"]
        assert step_a["bundle_sha256"] != step_b["bundle_sha256"]
        assert verify_evidence_bundle(step_a["evidence_bundle"]) == (True, [])
        assert verify_evidence_bundle(step_b["evidence_bundle"]) == (True, [])

    edge_payload = {
        "device_id": "edge-npu-07",
        "modality": "sar_backscatter",
        "tta_drift_score": 0.34,
        "quantization_precision": "INT4",
        "accuracy_delta_pct": 1.1,
    }
    edge_a = client.post(
        "/v1/edge/tta-heartbeat",
        json=edge_payload,
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    edge_b = client.post(
        "/v1/edge/tta-heartbeat",
        json=edge_payload,
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    )
    assert edge_a.status_code == edge_b.status_code == 200
    edge_bundle_a = edge_a.json()["evidence_bundle"]
    edge_bundle_b = edge_b.json()["evidence_bundle"]
    assert edge_bundle_a["params_hash"] == edge_bundle_b["params_hash"]
    assert edge_bundle_a["run_id"] != edge_bundle_b["run_id"]
    assert edge_bundle_a["bundle_sha256"] != edge_bundle_b["bundle_sha256"]
    assert verify_evidence_bundle(edge_bundle_a) == (True, [])
    assert verify_evidence_bundle(edge_bundle_b) == (True, [])
    assert client.get(
        f"/v1/runs/{edge_bundle_a['run_id']}",
        headers={"Authorization": f"Bearer {tenant_b_token}"},
    ).status_code == 404

    cas_path = app.state.cas_store.get_path(source_sha256, tenant_principal_id="tenant-a")
    assert cas_path is not None
    cas_path.write_bytes(b"tampered bytes")
    corrupt_input = client.post(
        "/v1/studio/generate",
        json=studio_payload,
        headers={"Authorization": f"Bearer {tenant_a_token}"},
    )
    assert corrupt_input.status_code == 422
    assert corrupt_input.json()["detail"] == "Input asset failed content-address verification."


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


def test_sqlite_and_cas_backup_restore_preserves_verified_evidence_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Restore CAS, reviewed evidence, consent, and admitted dataset history together."""
    reviewer_token = "restore-reviewer-credential-" + "r" * 40
    controller_token = "restore-controller-credential-" + "c" * 40
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv(
        "SIGHTLINE_API_SERVICE_PRINCIPALS",
        json.dumps(
            [
                {
                    "principal_id": "restore-controller",
                    "tenant_principal_id": "restore-tenant",
                    "capabilities": [
                        "assets:write",
                        "product:verify:execute",
                        "meaning_review:decide",
                        "runs:read",
                        "learning:consent",
                        "learning:dataset:admit",
                        "learning:dataset:read",
                        "learning:evaluation:record",
                        "learning:evaluation:read",
                    ],
                    "tokens": [controller_token],
                }
            ]
        ),
    )
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"restore-reviewer": [reviewer_token]}),
    )
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEW_TOKEN", raising=False)
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEWER_ID", raising=False)
    source_db = tmp_path / "source" / "sightline.db"
    source_cas = tmp_path / "source" / "cas"
    source_db.parent.mkdir(parents=True)
    source_client = TestClient(
        create_app("mock", f"sqlite:///{source_db}", cas_dir=source_cas)
    )
    controller_headers = {"Authorization": f"Bearer {controller_token}"}
    payload = b"sightline durable evidence recovery fixture"
    uploaded = source_client.post(
        "/v1/assets/upload",
        files={"file": ("evidence.bin", payload, "application/octet-stream")},
        data={"media_type": "image", "c2pa_verified": "true"},
        headers=controller_headers,
    )
    assert uploaded.status_code == 201
    digest = sha256_bytes(payload)
    assert uploaded.json()["payload_sha256"] == digest

    verify_response = source_client.post(
        "/v1/verify/query",
        json={"asset_sha256": digest, "question": "Check the archived evidence fixture."},
        headers=controller_headers,
    )
    assert verify_response.status_code == 200
    verify_events = [
        (
            frame.partition("\n")[0].removeprefix("event: "),
            json.loads(frame.partition("data: ")[2]),
        )
        for frame in verify_response.text.split("\n\n")
        if frame.strip()
    ]
    bundle = next(data for event, data in verify_events if event == "bundle")
    grounded_claim = next(
        data
        for event, data in verify_events
        if event == "claim" and data["swap_test_pass"]
    )
    review_response = source_client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json={
            "bundle_sha256": bundle["bundle_sha256"],
            "claim_id": grounded_claim["claim_id"],
            "decision": "approve",
            "rationale": "Restoration fixture has a passing grounded claim.",
        },
        headers={
            **controller_headers,
            "X-Meaning-Review-Credential": f"Bearer {reviewer_token}",
            "Idempotency-Key": "backup-restore-review-001",
        },
    )
    assert review_response.status_code == 200
    receipt = review_response.json()["review_receipt"]

    consent_response = source_client.post(
        "/v2/learning/consents",
        json={
            "consent_id": "backup-restore-consent-001",
            "bundle_sha256": bundle["bundle_sha256"],
            "claim_id": grounded_claim["claim_id"],
            "use_scope": "calibration",
            "purpose": "Calibrate recovery fixture",
            "policy_revision": "recovery-policy-v1",
            "data_handling_policy": {
                "legal_basis_reference": "controller-record:restore-fixture",
                "allowed_use_scopes": ["calibration"],
                "source_categories": ["source_image", "grounded_claim"],
                "retention_anchor": "asset_registered_at",
                "retention_days": 90,
                "expiry_action": "block_future_learning_use",
                "redaction_profile_sha256": "c" * 64,
                "differential_privacy_profile_sha256": "d" * 64,
            },
        },
        headers={**controller_headers, "Idempotency-Key": "backup-restore-consent-key-001"},
    )
    assert consent_response.status_code == 200, consent_response.text
    consent_grant = consent_response.json()["event"]
    admission_response = source_client.post(
        "/v2/learning/datasets/recovery-dataset/revisions",
        json={"consent_id": "backup-restore-consent-001"},
        headers={**controller_headers, "Idempotency-Key": "backup-restore-dataset-key-001"},
    )
    assert admission_response.status_code == 200, admission_response.text
    admitted_revision = admission_response.json()["revision"]
    assert admitted_revision["source"]["consent_event_sha256"] == consent_grant["event_sha256"]
    evaluation_response = source_client.post(
        "/v1/learning/evaluations",
        json={
            "evaluation_id": "backup-restore-evaluation-001",
            "dataset_id": "recovery-dataset",
            "dataset_revision_sha256": admitted_revision["manifest_sha256"],
            "candidate_model_sha256": "d" * 64,
            "baseline_model_sha256": "e" * 64,
            "suite_revision": "restore-suite-v1",
            "runner_image_sha256": "f" * 64,
            "gate_results": [
                {
                    "invariant_id": invariant_id,
                    "passed": True,
                    "gate_status": "PASS",
                    "metric_digest": "a" * 64,
                }
                for invariant_id in range(1, 9)
            ],
            "decision": "PASS",
            "created_at": "2026-12-05T13:00:00Z",
        },
        headers=controller_headers,
    )
    assert evaluation_response.status_code == 200, evaluation_response.text
    evaluation_result = evaluation_response.json()["evaluation"]
    revoke_response = source_client.post(
        "/v1/learning/consents/backup-restore-consent-001/revoke",
        headers={**controller_headers, "Idempotency-Key": "backup-restore-revoke-key-001"},
    )
    assert revoke_response.status_code == 200, revoke_response.text

    # SQLite online backup captures committed rows even when the live DB uses WAL.
    clean_db = tmp_path / "clean-restore" / "sightline.db"
    clean_db.parent.mkdir(parents=True)
    with sqlite3.connect(source_db) as source, sqlite3.connect(clean_db) as backup:
        source.backup(backup)
    clean_cas = tmp_path / "clean-restore" / "cas"
    shutil.copytree(source_cas, clean_cas)

    # A damaged blob must fail closed; the clean coordinated snapshot must recover it.
    bad_cas = tmp_path / "damaged-restore" / "cas"
    shutil.copytree(clean_cas, bad_cas)
    damaged_blob = next(bad_cas.rglob(digest))
    damaged_blob.write_bytes(b"corrupted evidence")
    damaged_app = create_app(
        "mock",
        f"sqlite:///{clean_db}",
        cas_dir=bad_cas,
    )
    with pytest.raises(ValueError, match="integrity"):
        damaged_app.state.cas_store.get_bytes(digest, tenant_principal_id="restore-tenant")

    restored_app = create_app(
        "mock",
        f"sqlite:///{clean_db}",
        cas_dir=clean_cas,
    )
    record = restored_app.state.asset_store.get(digest, tenant_principal_id="restore-tenant")
    assert record is not None
    assert record.payload_sha256 == digest
    assert restored_app.state.cas_store.get_bytes(digest, tenant_principal_id="restore-tenant") == payload
    restored_client = TestClient(restored_app)
    restored_detail = restored_client.get(
        f"/v1/runs/{bundle['run_id']}", headers=controller_headers
    )
    assert restored_detail.status_code == 200
    detail = restored_detail.json()
    assert detail["evidence_bundle"]["bundle_sha256"] == bundle["bundle_sha256"]
    assert detail["grounded_claims"]
    assert detail["meaning_reviews"] == [receipt]
    restored_consent = restored_client.get(
        "/v1/learning/consents/backup-restore-consent-001", headers=controller_headers
    )
    assert restored_consent.status_code == 200, restored_consent.text
    assert restored_consent.json()["active"] is False
    assert [event["event_type"] for event in restored_consent.json()["events"]] == [
        "grant",
        "revoke",
    ]
    restored_dataset = restored_client.get(
        "/v2/learning/datasets/recovery-dataset/revisions", headers=controller_headers
    )
    assert restored_dataset.status_code == 200, restored_dataset.text
    assert restored_dataset.json()["revisions"] == [admitted_revision]
    restored_evaluation = restored_client.get(
        "/v1/learning/evaluations/backup-restore-evaluation-001", headers=controller_headers
    )
    assert restored_evaluation.status_code == 200, restored_evaluation.text
    assert restored_evaluation.json()["evaluation"] == evaluation_result
    blocked_admission = restored_client.post(
        "/v2/learning/datasets/recovery-dataset/revisions",
        json={"consent_id": "backup-restore-consent-001"},
        headers={
            **controller_headers,
            "Idempotency-Key": "backup-restore-dataset-key-002",
        },
    )
    assert blocked_admission.status_code == 409


def test_spatial_pixel_grid_adapter_binds_real_processed_bytes_to_transform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    previous_adapter_token = "retiring-image-adapter-credential-" + "r" * 40
    review_token = "meaning-review-credential-" + "m" * 40
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS", previous_adapter_token)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", review_token)
    app = create_app(
        "mock",
        database_url="sqlite:///:memory:",
        cas_dir=tmp_path / "cas",
        image_adapter_token="test-image-adapter-token",
    )
    client = TestClient(app)
    adapter_headers = {"Authorization": "Bearer test-image-adapter-token"}
    capture = Image.new("RGB", (80, 60), (20, 40, 60))
    capture_bytes = io.BytesIO()
    capture.save(capture_bytes, format="PNG")
    uploaded = client.post(
        "/v1/assets/upload",
        files={"file": ("capture.png", capture_bytes.getvalue(), "image/png")},
        data={"media_type": "image", "c2pa_verified": "true"},
    )
    assert uploaded.status_code == 201
    source_sha = uploaded.json()["payload_sha256"]

    request_payload = {
        "source_asset_sha256": source_sha,
        "crop_xyxy": [10, 5, 70, 45],
        "resized_pixel_dimensions": [30, 20],
        "clockwise_quarter_turns": 1,
    }
    unauthenticated = client.post("/v1/spatial/derive-pixel-grid", json=request_payload)
    assert unauthenticated.status_code == 401
    assert unauthenticated.headers["www-authenticate"] == "Bearer"
    cross_capability = client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
        headers={"Authorization": f"Bearer {review_token}"},
    )
    assert cross_capability.status_code == 401
    unavailable_client = TestClient(
        create_app("mock", database_url="sqlite:///:memory:", cas_dir=tmp_path / "unconfigured-cas")
    )
    unavailable = unavailable_client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
    )
    assert unavailable.status_code == 503

    response = client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
        headers=adapter_headers,
    )
    assert response.status_code == 200
    result = response.json()
    previous_credential_response = client.post(
        "/v1/spatial/derive-pixel-grid",
        json=request_payload,
        headers={"Authorization": f"Bearer {previous_adapter_token}"},
    )
    assert previous_credential_response.status_code == 200
    assert previous_credential_response.json()["derived_asset"]["payload_sha256"] == result[
        "derived_asset"
    ]["payload_sha256"]
    grid_sha = result["derived_asset"]["payload_sha256"]
    assert result["derived_asset"]["c2pa_verified"] is False
    provenance = result["pixel_grid_provenance"]
    assert provenance["grid_asset_sha256"] == grid_sha
    assert provenance["grid_pixel_dimensions"] == [20, 30]
    assert provenance["grid_to_capture_pixel"]["matrix"] == [
        0.0, 2.0, 10.0, -2.0, 0.0, 45.0, 0.0, 0.0, 1.0
    ]
    stored_bytes = app.state.cas_store.get_bytes(grid_sha)
    assert stored_bytes is not None
    with Image.open(io.BytesIO(stored_bytes)) as derived:
        assert derived.size == (20, 30)
        assert derived.getpixel((0, 0)) == (20, 40, 60)

    invalid = client.post(
        "/v1/spatial/derive-pixel-grid",
        json={
            "source_asset_sha256": source_sha,
            "crop_xyxy": [10, 5, 90, 45],
            "resized_pixel_dimensions": [30, 20],
        },
        headers=adapter_headers,
    )
    assert invalid.status_code == 422

    source_path = app.state.cas_store.get_path(source_sha)
    assert source_path is not None
    source_path.write_bytes(b"tampered source")
    corrupt = client.post(
        "/v1/spatial/derive-pixel-grid",
        json={
            "source_asset_sha256": source_sha,
            "crop_xyxy": [10, 5, 70, 45],
            "resized_pixel_dimensions": [30, 20],
        },
        headers=adapter_headers,
    )
    assert corrupt.status_code == 503


def test_asset_upload_rejects_oversized_file_without_persisting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("apps.api.main.MAX_ASSET_UPLOAD_BYTES", 8)
    app = create_app("mock", "sqlite:///:memory:", cas_dir=tmp_path / "cas")
    client = TestClient(app)

    response = client.post(
        "/v1/assets/upload",
        files={"file": ("oversized.bin", b"012345678", "application/octet-stream")},
        data={"media_type": "image"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Uploaded file exceeds the 128 MiB limit."
    assert app.state.asset_store.count() == 0


def test_upload_request_limit_rejects_content_length_before_body_parse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("apps.api.main.MAX_ASSET_UPLOAD_REQUEST_BYTES", 8)
    app = create_app("mock", "sqlite:///:memory:", cas_dir=tmp_path / "cas")
    client = TestClient(app)

    response = client.post(
        "/v1/assets/upload",
        files={"file": ("capture.bin", b"small file", "application/octet-stream")},
        data={"media_type": "image"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Upload request exceeds the 130 MiB limit."
    assert app.state.asset_store.count() == 0


@pytest.mark.asyncio
async def test_upload_middleware_rejects_chunked_body_before_multipart_spooling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import apps.api.main as api_main

    monkeypatch.setattr(api_main, "MAX_ASSET_UPLOAD_REQUEST_BYTES", 8)
    app = create_app("mock", "sqlite:///:memory:", cas_dir=tmp_path / "cas")
    body_chunks = [b"--b", b"oundary", b"\r\nContent-Disposition: form-data; name=\"file\""]
    chunk_index = 0

    async def multipart_stream():
        nonlocal chunk_index
        for chunk in body_chunks:
            chunk_index += 1
            yield chunk

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/v1/assets/upload",
            content=multipart_stream(),
            headers={"Content-Type": "multipart/form-data; boundary=boundary"},
        )

    assert response.status_code == 413
    assert response.json()["detail"] == "Upload request exceeds the 130 MiB limit."
    assert app.state.asset_store.count() == 0
    assert chunk_index == 2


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

    capture_sha = sha256_bytes(b"raw-camera-capture")
    derived_grid_sha = sha256_bytes(b"cropped-and-resized-grid")
    calibration_sha = upload_calibration_evidence(client)
    v2_contract = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=derived_grid_sha,
        calibration_evidence_sha256=calibration_sha,
    )
    v2_response = client.post(
        "/v1/spatial/reconstruct",
        json={
            "asset_sha256": derived_grid_sha,
            "view_count": 24,
            "spatial_contract": v2_contract,
        },
    )
    assert v2_response.status_code == 200
    v2_data = v2_response.json()
    assert v2_data["gate_status"] == "PASS"
    v2_bundle = v2_data["evidence_bundle"]
    assert v2_bundle["spatial_contract"]["calibration_evidence_sha256"]
    assert v2_bundle["spatial_contract"]["pixel_grid_provenance"]["grid_asset_sha256"] == derived_grid_sha
    v2_schema = json.loads(
        (CONTRACTS_DIR / "fleet-spatial-v2.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(v2_bundle["spatial_contract"], v2_schema)
    assert verify_evidence_bundle(v2_bundle)[0] is True

    bad_grid = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=sha256_bytes(b"not-the-requested-grid"),
    )
    bad_grid_response = client.post(
        "/v1/spatial/reconstruct",
        json={
            "asset_sha256": derived_grid_sha,
            "view_count": 24,
            "spatial_contract": bad_grid,
        },
    )
    assert bad_grid_response.status_code == 422

    # Second identical call hits deterministic DAG cache
    r_cached = client.post("/v1/spatial/reconstruct", json=request_payload)
    assert r_cached.status_code == 200
    assert r_cached.json()["cache_hit"] is True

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


def test_action_grade_graphics_handoff_requires_spatial_contract_v2() -> None:
    client = TestClient(create_app("mock", database_url="sqlite:///:memory:"))
    asset_sha = sha256_bytes(b"legacy-spatial-contract")
    response = client.post(
        "/v1/flywheel/graphics-chain",
        json={
            "asset_sha256": asset_sha,
            "view_count": 24,
            "spatial_contract": valid_spatial_contract(asset_sha),
        },
    )
    assert response.status_code == 409
    assert "fleet-spatial-v2" in response.json()["detail"]


def test_lumen_graphics_gate_breach_propagates_to_reflex_safe_hold(monkeypatch) -> None:
    """A blocked, valid Lumen child must interlock Sightline Reflex before it advances."""
    import apps.api.main as api_main

    class FakeLumenResponse:
        def __init__(self, chain: dict[str, Any]) -> None:
            self._chain = chain

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._chain

    captured_traceparents: list[str] = []

    class FakeLumenClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]):
            assert url == "https://lumen-startup.internal.example/v1/interop/sightline-graphics-chain"
            assert headers["Authorization"] == "Bearer startup-interservice-token"
            captured_traceparents.append(headers["traceparent"])
            source = json["sightline_bundle"]
            products = ["surface", "contact", "shader", "motion", "twin"]
            previous = source["bundle_sha256"]
            steps: list[dict[str, Any]] = []
            lineage = [previous]
            for product in products:
                bundle: dict[str, Any] = {
                    "schema_version": "1.0.0",
                    "run_id": f"run-{product}-fault-fixture",
                    "product": product,
                    "input_sha256": source["input_sha256"],
                    "fundamental_limit": "information",
                    "model_id": f"lumen-test-{product}",
                    "params_hash": "b" * 64,
                    "c2pa_verified": True,
                    "gate_status": "GATED_BLOCKED" if product == "surface" else "PASS",
                    "review_status": "draft_awaiting_meaning_review",
                    "claims_allowed": False,
                    "cvpr_trace": {"pillar": "test", "subtheme": "test", "lab_receipt": "tests/fault"},
                    "parent_bundle_sha256": previous,
                }
                bundle["bundle_sha256"] = compute_bundle_sha256(bundle)
                steps.append(
                    {
                        "product": product,
                        "bundle_sha256": bundle["bundle_sha256"],
                        "parent_bundle_sha256": previous,
                        "gate_status": bundle["gate_status"],
                        "evidence_bundle": bundle,
                    }
                )
                previous = bundle["bundle_sha256"]
                lineage.append(previous)
            return FakeLumenResponse(
                {
                    "source_bundle_sha256": source["bundle_sha256"],
                    "lineage": lineage,
                    "steps": steps,
                    "gate_status": "GATED_BLOCKED",
                }
            )

    monkeypatch.setenv("LUMEN_GRAPHICS_API_URL", "https://lumen-startup.internal.example")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "startup-interservice-token")
    monkeypatch.setattr(api_main.httpx, "AsyncClient", lambda **_kwargs: FakeLumenClient())
    app = create_app("mock", database_url="sqlite:///:memory:")
    # Runtime environment changes must not bypass the startup transport/credential decision.
    monkeypatch.setenv("LUMEN_GRAPHICS_API_URL", "http://redirected.internal.example")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "rotated-after-startup-token")
    exporter = InMemorySpanExporter()
    shutdown = configure_request_tracing(app, "sightline-graphics-chain-test", exporter=exporter)
    assert shutdown is not None
    client = TestClient(app)
    asset_sha = sha256_bytes(b"lumen-gate-fault-propagation")
    calibration_sha = upload_calibration_evidence(client)
    response = client.post(
        "/v1/flywheel/graphics-chain",
        json={
            "asset_sha256": asset_sha,
            "view_count": 24,
            "spatial_contract": valid_spatial_contract(
                asset_sha,
                contract_version="fleet-spatial-v2",
                grid_asset_sha256=asset_sha,
                calibration_evidence_sha256=calibration_sha,
            ),
        },
    )
    assert response.status_code == 200, response.text
    chain = response.json()
    assert chain["lineage_verified"] is True
    assert chain["gate_status"] == "SAFE_HOLD"
    reflex = next(step for step in chain["steps"] if step["product"] == "reflex")
    assert reflex["gate_status"] == "SAFE_HOLD"
    assert reflex["evidence_bundle"]["metrics"]["safe_hold_triggered"] is True
    assert all(
        not claim["claims_allowed"]
        for claim in next(step for step in chain["steps"] if step["product"] == "verify")["evidence_bundle"]["grounded_claims"]
    )
    stage_spans = {}
    for span in exporter.get_finished_spans():
        if span.name != "pipeline.stage":
            continue
        assert span.attributes is not None
        stage_spans[str(span.attributes["fleet.stage"])] = span
    assert set(stage_spans) == {"spatial", "lumen", "reflex", "shield", "verify"}
    assert all(
        span.attributes is not None and span.attributes["fleet.outcome"] == "completed"
        for span in stage_spans.values()
    )
    assert stage_spans["lumen"].attributes is not None
    assert stage_spans["lumen"].attributes["fleet.gate.status"] == "SAFE_HOLD"
    assert len(captured_traceparents) == 1
    traceparent_parts = captured_traceparents[0].split("-")
    assert len(traceparent_parts) == 4
    assert traceparent_parts[2] == f"{stage_spans['lumen'].context.span_id:016x}"
    assert stage_spans["reflex"].attributes is not None
    assert stage_spans["reflex"].attributes["fleet.gate.status"] == "SAFE_HOLD"
    for span in stage_spans.values():
        assert span.start_time is not None and span.end_time is not None
        assert span.end_time >= span.start_time
        assert span.attributes is not None
        assert set(span.attributes) <= {"fleet.stage", "fleet.outcome", "fleet.gate.status"}
    shutdown()


def test_graphics_trace_marks_lumen_transport_error_without_exposing_details(monkeypatch) -> None:
    import apps.api.main as api_main

    class FailingLumenClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            raise httpx.ConnectError("DO_NOT_EXPORT_INTERNAL_ENDPOINT")

    monkeypatch.setenv("LUMEN_INTEROP_TOKEN", "test-interservice-secret")
    monkeypatch.setattr(api_main.httpx, "AsyncClient", lambda **_kwargs: FailingLumenClient())
    app = create_app("mock", database_url="sqlite:///:memory:")
    exporter = InMemorySpanExporter()
    shutdown = configure_request_tracing(app, "sightline-graphics-error-test", exporter=exporter)
    assert shutdown is not None
    client = TestClient(app)
    asset_sha = sha256_bytes(b"lumen-trace-error")
    calibration_sha = upload_calibration_evidence(client)
    response = client.post(
        "/v1/flywheel/graphics-chain",
        json={
            "asset_sha256": asset_sha,
            "view_count": 24,
            "spatial_contract": valid_spatial_contract(
                asset_sha,
                contract_version="fleet-spatial-v2",
                grid_asset_sha256=asset_sha,
                calibration_evidence_sha256=calibration_sha,
            ),
        },
    )
    assert response.status_code == 502
    assert response.json()["detail"] == "Lumen graphics handoff failed."
    assert "DO_NOT_EXPORT_INTERNAL_ENDPOINT" not in response.text
    spans = exporter.get_finished_spans()
    stages = {}
    for span in spans:
        if span.name != "pipeline.stage":
            continue
        assert span.attributes is not None
        stages[str(span.attributes["fleet.stage"])] = span
    assert stages["spatial"].attributes is not None
    assert stages["lumen"].attributes is not None
    assert stages["spatial"].attributes["fleet.outcome"] == "completed"
    assert stages["lumen"].attributes["fleet.outcome"] == "error"
    for span in stages.values():
        assert span.start_time is not None and span.end_time is not None
        assert span.end_time >= span.start_time
        assert span.attributes is not None
        assert set(span.attributes) <= {"fleet.stage", "fleet.outcome", "fleet.gate.status"}
    assert "DO_NOT_EXPORT_INTERNAL_ENDPOINT" not in repr(
        [(span.name, cast(Any, span.attributes)) for span in spans]
    )
    shutdown()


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
    assert all(c["claims_allowed"] is False for c in claim_events)
    assert any(c["swap_test_pass"] is True for c in claim_events)
    assert any(c["claims_allowed"] is False and c["swap_test_pass"] is False for c in claim_events)

    bundle = bundle_events[0]
    jsonschema.validate(bundle, EVIDENCE_SCHEMA)
    assert verify_evidence_bundle(bundle)[0] is True
    assert bundle["review_status"] == "draft_awaiting_meaning_review"
    assert bundle["claims_allowed"] is False


def test_verify_binds_claim_boxes_to_capture_grid_through_spatial_v2() -> None:
    client = TestClient(create_app("mock"))
    capture_sha = sha256_bytes(b"capture-before-image-ops")
    grid_sha = sha256_bytes(b"cropped-resized-rotated-image")
    calibration_sha = upload_calibration_evidence(client)
    contract = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=grid_sha,
        calibration_evidence_sha256=calibration_sha,
    )
    response = client.post(
        "/v1/verify/query",
        json={
            "asset_sha256": grid_sha,
            "question": "Verify the cited object",
            "spatial_contract": contract,
        },
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    bundle = next(payload for name, payload in events if name == "bundle")
    lineage = bundle["coordinate_lineage"]
    assert lineage["capture_asset_sha256"] == capture_sha
    assert lineage["grid_asset_sha256"] == grid_sha
    assert lineage["grid_pixel_dimensions"] == [960, 540]
    claims = {claim["claim_id"]: claim for claim in bundle["grounded_claims"]}
    assert len(lineage["mapped_claims"]) == len(claims)
    for mapped in lineage["mapped_claims"]:
        assert mapped["bbox_norm_grid"] == claims[mapped["claim_id"]]["bbox_norm"]
        assert len(mapped["bbox_norm_capture"]) == 4
    jsonschema.validate(bundle, EVIDENCE_SCHEMA)
    assert verify_evidence_bundle(bundle)[0] is True


def test_v2_rejects_unregistered_untrusted_or_corrupt_calibration_evidence(
    tmp_path: Path,
) -> None:
    app = create_app(
        "mock",
        database_url="sqlite:///:memory:",
        cas_dir=tmp_path / "cas",
    )
    client = TestClient(app)
    capture_sha = sha256_bytes(b"calibration-evidence-check-capture")

    unregistered_sha = sha256_bytes(b"not-in-asset-store")
    unregistered = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=capture_sha,
        calibration_evidence_sha256=unregistered_sha,
    )
    response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": capture_sha, "view_count": 24, "spatial_contract": unregistered},
    )
    assert response.status_code == 422
    assert "registered as calibration and C2PA verified" in response.json()["detail"]

    untrusted_sha = upload_calibration_evidence(client, c2pa_verified=False)
    untrusted = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=capture_sha,
        calibration_evidence_sha256=untrusted_sha,
    )
    untrusted_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": capture_sha, "view_count": 24, "spatial_contract": untrusted},
    )
    assert untrusted_response.status_code == 422

    trusted_sha = upload_calibration_evidence(
        client,
        payload=b'{"camera":"camera-01","version":2}',
    )
    trusted_record = app.state.asset_store.get(trusted_sha)
    assert trusted_record is not None and trusted_record.c2pa_verified
    blob_path = app.state.cas_store.get_path(trusted_sha)
    assert blob_path is not None
    blob_path.write_bytes(b"tampered calibration evidence")
    corrupt = valid_spatial_contract(
        capture_sha,
        contract_version="fleet-spatial-v2",
        grid_asset_sha256=capture_sha,
        calibration_evidence_sha256=trusted_sha,
    )
    corrupt_response = client.post(
        "/v1/spatial/reconstruct",
        json={"asset_sha256": capture_sha, "view_count": 24, "spatial_contract": corrupt},
    )
    assert corrupt_response.status_code == 422
    assert "failed content-address verification" in corrupt_response.json()["detail"]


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
        frame: dict[str, Any] = ws.receive_json()
        jsonschema.validate(frame, WS_TELEMETRY_SCHEMA)
        last_frame = frame
        if predicate(frame):
            return cast(dict[str, Any], frame)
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


def test_reflex_websocket_counts_compute_time_in_50hz_tick(monkeypatch: pytest.MonkeyPatch) -> None:
    next_frame = ReflexController.next_frame

    def slow_next_frame(controller: ReflexController) -> Any:
        time.sleep(0.012)
        return next_frame(controller)

    monkeypatch.setattr(ReflexController, "next_frame", slow_next_frame)
    client = TestClient(create_app("mock"))
    with client.websocket_connect("/v1/reflex/stream") as ws:
        ws.receive_json()  # Ignore the immediate first frame while the cadence starts.
        last_frame_at = time.monotonic()
        intervals: list[float] = []
        for _ in range(10):
            ws.receive_json()
            now = time.monotonic()
            intervals.append(now - last_frame_at)
            last_frame_at = now

    # A strict per-frame wall-clock upper bound is flaky under a loaded test host.
    # The median still distinguishes a 20 ms deadline from a 20 ms wait added
    # after the injected 12 ms of work; the loose maximum catches stalled streams.
    assert statistics.median(intervals) <= 0.028, intervals
    assert max(intervals) <= 0.060, intervals


def test_reflex_websocket_stays_on_local_worker_when_gpu_mode_is_enabled() -> None:
    app = create_app("gpu", database_url="sqlite:///:memory:")
    assert app.state.worker_mode == "gpu"
    assert app.state.reflex_worker_mode == "local"
    assert app.state.flywheel_orchestrator.reflex_worker_mode == "local"
    client = TestClient(app)
    with client.websocket_connect("/v1/reflex/stream") as ws:
        frame = ws.receive_json()
        jsonschema.validate(frame, WS_TELEMETRY_SCHEMA)
        assert frame["frame_seq"] == 0
        assert REFLEX_TICK_SECONDS == 0.02
        assert frame["safety_state"] == "NOMINAL"
