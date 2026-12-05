"""Authenticated, offline HTTP tests for the GPU job control-plane slice."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from threading import Event
from typing import cast

import httpx
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.workers.gpu_job_runner import GpuJobRunner, HttpGpuQueueClient
from packages.workers.job_contract import GpuJobSpec

SUBMIT_A = "tenant-a-gpu-submitter-credential-" + "a" * 24
SUBMIT_B = "tenant-b-gpu-submitter-credential-" + "b" * 24
WORKER = "gpu-worker-credential-" + "c" * 36


def _configured_client(tmp_path: Path, monkeypatch) -> TestClient:
    service_credentials = [
        {
            "principal_id": "tenant-a-submitter",
            "capabilities": ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
            "tenant_principal_id": "tenant-a",
            "tokens": [SUBMIT_A],
        },
        {
            "principal_id": "tenant-b-submitter",
            "capabilities": ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
            "tenant_principal_id": "tenant-b",
            "tokens": [SUBMIT_B],
        },
        {
            "principal_id": "geometry-worker",
            "capabilities": ["gpu:jobs:work"],
            "tenant_principal_id": None,
            "worker_pools": ["geometry"],
            "tokens": [WORKER],
        },
    ]
    models = {
        "geometry-v3": {
            "pool": "geometry",
            "estimated_gpu_seconds": "12.5",
            "estimated_cost_usd": "0.24",
        }
    }
    material = {"version": "test-rates-v1", "models": models}
    rate_sha = hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rate_card = {**material, "sha256": rate_sha}
    budgets = [
        {
            "tenant_principal_id": tenant_id,
            "policy_revision": "test-budget-v1",
            "per_job_limit_usd": "0.50",
            "daily_limit_usd": "0.48",
            "max_active_jobs": 1,
        }
        for tenant_id in ("tenant-a", "tenant-b")
    ]
    monkeypatch.setenv("SIGHTLINE_GPU_SERVICE_CREDENTIALS", json.dumps(service_credentials))
    monkeypatch.setenv("SIGHTLINE_GPU_TENANT_BUDGETS", json.dumps(budgets))
    monkeypatch.setenv("SIGHTLINE_GPU_RATE_CARD", json.dumps(rate_card))
    app = create_app(
        "mock",
        f"sqlite:///{tmp_path / 'sightline-api.sqlite'}",
        cas_dir=tmp_path / "cas",
    )
    return TestClient(app)


def _request(input_digest: str = "a" * 64) -> dict[str, object]:
    return {
        "pool": "geometry",
        "input_sha256": input_digest,
        "model_version": "geometry-v3",
        "params_sha256": "b" * 64,
        "max_attempts": 2,
    }


def test_gpu_job_routes_enforce_identity_scope_idempotency_and_server_pricing(
    tmp_path: Path, monkeypatch
) -> None:
    client = _configured_client(tmp_path, monkeypatch)
    submit_headers = {
        "Authorization": f"Bearer {SUBMIT_A}",
        "Idempotency-Key": "scene-001",
        "X-Tenant-ID": "tenant-b",
    }
    unauthenticated = client.post("/v1/internal/gpu/jobs", json=_request(), headers={"Idempotency-Key": "scene-001"})
    assert unauthenticated.status_code == 401

    spoofed_tenant = client.post(
        "/v1/internal/gpu/jobs",
        json={**_request(), "tenant_principal_id": "tenant-b"},
        headers=submit_headers,
    )
    assert spoofed_tenant.status_code == 422
    spoofed_price = client.post(
        "/v1/internal/gpu/jobs",
        json={**_request(), "estimated_cost_usd": "0.00"},
        headers={**submit_headers, "Idempotency-Key": "price-spoof"},
    )
    assert spoofed_price.status_code == 422

    accepted = client.post("/v1/internal/gpu/jobs", json=_request(), headers=submit_headers)
    assert accepted.status_code == 200
    record = accepted.json()
    assert record["status"] == "queued"
    assert record["job"]["tenant_principal_id"] == "tenant-a"
    assert record["decision"]["estimated_cost_usd"] == "0.24"
    assert record["quote"]["rate_card_version"] == "test-rates-v1"

    replay = client.post("/v1/internal/gpu/jobs", json=_request(), headers=submit_headers)
    assert replay.status_code == 200
    assert replay.json()["job"]["job_id"] == record["job"]["job_id"]
    conflict = client.post(
        "/v1/internal/gpu/jobs",
        json=_request("d" * 64),
        headers=submit_headers,
    )
    assert conflict.status_code == 409

    other_tenant_read = client.get(
        f"/v1/internal/gpu/jobs/{record['job']['job_id']}",
        headers={"Authorization": f"Bearer {SUBMIT_B}"},
    )
    assert other_tenant_read.status_code == 404

    wrong_role_claim = client.post(
        "/v1/internal/gpu/jobs/claim",
        json={},
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert wrong_role_claim.status_code == 401

    claim = client.post(
        "/v1/internal/gpu/jobs/claim",
        json={"lease_seconds": 30},
        headers={"Authorization": f"Bearer {WORKER}"},
    )
    assert claim.status_code == 200
    assert claim.json()["status"] == "leased"
    finish = client.post(
        f"/v1/internal/gpu/jobs/{record['job']['job_id']}/finish",
        json={"lease_token": claim.json()["lease_token"], "succeeded": True},
        headers={"Authorization": f"Bearer {WORKER}"},
    )
    assert finish.status_code == 200
    assert finish.json()["status"] == "succeeded"

    telemetry = client.get(
        "/v1/internal/gpu/telemetry?sample_limit=10",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert telemetry.status_code == 200, telemetry.text
    telemetry_body = telemetry.json()
    assert telemetry_body["schema_version"] == "gpu-job-telemetry.v1"
    assert telemetry_body["tenant_principal_id"] == "tenant-a"
    assert telemetry_body["jobs_sampled"] == 1
    assert telemetry_body["succeeded_jobs"] == 1
    assert telemetry_body["attempts_started"] == 1
    assert telemetry_body["retries"] == 0
    assert telemetry_body["estimated_reserved_cost_usd"] == "0.24"
    assert telemetry_body["first_queue_wait_p50_seconds"] is not None
    assert telemetry_body["first_attempt_p95_seconds"] is not None
    other_tenant_telemetry = client.get(
        "/v1/internal/gpu/telemetry",
        headers={"Authorization": f"Bearer {SUBMIT_B}"},
    )
    assert other_tenant_telemetry.status_code == 200
    assert other_tenant_telemetry.json()["jobs_sampled"] == 0
    assert other_tenant_telemetry.json()["estimated_reserved_cost_usd"] == "0"
    assert client.get("/v1/internal/gpu/telemetry").status_code == 401
    assert client.get(
        "/v1/internal/gpu/telemetry?sample_limit=101",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    ).status_code == 422

    second_headers = {"Authorization": f"Bearer {SUBMIT_A}", "Idempotency-Key": "scene-002"}
    second = client.post("/v1/internal/gpu/jobs", json=_request("d" * 64), headers=second_headers)
    assert second.status_code == 200
    assert second.json()["status"] == "queued"
    cancel_path = f"/v1/internal/gpu/jobs/{second.json()['job']['job_id']}"
    cancelled = client.delete(cancel_path, headers={"Authorization": f"Bearer {SUBMIT_A}"})
    replay_cancel = client.delete(cancel_path, headers={"Authorization": f"Bearer {SUBMIT_A}"})
    assert cancelled.status_code == replay_cancel.status_code == 200
    assert cancelled.json()["status"] == replay_cancel.json()["status"] == "cancelled"

    third = client.post(
        "/v1/internal/gpu/jobs",
        json=_request("e" * 64),
        headers={"Authorization": f"Bearer {SUBMIT_A}", "Idempotency-Key": "scene-003"},
    )
    assert third.status_code == 200
    assert third.json()["status"] == "queued"


def test_worker_lease_check_is_scoped_and_observes_tenant_cancellation(
    tmp_path: Path, monkeypatch
) -> None:
    client = _configured_client(tmp_path, monkeypatch)
    submitted = client.post(
        "/v1/internal/gpu/jobs",
        json=_request(),
        headers={
            "Authorization": f"Bearer {SUBMIT_A}",
            "Idempotency-Key": "lease-cancel-001",
        },
    )
    job_id = submitted.json()["job"]["job_id"]
    claim = client.post(
        "/v1/internal/gpu/jobs/claim",
        json={"lease_seconds": 30},
        headers={"Authorization": f"Bearer {WORKER}"},
    )
    token = claim.json()["lease_token"]
    check_path = f"/v1/internal/gpu/jobs/{job_id}/lease/check"
    worker_headers = {"Authorization": f"Bearer {WORKER}"}
    assert client.post(check_path, json={"lease_token": token}, headers=worker_headers).json() == {
        "active": True
    }
    assert client.post(
        check_path,
        json={"lease_token": "00000000-0000-0000-0000-000000000000"},
        headers=worker_headers,
    ).json() == {"active": False}
    assert client.post(
        check_path,
        json={"lease_token": token},
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    ).status_code == 401

    cancelled = client.delete(
        f"/v1/internal/gpu/jobs/{job_id}",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert cancelled.json()["status"] == "leased"
    assert cancelled.json()["cancellation_requested"] is True
    assert client.post(check_path, json={"lease_token": token}, headers=worker_headers).json() == {
        "active": False
    }
    acknowledged = client.post(
        f"/v1/internal/gpu/jobs/{job_id}/finish",
        json={"lease_token": token, "succeeded": False},
        headers=worker_headers,
    )
    assert acknowledged.json()["status"] == "cancelled"
    assert acknowledged.json()["cancellation_requested"] is True
    events_response = client.get(
        f"/v1/internal/gpu/jobs/{job_id}/events",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert events_response.status_code == 200
    events = events_response.json()
    assert [event["event_type"] for event in events] == [
        "submitted",
        "lease_claimed",
        "cancellation_requested",
        "cancellation_acknowledged",
    ]
    assert [event["event_sequence"] for event in events] == sorted(
        event["event_sequence"] for event in events
    )
    assert events[0]["actor_principal_id"] == "tenant-a-submitter"
    assert events[-1]["actor_principal_id"] == "geometry-worker"
    assert "job" not in events[0] and "lease_token" not in events[-1]
    assert client.get(
        f"/v1/internal/gpu/jobs/{job_id}/events",
        headers={"Authorization": f"Bearer {SUBMIT_B}"},
    ).status_code == 404


def test_gpu_job_queue_listing_is_paginated_and_tenant_scoped(tmp_path: Path, monkeypatch) -> None:
    client = _configured_client(tmp_path, monkeypatch)
    tenant_a_ids: set[str] = set()
    for index in range(3):
        response = client.post(
            "/v1/internal/gpu/jobs",
            json=_request(str(index) * 64),
            headers={
                "Authorization": f"Bearer {SUBMIT_A}",
                "Idempotency-Key": f"tenant-a-{index}",
            },
        )
        assert response.status_code == 200
        tenant_a_ids.add(response.json()["job"]["job_id"])

    tenant_b_job = client.post(
        "/v1/internal/gpu/jobs",
        json=_request("e" * 64),
        headers={
            "Authorization": f"Bearer {SUBMIT_B}",
            "Idempotency-Key": "tenant-b-0",
        },
    )
    assert tenant_b_job.status_code == 200
    tenant_b_id = tenant_b_job.json()["job"]["job_id"]

    first_page = client.get(
        "/v1/internal/gpu/jobs?limit=2",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert first_page.status_code == 200
    first = first_page.json()
    assert len(first["jobs"]) == 2
    assert first["next_cursor"]

    second_page = client.get(
        "/v1/internal/gpu/jobs",
        params={"limit": 2, "cursor": first["next_cursor"]},
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    )
    assert second_page.status_code == 200
    second = second_page.json()
    assert len(second["jobs"]) == 1
    assert second["next_cursor"] is None
    listed_ids = {row["job"]["job_id"] for row in first["jobs"] + second["jobs"]}
    assert listed_ids == tenant_a_ids
    assert tenant_b_id not in listed_ids
    with sqlite3.connect(tmp_path / "sightline-api.sqlite") as conn:
        indexes = {row[1] for row in conn.execute("PRAGMA index_list(gpu_job_reservations)")}
    assert "idx_gpu_job_reservations_tenant_created_job" in indexes
    cross_tenant_cursor = client.get(
        "/v1/internal/gpu/jobs",
        params={"limit": 2, "cursor": first["next_cursor"]},
        headers={"Authorization": f"Bearer {SUBMIT_B}"},
    )
    assert cross_tenant_cursor.status_code == 422

    other_tenant_page = client.get(
        "/v1/internal/gpu/jobs?limit=100",
        headers={"Authorization": f"Bearer {SUBMIT_B}"},
    )
    assert other_tenant_page.status_code == 200
    assert [row["job"]["job_id"] for row in other_tenant_page.json()["jobs"]] == [tenant_b_id]
    assert client.get("/v1/internal/gpu/jobs").status_code == 401
    assert client.get(
        "/v1/internal/gpu/jobs?cursor=not-a-cursor",
        headers={"Authorization": f"Bearer {SUBMIT_A}"},
    ).status_code == 422
    assert client.get(
        "/v1/internal/gpu/jobs",
        headers={"Authorization": f"Bearer {WORKER}"},
    ).status_code == 401


def test_gpu_job_routes_remain_disabled_without_complete_server_configuration(
    tmp_path: Path, monkeypatch
) -> None:
    for name in (
        "SIGHTLINE_GPU_SERVICE_CREDENTIALS",
        "SIGHTLINE_GPU_TENANT_BUDGETS",
        "SIGHTLINE_GPU_RATE_CARD",
    ):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app("mock", "sqlite:///:memory:", cas_dir=tmp_path / "cas"))
    response = client.post(
        "/v1/internal/gpu/jobs",
        json=_request(),
        headers={"Idempotency-Key": "disabled-001"},
    )
    assert response.status_code == 503


def test_gpu_job_configuration_rejects_partial_or_invalid_server_state(monkeypatch) -> None:
    from packages.workers.gpu_control_plane import load_gpu_control_plane_configuration

    monkeypatch.setenv("SIGHTLINE_GPU_SERVICE_CREDENTIALS", "[]")
    monkeypatch.delenv("SIGHTLINE_GPU_TENANT_BUDGETS", raising=False)
    monkeypatch.delenv("SIGHTLINE_GPU_RATE_CARD", raising=False)
    try:
        load_gpu_control_plane_configuration()
    except RuntimeError as exc:
        assert "complete server config" in str(exc)
    else:
        raise AssertionError("Partial GPU control-plane configuration must fail startup.")


def test_gpu_job_openapi_documents_auth_and_server_owned_fields() -> None:
    openapi = create_app("mock", "sqlite:///:memory:").openapi()
    scheme = openapi["components"]["securitySchemes"]["GpuServiceBearerAuth"]
    assert scheme["type"] == "http"
    assert scheme["scheme"] == "bearer"
    submit = openapi["paths"]["/v1/internal/gpu/jobs"]["post"]
    assert {"GpuServiceBearerAuth": []} in submit["security"]
    submission_schema = submit["requestBody"]["content"]["application/json"]["schema"]
    assert submission_schema["$ref"].endswith("GpuJobSubmissionRequest")
    model = openapi["components"]["schemas"]["GpuJobSubmissionRequest"]
    assert model["additionalProperties"] is False
    assert "tenant_principal_id" not in model["properties"]
    assert "estimated_cost_usd" not in model["properties"]
    queue = openapi["paths"]["/v1/internal/gpu/jobs"]["get"]
    assert {"GpuServiceBearerAuth": []} in queue["security"]
    assert queue["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "GpuJobPage"
    )
    telemetry = openapi["paths"]["/v1/internal/gpu/telemetry"]["get"]
    assert {"GpuServiceBearerAuth": []} in telemetry["security"]
    assert telemetry["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "GpuJobTelemetry"
    )
    runtime_telemetry = openapi["components"]["schemas"]["GpuJobTelemetry"]

    contract_path = Path(__file__).parents[2] / "specs/contracts/openapi.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    assert contract["components"]["securitySchemes"]["GpuServiceBearerAuth"] == scheme
    for path in (
        "/v1/internal/gpu/jobs",
        "/v1/internal/gpu/telemetry",
        "/v1/internal/gpu/jobs/claim",
        "/v1/internal/gpu/jobs/{job_id}",
        "/v1/internal/gpu/jobs/{job_id}/events",
        "/v1/internal/gpu/jobs/{job_id}/lease/check",
        "/v1/internal/gpu/jobs/{job_id}/finish",
    ):
        assert path in contract["paths"]
    assert "get" in contract["paths"]["/v1/internal/gpu/jobs"]
    assert contract["paths"]["/v1/internal/gpu/jobs"]["post"]["security"] == submit["security"]
    reservation_schema = contract["components"]["schemas"]["GpuJobReservation"]
    assert "cancellation_requested" in reservation_schema["required"]
    check_route = contract["paths"]["/v1/internal/gpu/jobs/{job_id}/lease/check"]["post"]
    assert check_route["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "GpuLeaseCheckRequest"
    )
    assert "GpuJobEvent" in contract["components"]["schemas"]
    documented_telemetry = contract["components"]["schemas"]["GpuJobTelemetry"]
    assert documented_telemetry["required"] == runtime_telemetry["required"]
    assert set(documented_telemetry["properties"]) == set(runtime_telemetry["properties"])


def test_provider_neutral_runner_claims_executes_and_finishes_through_authenticated_routes(
    tmp_path: Path, monkeypatch
) -> None:
    class TestClientTransport(httpx.BaseTransport):
        """Bridge a synchronous HTTP client to the in-process FastAPI test server."""

        def __init__(self, api_client: TestClient) -> None:
            self.api_client = api_client

        def handle_request(self, request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if request.url.query:
                path += "?" + request.url.query.decode("ascii")
            response = self.api_client.request(
                request.method,
                path,
                headers=dict(request.headers),
                content=request.read(),
            )
            return httpx.Response(
                response.status_code,
                headers=response.headers,
                content=response.content,
                request=request,
            )

    class DeterministicTestAdapter:
        def __init__(self) -> None:
            self.calls: list[tuple[GpuJobSpec, int]] = []

        def execute(
            self,
            job: GpuJobSpec,
            *,
            timeout_seconds: int,
            cancellation_event: Event,
        ) -> None:
            self.calls.append((job, timeout_seconds))

    api_client = _configured_client(tmp_path, monkeypatch)
    provider = DeterministicTestAdapter()
    with api_client:
        submitted = api_client.post(
            "/v1/internal/gpu/jobs",
            json=_request(),
            headers={
                "Authorization": f"Bearer {SUBMIT_A}",
                "Idempotency-Key": "runner-e2e-001",
            },
        )
        assert submitted.status_code == 200
        job_id = submitted.json()["job"]["job_id"]

        transport_client = httpx.Client(transport=TestClientTransport(api_client))
        try:
            queue = HttpGpuQueueClient(
                "http://127.0.0.1",
                WORKER,
                client=transport_client,
            )
            runner = GpuJobRunner(
                queue,
                provider,
                lease_seconds=30,
                lease_safety_margin_seconds=5,
            )
            completed = runner.run_once()
            assert completed is not None
            assert completed.status == "succeeded"
            assert str(completed.job.job_id) == job_id
            assert provider.calls == [(completed.job, 25)]
            assert runner.run_once() is None
            assert api_client.get(
                f"/v1/internal/gpu/jobs/{job_id}",
                headers={"Authorization": f"Bearer {SUBMIT_A}"},
            ).json()["status"] == "succeeded"
            assert api_client.get(
                f"/v1/internal/gpu/jobs/{job_id}",
                headers={"Authorization": f"Bearer {SUBMIT_B}"},
            ).status_code == 404
            assert cast(FastAPI, api_client.app).state.reflex_worker_mode == "local"
        finally:
            transport_client.close()
