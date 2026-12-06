"""Authenticated consent API binds events to stored tenant review lineage."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from apps.api.main import create_app
from packages.core.learning_evaluation import (
    learning_evaluation_tenant_binding_sha256,
    sign_learning_evaluation_runner_submission,
)
from packages.core.models import VerifyQueryRequest


def _public_key_base64(private_key: Ed25519PrivateKey) -> str:
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.b64encode(public_key).decode("ascii")


def _events(response_text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    frames = [
        (
            frame.partition("\n")[0].removeprefix("event: "),
            json.loads(frame.partition("data: ")[2]),
        )
        for frame in response_text.split("\n\n")
        if frame.strip()
    ]
    bundle = next(payload for name, payload in frames if name == "bundle")
    claim = next(
        payload for name, payload in frames if name == "claim" and payload["swap_test_pass"]
    )
    return bundle, claim


def _attest_evaluation_request(
    request: dict[str, Any], tenant_principal_id: str, private_key: Ed25519PrivateKey
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    unsigned: dict[str, Any] = {
        **request,
        "tenant_binding_sha256": learning_evaluation_tenant_binding_sha256(tenant_principal_id),
    }
    attested = sign_learning_evaluation_runner_submission(
        unsigned,
        runner_id="isolated-evaluation-runner-test",
        key_id="evaluation-runner-test-key-1",
        public_key_base64=_public_key_base64(private_key),
        sign=private_key.sign,
    )
    trusted = {
        "evaluation-runner-test-key-1": {
            "runner_id": "isolated-evaluation-runner-test",
            "public_key_base64": attested["runner_attestation"]["public_key_base64"],
            "runner_image_sha256": request["runner_image_sha256"],
            "allowed_suite_revisions": [request["suite_revision"]],
        }
    }
    return attested, trusted


def test_consent_api_requires_tenant_controller_and_binds_approved_lineage(monkeypatch) -> None:
    controller_token = "tenant-a-learning-controller-credential-00000001"
    reader_token = "tenant-b-read-only-credential-0000000000000001"
    reviewer_token = "meaning-review-api-test-token-0000000000000001"
    monkeypatch.setenv("SIGHTLINE_ENFORCE_ROUTE_AUTH", "true")
    monkeypatch.setenv(
        "SIGHTLINE_API_SERVICE_PRINCIPALS",
        json.dumps(
            [
                {
                    "principal_id": "tenant-a-data-controller",
                    "tenant_principal_id": "tenant-a",
                    "capabilities": [
                        "assets:write",
                        "learning:consent",
                        "learning:dataset:admit",
                        "learning:dataset:read",
                        "learning:evaluation:record",
                        "learning:evaluation:read",
                        "product:verify:execute",
                        "meaning_review:decide",
                    ],
                    "tokens": [controller_token],
                },
                {
                    "principal_id": "tenant-b-reader",
                    "tenant_principal_id": "tenant-b",
                    "capabilities": ["runs:read", "learning:evaluation:read"],
                    "tokens": [reader_token],
                },
            ]
        ),
    )
    monkeypatch.setenv(
        "SIGHTLINE_MEANING_REVIEW_CREDENTIALS",
        json.dumps({"reviewer-a": [reviewer_token]}),
    )
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEW_TOKEN", raising=False)
    monkeypatch.delenv("SIGHTLINE_MEANING_REVIEWER_ID", raising=False)
    monkeypatch.delenv("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", raising=False)

    application = create_app("mock", "sqlite:///:memory:")
    client = TestClient(application)
    contract = yaml.safe_load(
        (Path(__file__).parents[2] / "specs/contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    documented_request = contract["components"]["schemas"]["LearningConsentGrantRequest"]
    runtime_request = application.openapi()["components"]["schemas"]["LearningConsentGrantRequest"]
    assert documented_request["required"] == runtime_request["required"]
    assert set(documented_request["properties"]) == set(runtime_request["properties"])
    documented_v2_request = contract["components"]["schemas"]["LearningConsentGrantV2Request"]
    runtime_v2_request = application.openapi()["components"]["schemas"]["LearningConsentGrantV2Request"]
    assert documented_v2_request["required"] == runtime_v2_request["required"]
    assert set(documented_v2_request["properties"]) == set(runtime_v2_request["properties"])
    documented_admission = contract["components"]["schemas"]["LearningDatasetAdmissionRequest"]
    runtime_admission = application.openapi()["components"]["schemas"]["LearningDatasetAdmissionRequest"]
    assert documented_admission["required"] == runtime_admission["required"]
    assert set(documented_admission["properties"]) == set(runtime_admission["properties"])
    documented_evaluation = contract["components"]["schemas"]["LearningEvaluationSubmission"]
    runtime_evaluation = application.openapi()["components"]["schemas"]["LearningEvaluationSubmission"]
    assert documented_evaluation["required"] == runtime_evaluation["required"]
    assert set(documented_evaluation["properties"]) == set(runtime_evaluation["properties"])
    documented_evaluation_v2 = contract["components"]["schemas"]["LearningEvaluationSubmissionV2"]
    runtime_evaluation_v2 = application.openapi()["components"]["schemas"]["LearningEvaluationSubmissionV2"]
    assert set(documented_evaluation_v2["required"]) == set(runtime_evaluation_v2["required"])
    assert set(documented_evaluation_v2["properties"]) == set(runtime_evaluation_v2["properties"])
    api_headers = {"Authorization": f"Bearer {controller_token}"}
    review_headers = {
        **api_headers,
        "Idempotency-Key": "meaning-review-api-test-0001",
        "X-Meaning-Review-Credential": f"Bearer {reviewer_token}",
    }
    perimeter_headers = {"Authorization": f"Bearer {controller_token}"}

    unauthorized = client.post(
        "/v1/learning/consents",
        json={
            "consent_id": "api-consent-001",
            "bundle_sha256": "a" * 64,
            "claim_id": "claim-1",
            "use_scope": "calibration",
            "purpose": "Calibrate chart grounding",
            "policy_revision": "policy-1",
        },
        headers={"Idempotency-Key": "consent-api-idempotency-0001"},
    )
    assert unauthorized.status_code == 401
    unauthorized_v2 = client.post(
        "/v2/learning/consents",
        json={},
        headers={"Idempotency-Key": "consent-v2-unauth-0001"},
    )
    assert unauthorized_v2.status_code == 401

    upload = client.post(
        "/v1/assets/upload",
        files={"file": ("chart.png", b"verified chart bytes", "image/png")},
        headers=perimeter_headers,
    )
    assert upload.status_code == 201
    digest = upload.json()["payload_sha256"]
    run_response = client.post(
        "/v1/verify/query",
        json=VerifyQueryRequest(
            asset_sha256=digest,
            question="Check the chart and its footnote",
        ).model_dump(mode="json"),
        headers=perimeter_headers,
    )
    assert run_response.status_code == 200
    bundle, claim = _events(run_response.text)
    review_response = client.post(
        f"/v1/runs/{bundle['run_id']}/meaning-review",
        json={
            "bundle_sha256": bundle["bundle_sha256"],
            "claim_id": claim["claim_id"],
            "decision": "approve",
            "rationale": "The chart claim matches the cited region.",
        },
        headers=review_headers,
    )
    assert review_response.status_code == 200, review_response.text
    assert review_response.json()["review_receipt"]["claims_allowed"] is True

    legacy_grant = client.post(
        "/v1/learning/consents",
        json={
            "consent_id": "api-legacy-consent-001",
            "bundle_sha256": bundle["bundle_sha256"],
            "claim_id": claim["claim_id"],
            "use_scope": "calibration",
            "purpose": "Calibrate chart grounding",
            "policy_revision": "legacy-policy-1",
        },
        headers={**perimeter_headers, "Idempotency-Key": "legacy-consent-api-0001"},
    )
    assert legacy_grant.status_code == 200, legacy_grant.text
    legacy_admission = client.post(
        "/v2/learning/datasets/chart-calibration/revisions",
        json={"consent_id": "api-legacy-consent-001"},
        headers={**perimeter_headers, "Idempotency-Key": "legacy-admit-api-0001"},
    )
    assert legacy_admission.status_code == 409, legacy_admission.text
    assert "policy-bound v2" in legacy_admission.json()["detail"]

    grant_request = {
        "consent_id": "api-consent-001",
        "bundle_sha256": bundle["bundle_sha256"],
        "claim_id": claim["claim_id"],
        "use_scope": "calibration",
        "purpose": "Calibrate chart grounding",
        "policy_revision": "policy-1",
        "data_handling_policy": {
            "legal_basis_reference": "controller-record:review-42",
            "allowed_use_scopes": ["calibration"],
            "source_categories": ["source_image", "grounded_claim"],
            "retention_anchor": "asset_registered_at",
            "retention_days": 90,
            "expiry_action": "block_future_learning_use",
            "redaction_profile_sha256": "c" * 64,
            "differential_privacy_profile_sha256": "d" * 64,
        },
    }
    grant_headers = {
        **perimeter_headers,
        "Idempotency-Key": "consent-api-idempotency-0001",
        "X-Tenant-Principal-Id": "tenant-b",
        "X-Actor-Principal-Id": "attacker-controlled-name",
    }
    wrong_v2_capability = client.post(
        "/v2/learning/consents",
        json=grant_request,
        headers={
            "Authorization": f"Bearer {reader_token}",
            "Idempotency-Key": "consent-v2-wrong-cap-0001",
        },
    )
    assert wrong_v2_capability.status_code == 403
    incomplete_policy = client.post(
        "/v2/learning/consents",
        json={
            **grant_request,
            "consent_id": "api-incomplete-policy-001",
            "data_handling_policy": {
                **grant_request["data_handling_policy"],
                "source_categories": ["grounded_claim"],
            },
        },
        headers={**grant_headers, "Idempotency-Key": "consent-v2-incomplete-0001"},
    )
    assert incomplete_policy.status_code == 422
    assert "does not cover the source media" in incomplete_policy.json()["detail"]
    original_asset_get = application.state.asset_store.get

    def stale_asset_record(digest: str, *, tenant_principal_id: str | None = None):
        record = original_asset_get(digest, tenant_principal_id=tenant_principal_id)
        return (
            record.model_copy(update={"registered_at": "2020-01-01T00:00:00Z"})
            if record is not None
            else None
        )

    with monkeypatch.context() as stale_source:
        stale_source.setattr(application.state.asset_store, "get", stale_asset_record)
        expired_grant = client.post(
            "/v2/learning/consents",
            json={
                **grant_request,
                "consent_id": "api-expired-consent-001",
                "policy_revision": "policy-expired",
                "data_handling_policy": {
                    **grant_request["data_handling_policy"],
                    "retention_days": 1,
                },
            },
            headers={**grant_headers, "Idempotency-Key": "policy-expiry-api-0001"},
        )
        assert expired_grant.status_code == 409
        assert "retention interval" in expired_grant.json()["detail"]
    with monkeypatch.context() as future_source:
        future_source.setattr(
            application.state.asset_store,
            "get",
            lambda digest, *, tenant_principal_id=None: (
                original_asset_get(digest, tenant_principal_id=tenant_principal_id).model_copy(
                    update={"registered_at": "2030-01-01T00:00:00Z"}
                )
            ),
        )
        invalid_timestamp = client.post(
            "/v2/learning/consents",
            json={
                **grant_request,
                "consent_id": "api-future-consent-001",
                "policy_revision": "policy-future",
            },
            headers={**grant_headers, "Idempotency-Key": "policy-future-api-0001"},
        )
        assert invalid_timestamp.status_code == 409
        assert "future policy retention timestamp" in invalid_timestamp.json()["detail"]

    grant = client.post("/v2/learning/consents", json=grant_request, headers=grant_headers)
    assert grant.status_code == 200, grant.text
    event = grant.json()["event"]
    assert grant.json()["idempotent_replay"] is False
    assert event["actor_principal_id"] == "tenant-a-data-controller"
    assert event["tenant_principal_id"] == "tenant-a"
    assert event["schema_version"] == "learning-consent-event.v2"
    assert event["data_handling_policy"]["controller_principal_id"] == "tenant-a-data-controller"
    assert (
        event["review_receipt_sha256"] == review_response.json()["review_receipt"]["receipt_sha256"]
    )
    conflicting_policy_revision = client.post(
        "/v2/learning/consents",
        json={
            **grant_request,
            "consent_id": "api-policy-revision-conflict-001",
            "data_handling_policy": {
                **grant_request["data_handling_policy"],
                "retention_days": 180,
            },
        },
        headers={**grant_headers, "Idempotency-Key": "policy-revision-conflict-0001"},
    )
    assert conflicting_policy_revision.status_code == 409
    assert "policy revision was reused" in conflicting_policy_revision.json()["detail"]

    with monkeypatch.context() as stale_source:
        stale_source.setattr(application.state.asset_store, "get", stale_asset_record)
        expired_admission = client.post(
            "/v2/learning/datasets/expired-dataset/revisions",
            json={"consent_id": "api-consent-001"},
            headers={**perimeter_headers, "Idempotency-Key": "expired-admit-api-0001"},
        )
        assert expired_admission.status_code == 409
        assert "retention interval" in expired_admission.json()["detail"]

    dataset_headers = {**perimeter_headers, "Idempotency-Key": "dataset-admit-api-0001"}
    admission = client.post(
        "/v2/learning/datasets/chart-calibration/revisions",
        json={"consent_id": "api-consent-001"},
        headers=dataset_headers,
    )
    assert admission.status_code == 200, admission.text
    revision = admission.json()["revision"]
    assert revision["revision"] == 1
    assert revision["admitted_by_principal_id"] == "tenant-a-data-controller"
    assert revision["source"]["consent_event_sha256"] == event["event_sha256"]
    admission_replay = client.post(
        "/v2/learning/datasets/chart-calibration/revisions",
        json={"consent_id": "api-consent-001"},
        headers=dataset_headers,
    )
    assert admission_replay.status_code == 200
    assert admission_replay.json() == {"revision": revision, "idempotent_replay": True}
    dataset_history = client.get(
        "/v2/learning/datasets/chart-calibration/revisions", headers=perimeter_headers
    )
    assert dataset_history.status_code == 200
    assert dataset_history.json()["revisions"] == [revision]

    evaluation_request = {
        "evaluation_id": "evaluation-api-001",
        "dataset_id": "chart-calibration",
        "dataset_revision_sha256": revision["manifest_sha256"],
        "candidate_model_sha256": "d" * 64,
        "baseline_model_sha256": "e" * 64,
        "suite_revision": "suite-v1",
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
    }
    recorded = client.post(
        "/v1/learning/evaluations", json=evaluation_request, headers=perimeter_headers
    )
    assert recorded.status_code == 200, recorded.text
    evaluation = recorded.json()["evaluation"]
    assert evaluation["tenant_principal_id"] == "tenant-a"
    assert evaluation["recorded_by_principal_id"] == "tenant-a-data-controller"
    assert recorded.json()["idempotent_replay"] is False
    evaluation_replay = client.post(
        "/v1/learning/evaluations", json=evaluation_request, headers=perimeter_headers
    )
    assert evaluation_replay.status_code == 200
    assert evaluation_replay.json() == {"evaluation": evaluation, "idempotent_replay": True}
    evaluation_read = client.get(
        "/v1/learning/evaluations/evaluation-api-001", headers=perimeter_headers
    )
    assert evaluation_read.status_code == 200
    assert evaluation_read.json() == {"evaluation": evaluation}

    runner_private_key = Ed25519PrivateKey.generate()
    signed_request, trusted_runner_key = _attest_evaluation_request(
        {**evaluation_request, "evaluation_id": "evaluation-v2-api-001"},
        "tenant-a",
        runner_private_key,
    )
    monkeypatch.setenv(
        "SIGHTLINE_LEARNING_EVALUATION_RUNNER_KEYS_JSON", json.dumps(trusted_runner_key)
    )
    signed_recorded = client.post(
        "/v2/learning/evaluations", json=signed_request, headers=perimeter_headers
    )
    assert signed_recorded.status_code == 200, signed_recorded.text
    signed_evaluation = signed_recorded.json()["evaluation"]
    assert signed_evaluation["schema_version"] == "learning-evaluation-result.v2"
    assert signed_evaluation["tenant_principal_id"] == "tenant-a"
    assert signed_recorded.json()["idempotent_replay"] is False
    for evaluation_id, field, value in (
        ("evaluation-unapproved-image", "runner_image_sha256", "e" * 64),
        ("evaluation-unapproved-suite", "suite_revision", "suite-unapproved"),
    ):
        unsigned_claim = {
            **evaluation_request,
            "evaluation_id": evaluation_id,
            "tenant_binding_sha256": learning_evaluation_tenant_binding_sha256("tenant-a"),
            field: value,
        }
        signed_claim = sign_learning_evaluation_runner_submission(
            unsigned_claim,
            runner_id="isolated-evaluation-runner-test",
            key_id="evaluation-runner-test-key-1",
            public_key_base64=_public_key_base64(runner_private_key),
            sign=runner_private_key.sign,
        )
        rejected_claim = client.post(
            "/v2/learning/evaluations", json=signed_claim, headers=perimeter_headers
        )
        assert rejected_claim.status_code == 403
    signed_replay = client.post(
        "/v2/learning/evaluations", json=signed_request, headers=perimeter_headers
    )
    assert signed_replay.status_code == 200
    assert signed_replay.json() == {"evaluation": signed_evaluation, "idempotent_replay": True}
    signed_read = client.get(
        "/v2/learning/evaluations/evaluation-v2-api-001", headers=perimeter_headers
    )
    assert signed_read.status_code == 200
    assert signed_read.json() == {"evaluation": signed_evaluation}
    cross_tenant_signed_read = client.get(
        "/v2/learning/evaluations/evaluation-v2-api-001",
        headers={"Authorization": f"Bearer {reader_token}"},
    )
    assert cross_tenant_signed_read.status_code == 404

    tampered_signed_request = json.loads(json.dumps(signed_request))
    tampered_signed_request["gate_results"][0]["metric_digest"] = "b" * 64
    tampered_response = client.post(
        "/v2/learning/evaluations", json=tampered_signed_request, headers=perimeter_headers
    )
    assert tampered_response.status_code == 403
    untrusted_signed_request = json.loads(json.dumps(signed_request))
    untrusted_signed_request["evaluation_id"] = "evaluation-untrusted-runner"
    untrusted_signed_request["runner_attestation"]["key_id"] = "unknown-runner-key"
    untrusted_response = client.post(
        "/v2/learning/evaluations", json=untrusted_signed_request, headers=perimeter_headers
    )
    assert untrusted_response.status_code == 403

    missing_trust_config = monkeypatch.context()
    with missing_trust_config as no_keys:
        no_keys.delenv("SIGHTLINE_LEARNING_EVALUATION_RUNNER_KEYS_JSON")
        historical_read_after_key_removal = client.get(
            "/v2/learning/evaluations/evaluation-v2-api-001",
            headers=perimeter_headers,
        )
        assert historical_read_after_key_removal.status_code == 200
        assert historical_read_after_key_removal.json() == {"evaluation": signed_evaluation}
        no_registry_response = client.post(
            "/v2/learning/evaluations",
            json={**signed_request, "evaluation_id": "evaluation-no-registry"},
            headers=perimeter_headers,
        )
        assert no_registry_response.status_code == 503

    with monkeypatch.context() as stale_source:
        stale_source.setattr(application.state.asset_store, "get", stale_asset_record)
        expired_evaluation = client.post(
            "/v1/learning/evaluations",
            json={**evaluation_request, "evaluation_id": "evaluation-after-retention"},
            headers=perimeter_headers,
        )
        assert expired_evaluation.status_code == 409
        assert "retention interval" in expired_evaluation.json()["detail"]
    assert original_asset_get(digest, tenant_principal_id="tenant-a") is not None
    assert application.state.cas_store.verify(digest, tenant_principal_id="tenant-a")
    other_tenant_evaluation = client.get(
        "/v1/learning/evaluations/evaluation-api-001",
        headers={"Authorization": f"Bearer {reader_token}"},
    )
    assert other_tenant_evaluation.status_code == 404
    with monkeypatch.context() as source_unavailable:
        source_unavailable.setattr(
            application.state.cas_store,
            "verify",
            lambda _digest, tenant_principal_id=None: False,
        )
        missing_source_evaluation = client.post(
            "/v1/learning/evaluations",
            json={**evaluation_request, "evaluation_id": "evaluation-missing-source"},
            headers=perimeter_headers,
        )
        assert missing_source_evaluation.status_code == 404
        assert "not available" in missing_source_evaluation.json()["detail"]

    replay = client.post("/v2/learning/consents", json=grant_request, headers=grant_headers)
    assert replay.status_code == 200
    assert replay.json() == {"event": event, "idempotent_replay": True}
    conflicting_replay = client.post(
        "/v2/learning/consents",
        json={**grant_request, "purpose": "A different calibration purpose"},
        headers=grant_headers,
    )
    assert conflicting_replay.status_code == 409

    other_tenant = client.get(
        "/v1/learning/consents/api-consent-001",
        headers={"Authorization": f"Bearer {reader_token}"},
    )
    assert other_tenant.status_code == 403

    revoke_headers = {
        **perimeter_headers,
        "Idempotency-Key": "consent-api-revoke-0001",
    }
    revoke = client.post("/v2/learning/consents/api-consent-001/revoke", headers=revoke_headers)
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["event"]["event_type"] == "revoke"
    revoked_replay = client.post(
        "/v2/learning/consents/api-consent-001/revoke", headers=revoke_headers
    )
    assert revoked_replay.status_code == 200
    assert revoked_replay.json()["idempotent_replay"] is True
    history = client.get("/v1/learning/consents/api-consent-001", headers=perimeter_headers)
    assert history.status_code == 200
    assert history.json()["active"] is False
    assert [item["event_type"] for item in history.json()["events"]] == ["grant", "revoke"]
    history_v2 = client.get("/v2/learning/consents/api-consent-001", headers=perimeter_headers)
    assert history_v2.status_code == 200
    assert history_v2.json() == history.json()
    blocked_evaluation = client.post(
        "/v1/learning/evaluations",
        json={**evaluation_request, "evaluation_id": "evaluation-after-revoke"},
        headers=perimeter_headers,
    )
    assert blocked_evaluation.status_code == 409
    blocked_admission = client.post(
        "/v2/learning/datasets/chart-calibration/revisions",
        json={"consent_id": "api-consent-001"},
        headers={**perimeter_headers, "Idempotency-Key": "dataset-admit-api-0002"},
    )
    assert blocked_admission.status_code == 409
    legacy_revoke = client.post(
        "/v1/learning/consents/api-legacy-consent-001/revoke",
        headers={**perimeter_headers, "Idempotency-Key": "legacy-consent-revoke-0001"},
    )
    assert legacy_revoke.status_code == 200
    legacy_history = client.get(
        "/v1/learning/consents/api-legacy-consent-001", headers=perimeter_headers
    )
    assert legacy_history.status_code == 200
    assert legacy_history.json()["active"] is False
