"""Meaning Review is authenticated, fail-closed, idempotent, and digest-preserving."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.core.crypto import build_evidence_bundle, compute_bundle_sha256, compute_params_hash
from packages.core.models import VerifyQueryRequest
from packages.storage.repository import SqliteRepository

REVIEW_TOKEN = "review-token-for-test-only-0123456789abcdef"


def _create_verify_run(client: TestClient) -> tuple[dict[str, Any], dict[str, Any]]:
    response = client.post(
        "/v1/verify/query",
        json=VerifyQueryRequest(
            asset_sha256="a" * 64,
            question="Check the chart and its footnote",
        ).model_dump(mode="json"),
    )
    assert response.status_code == 200
    events = [
        (frame.partition("\n")[0].removeprefix("event: "), json.loads(frame.partition("data: ")[2]))
        for frame in response.text.split("\n\n")
        if frame.strip()
    ]
    bundle = next(payload for name, payload in events if name == "bundle")
    claim = next(
        payload for name, payload in events if name == "claim" and payload["swap_test_pass"]
    )
    return bundle, claim


def _review_payload(
    bundle: dict[str, Any], claim: dict[str, Any], decision: str = "approve"
) -> dict[str, str]:
    return {
        "bundle_sha256": bundle["bundle_sha256"],
        "claim_id": claim["claim_id"],
        "decision": decision,
        "rationale": "The text matches the cited chart region and its units.",
    }


def test_run_list_and_detail_validate_against_runtime_contract() -> None:
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    bundle, _claim = _create_verify_run(client)

    listed = client.get("/v1/runs")
    assert listed.status_code == 200
    payload = listed.json()
    assert payload["total"] == 1
    assert len(payload["runs"]) == 1

    detail_response = client.get(f"/v1/runs/{bundle['run_id']}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["run_id"] == payload["runs"][0]["run_id"] == bundle["run_id"]
    assert detail["evidence_bundle"]["bundle_sha256"] == bundle["bundle_sha256"]
    assert detail["meaning_reviews"] == []
    assert detail["grounded_claims"]


def test_openapi_contract_describes_meaning_review_route_and_runtime_request() -> None:
    contract = yaml.safe_load(
        (Path(__file__).parents[2] / "specs/contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    operation = contract["paths"]["/v1/runs/{run_id}/meaning-review"]["post"]
    assert operation["security"] == [
        {"MeaningReviewBearerAuth": []},
        {"RouteServiceBearerAuth": [], "MeaningReviewCredentialHeader": []},
    ]
    parameters = {parameter["name"]: parameter for parameter in operation["parameters"]}
    assert parameters["run_id"]["in"] == "path"
    assert parameters["Idempotency-Key"]["required"] is True
    documented_request = contract["components"]["schemas"]["MeaningReviewRequest"]
    runtime = create_app("mock", "sqlite:///:memory:").openapi()
    runtime_schemas = runtime["components"]["schemas"]
    runtime_request = runtime_schemas["MeaningReviewRequest"]
    assert documented_request["required"] == runtime_request["required"]
    assert documented_request["additionalProperties"] is False
    for field in documented_request["required"]:
        documented_field = documented_request["properties"][field]
        runtime_field = runtime_request["properties"][field]
        for keyword in ("type", "enum", "pattern", "minLength", "maxLength"):
            if keyword in documented_field:
                assert documented_field[keyword] == runtime_field[keyword]
    documented_receipt = contract["components"]["schemas"]["MeaningReviewReceipt"]
    runtime_receipt = runtime_schemas["MeaningReviewReceipt"]
    assert documented_receipt["required"] == runtime_receipt["required"]
    assert documented_receipt["additionalProperties"] is False
    assert set(documented_receipt["properties"]) == set(runtime_receipt["properties"])
    for field, documented_field in documented_receipt["properties"].items():
        runtime_field = runtime_receipt["properties"][field]
        for keyword in ("type", "enum", "const", "format", "pattern", "minLength", "maxLength"):
            if keyword in documented_field:
                assert documented_field[keyword] == runtime_field[keyword]
    documented_response = contract["components"]["schemas"]["MeaningReviewResponse"]
    runtime_response = runtime_schemas["MeaningReviewResponse"]
    assert documented_response["required"] == runtime_response["required"]
    assert documented_response["properties"]["idempotent_replay"]["type"] == runtime_response[
        "properties"
    ]["idempotent_replay"]["type"]
    assert runtime["paths"]["/v1/runs/{run_id}/meaning-review"]["post"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]["$ref"].endswith("/MeaningReviewResponse")

    run_operations = (
        ("/v1/runs", "get", "RunsListResponse"),
        ("/v1/runs/{run_id}", "get", "RunDetail"),
    )
    for path, method, response_name in run_operations:
        documented_operation = contract["paths"][path][method]
        runtime_operation = runtime["paths"][path][method]
        assert documented_operation["responses"]["200"]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith(f"/{response_name}")
        assert runtime_operation["responses"]["200"]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith(f"/{response_name}")

    for name in ("RunSummary", "RunsListResponse", "FlywheelLink", "GroundedClaim", "RunDetail"):
        documented_schema = contract["components"]["schemas"][name]
        runtime_schema = runtime_schemas[name]
        assert documented_schema["required"] == runtime_schema["required"]
        assert documented_schema["additionalProperties"] == runtime_schema["additionalProperties"]
        assert set(documented_schema["properties"]) == set(runtime_schema["properties"])
        for field, documented_field in documented_schema["properties"].items():
            runtime_field = runtime_schema["properties"][field]
            for keyword in ("$ref", "type", "enum", "const", "format", "pattern", "minLength", "maxLength"):
                if keyword in documented_field:
                    assert documented_field[keyword] == runtime_field[keyword]


def test_strict_scoped_credentials_require_every_privileged_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "")
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "a" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", REVIEW_TOKEN)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    with pytest.raises(RuntimeError, match="requires explicit interop, image-adapter, and meaning-review"):
        create_app("mock", "sqlite:///:memory:")


def test_strict_scoped_credentials_reject_reused_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reused = "reused-platform-credential-" + "x" * 40
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "yes")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", reused)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", reused)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "meaning-review-credential-" + "m" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    with pytest.raises(RuntimeError, match="requires unique credentials for every capability"):
        create_app("mock", "sqlite:///:memory:")


def test_strict_scoped_credentials_reject_cross_scope_rotation_reuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_token = "image-adapter-credential-" + "a" * 40
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "lumen-caller-credential-" + "l" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", image_token)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "meaning-review-credential-" + "m" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS", image_token)
    with pytest.raises(RuntimeError, match="requires unique credentials for every capability and rotation"):
        create_app("mock", "sqlite:///:memory:")


def test_strict_scoped_credentials_reject_local_demo_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv(
        "SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "local-fleet-demo-token-change-before-deploy"
    )
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "a" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "meaning-review-credential-" + "m" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    with pytest.raises(RuntimeError, match="cannot use the local demo credential"):
        create_app("mock", "sqlite:///:memory:")


def test_strict_scoped_credentials_require_explicit_reviewer_identity_bindings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "lumen-caller-credential-" + "l" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "a" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "meaning-review-credential-" + "m" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "legacy-single-reviewer")
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEW_CREDENTIALS", raising=False)
    with pytest.raises(RuntimeError, match="requires SIGHTLINE_MEANING_REVIEW_CREDENTIALS"):
        create_app("mock", "sqlite:///:memory:")


def test_strict_scoped_credentials_allow_distinct_configured_identities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "1")
    monkeypatch.setenv("LUMEN_GRAPHICS_API_URL", "https://lumen.internal.example")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "lumen-caller-credential-" + "l" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "a" * 40)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "")
    retiring_image_token = "retiring-image-adapter-credential-" + "i" * 40
    retiring_review_token = "retiring-meaning-review-credential-" + "r" * 40
    second_reviewer_token = "meaning-reviewer-two-credential-" + "t" * 40
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS", retiring_image_token)
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps(
            {
                "meaning-reviewer-01": [REVIEW_TOKEN, retiring_review_token],
                "meaning-reviewer-02": [second_reviewer_token],
            }
        ),
    )
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    assert client.get("/v1/health").json()["meaning_review_available"] is True
    bundle, claim = _create_verify_run(client)
    reviewed = client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json=_review_payload(bundle, claim),
        headers={
            "Authorization": f"Bearer {retiring_review_token}",
            "Idempotency-Key": "review-old-token-0001",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_receipt"]["reviewer_id"] == "meaning-reviewer-01"

    second_bundle, second_claim = _create_verify_run(client)
    second_review = client.post(
        f"/v1/runs/{second_bundle['run_id']}/meaning-review",
        json=_review_payload(second_bundle, second_claim),
        headers={
            "Authorization": f"Bearer {second_reviewer_token}",
            "Idempotency-Key": "review-new-reviewer-0001",
        },
    )
    assert second_review.status_code == 200
    assert second_review.json()["review_receipt"]["reviewer_id"] == "meaning-reviewer-02"


@pytest.mark.parametrize(
    "lumen_url",
    ["http://lumen-api:8000", "https://user:password@lumen.internal.example"],
)
def test_strict_scoped_credentials_reject_unsafe_lumen_transport(
    monkeypatch: pytest.MonkeyPatch,
    lumen_url: str,
) -> None:
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv("LUMEN_GRAPHICS_API_URL", lumen_url)
    monkeypatch.setenv(
        "SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "lumen-caller-credential-" + "l" * 40
    )
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "a" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "")
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"meaning-reviewer-01": [REVIEW_TOKEN]}),
    )

    with pytest.raises(RuntimeError, match="requires LUMEN_GRAPHICS_API_URL to use HTTPS"):
        create_app("mock", "sqlite:///:memory:")


def test_meaning_review_rotation_retires_previous_credential_after_overlap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    active_token = "meaning-review-active-credential-" + "a" * 40
    retiring_token = "meaning-review-retiring-credential-" + "r" * 40
    monkeypatch.setenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", "true")
    monkeypatch.setenv("LUMEN_GRAPHICS_API_URL", "https://lumen.internal.example")
    monkeypatch.setenv("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "lumen-interop-credential-" + "l" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "image-adapter-credential-" + "i" * 40)
    monkeypatch.setenv("SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS", "")
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "")
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"meaning-reviewer-rotation": [active_token, retiring_token]}),
    )
    database_url = f"sqlite:///{tmp_path / 'meaning-review-rotation.sqlite3'}"
    cas_dir = tmp_path / "meaning-review-rotation-cas"

    with TestClient(create_app("mock", database_url, cas_dir)) as client:
        bundle, claim = _create_verify_run(client)
        review_payload = _review_payload(bundle, claim)
        route = f"/v1/runs/{bundle['run_id']}/meaning-review"
        headers = {
            "Authorization": f"Bearer {retiring_token}",
            "Idempotency-Key": "meaning-review-rotation-overlap-001",
        }
        overlap_review = client.post(route, json=review_payload, headers=headers)
        assert overlap_review.status_code == 200
        receipt = overlap_review.json()["review_receipt"]
        assert receipt["reviewer_id"] == "meaning-reviewer-rotation"

    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"meaning-reviewer-rotation": [active_token]}),
    )
    with TestClient(create_app("mock", database_url, cas_dir)) as rotated_client:
        retired_attempt = rotated_client.post(
            route,
            json=review_payload,
            headers={
                "Authorization": f"Bearer {retiring_token}",
                "Idempotency-Key": "meaning-review-rotation-overlap-001",
            },
        )
        assert retired_attempt.status_code == 401

        active_replay = rotated_client.post(
            route,
            json=review_payload,
            headers={
                "Authorization": f"Bearer {active_token}",
                "Idempotency-Key": "meaning-review-rotation-overlap-001",
            },
        )
        assert active_replay.status_code == 200
        assert active_replay.json()["idempotent_replay"] is True
        assert active_replay.json()["review_receipt"] == receipt


def test_meaning_review_rejects_ambiguous_legacy_and_multi_reviewer_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"meaning-reviewer-01": [REVIEW_TOKEN]}),
    )
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", REVIEW_TOKEN)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    with pytest.raises(RuntimeError, match="Use SIGHTLINE_MEANING_REVIEW_CREDENTIALS or the legacy"):
        create_app("mock", "sqlite:///:memory:")


def test_meaning_review_requires_server_configured_reviewer_and_token(monkeypatch) -> None:
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEW_TOKEN", raising=False)
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEWER_ID", raising=False)
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    bundle, claim = _create_verify_run(client)

    response = client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json=_review_payload(bundle, claim),
        headers={"Idempotency-Key": "review-test-key-0001"},
    )
    assert response.status_code == 503
    assert client.get(f"/v1/runs/{bundle['run_id']}").json()["meaning_reviews"] == []


def test_run_retrieval_rejects_missing_parent_and_tampered_bundle() -> None:
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    bundle, _claim = _create_verify_run(client)
    storage: SqliteRepository = client.app.state.storage
    assert client.get(f"/v1/runs/{bundle['run_id']}").status_code == 200

    orphan = {**bundle, "parent_bundle_sha256": "f" * 64}
    orphan["bundle_sha256"] = compute_bundle_sha256(orphan)
    storage.save_run(
        run_id=orphan["run_id"],
        product="verify",
        worker_mode="mock",
        bundle=orphan,
        response_payload={"evidence_bundle": orphan},
    )
    route = f"/v1/runs/{bundle['run_id']}"
    assert client.get(route).status_code == 409

    tampered = {**orphan, "question": "replaced after storage"}
    storage._conn.execute(
        "UPDATE evidence_bundles SET bundle_json = ? WHERE bundle_sha256 = ?",
        (json.dumps(tampered), orphan["bundle_sha256"]),
    )
    assert client.get(route).status_code == 409


def test_meaning_review_appends_idempotent_receipt_without_changing_bundle(monkeypatch) -> None:
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", REVIEW_TOKEN)
    retiring_review_token = "retiring-meaning-review-credential-" + "r" * 40
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS", retiring_review_token)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    bundle, claim = _create_verify_run(client)
    run_id = bundle["run_id"]
    headers = {
        "Authorization": f"Bearer {REVIEW_TOKEN}",
        "Idempotency-Key": "review-test-key-0002",
    }
    route = f"/v1/runs/{run_id}/meaning-review"

    failed_claim = next(
        item
        for item in client.get(f"/v1/runs/{run_id}").json()["grounded_claims"]
        if not item["swap_test_pass"]
    )
    blocked_approval = client.post(
        route,
        json=_review_payload(bundle, failed_claim),
        headers={**headers, "Idempotency-Key": "review-test-key-0004"},
    )
    assert blocked_approval.status_code == 409

    unauthorized = client.post(
        route,
        json=_review_payload(bundle, claim),
        headers={
            **headers,
            "Authorization": "Bearer wrong-token",
        },
    )
    assert unauthorized.status_code == 401

    approved = client.post(route, json=_review_payload(bundle, claim), headers=headers)
    assert approved.status_code == 200
    result = approved.json()
    contract = yaml.safe_load(
        (Path(__file__).parents[2] / "specs/contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    response_schema = contract["components"]["schemas"]["MeaningReviewResponse"]
    response_schema["properties"]["review_receipt"] = contract["components"]["schemas"][
        "MeaningReviewReceipt"
    ]
    jsonschema.validate(result, response_schema)
    receipt = result["review_receipt"]
    assert result["idempotent_replay"] is False
    assert receipt["reviewer_id"] == "meaning-reviewer-01"
    assert receipt["decision"] == "approve"
    assert receipt["claims_allowed"] is True
    assert receipt["parent_bundle_sha256"] == bundle["bundle_sha256"]
    expected_receipt_sha = compute_params_hash(
        {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    )
    assert receipt["receipt_sha256"] == expected_receipt_sha

    replay = client.post(
        route,
        json=_review_payload(bundle, claim),
        headers={**headers, "Authorization": f"Bearer {retiring_review_token}"},
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["review_receipt"] == receipt

    conflict = client.post(
        route,
        json=_review_payload(bundle, claim, decision="reject"),
        headers=headers,
    )
    assert conflict.status_code == 409

    run = client.get(f"/v1/runs/{run_id}").json()
    assert run["bundle_sha256"] == bundle["bundle_sha256"]
    assert run["evidence_bundle"]["bundle_sha256"] == bundle["bundle_sha256"]
    assert run["evidence_bundle"]["claims_allowed"] is False
    assert all(not item["claims_allowed"] for item in run["grounded_claims"])
    assert len(run["meaning_reviews"]) == 1
    assert run["meaning_reviews"][0] == receipt
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        client.app.state.storage._conn.execute(
            "UPDATE meaning_reviews SET rationale = 'changed' WHERE review_id = ?",
            (receipt["review_id"],),
        )


def test_run_retrieval_fails_when_stored_review_receipt_is_tampered(monkeypatch) -> None:
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", REVIEW_TOKEN)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    client = TestClient(
        create_app("mock", "sqlite:///:memory:"),
        raise_server_exceptions=False,
    )
    bundle, claim = _create_verify_run(client)
    response = client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json=_review_payload(bundle, claim),
        headers={
            "Authorization": f"Bearer {REVIEW_TOKEN}",
            "Idempotency-Key": "review-test-tamper-0001",
        },
    )
    assert response.status_code == 200
    receipt = response.json()["review_receipt"]
    connection = client.app.state.storage._conn
    connection.execute("DROP TRIGGER meaning_reviews_reject_update")
    connection.execute(
        "UPDATE meaning_reviews SET rationale = 'tampered' WHERE review_id = ?",
        (receipt["review_id"],),
    )
    retrieved = client.get(f"/v1/runs/{bundle['run_id']}")
    assert retrieved.status_code == 409
    assert "review receipt failed integrity" in retrieved.json()["detail"]


def test_meaning_review_cannot_approve_when_upstream_gate_failed(monkeypatch) -> None:
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEW_TOKEN", REVIEW_TOKEN)
    monkeypatch.setenv("SIGHTLINE_MEANING_REVIEWER_ID", "meaning-reviewer-01")
    client = TestClient(create_app("mock", "sqlite:///:memory:"))
    bundle, claim = _create_verify_run(client)
    storage: SqliteRepository = client.app.state.storage

    parent = build_evidence_bundle(
        {
            "schema_version": "1.0.0",
            "run_id": "run-reflex-failed-review-test",
            "product": "reflex",
            "input_sha256": bundle["input_sha256"],
            "fundamental_limit": "feedback_or_delay",
            "model_id": "mock-reflex-v1",
            "params_hash": compute_params_hash({"review-test": "reflex"}),
            "c2pa_verified": True,
            "gate_status": "SAFE_HOLD",
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "06-embodied-vision-action",
                "subtheme": "local-reflex",
                "lab_receipt": "tests/fixtures/reflex-review-test",
            },
        }
    ).model_dump(mode="json")
    storage.save_run(
        run_id=parent["run_id"],
        product="reflex",
        worker_mode="mock",
        bundle=parent,
        response_payload={"evidence_bundle": parent},
    )

    child = {**bundle, "parent_bundle_sha256": parent["bundle_sha256"]}
    child["bundle_sha256"] = compute_bundle_sha256(child)
    stored_claims = client.get(f"/v1/runs/{bundle['run_id']}").json()["grounded_claims"]
    storage.save_run(
        run_id=bundle["run_id"],
        product="verify",
        worker_mode="mock",
        bundle=child,
        response_payload={"evidence_bundle": child},
        grounded_claims=stored_claims,
    )

    response = client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json=_review_payload(child, claim),
        headers={
            "Authorization": f"Bearer {REVIEW_TOKEN}",
            "Idempotency-Key": "review-test-key-0003",
        },
    )
    assert response.status_code == 409
    assert "every upstream gate pass" in response.json()["detail"]
