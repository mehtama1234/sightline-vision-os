from __future__ import annotations

import base64
import sqlite3
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packages.core.learning_evaluation import (
    learning_evaluation_result_sha256,
    learning_evaluation_tenant_binding_sha256,
    sign_learning_evaluation_runner_submission,
    verify_learning_evaluation_result,
    verify_trusted_learning_evaluation_runner,
)
from packages.storage.repository import SqliteRepository


def _public_key_base64(private_key: Ed25519PrivateKey) -> str:
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.b64encode(public_key).decode("ascii")


def _result() -> dict[str, Any]:
    digest = "a" * 64
    result: dict[str, object] = {
        "schema_version": "learning-evaluation-result.v1",
        "evaluation_id": "eval-1",
        "tenant_principal_id": "tenant-a",
        "recorded_by_principal_id": "evaluation-runner",
        "dataset_id": "dataset-1",
        "dataset_revision_sha256": digest,
        "candidate_model_sha256": "b" * 64,
        "baseline_model_sha256": "c" * 64,
        "suite_revision": "suite-1",
        "runner_image_sha256": "d" * 64,
        "gate_results": [
            {"invariant_id": gate_id, "passed": True, "gate_status": "PASS", "metric_digest": digest}
            for gate_id in range(1, 9)
        ],
        "decision": "PASS",
        "created_at": "2026-12-05T12:00:00Z",
        "result_sha256": "0" * 64,
    }
    result["result_sha256"] = learning_evaluation_result_sha256(result)
    return result


def test_valid_evaluation_receipt_verifies() -> None:
    assert verify_learning_evaluation_result(_result())


def test_failed_hard_gate_cannot_be_averaged_away() -> None:
    result = _result()
    gates = result["gate_results"]
    assert isinstance(gates, list)
    gates[0] = {**gates[0], "passed": False, "gate_status": "SAFE_HOLD"}
    result["decision"] = "PASS"
    result["result_sha256"] = learning_evaluation_result_sha256(result)
    assert not verify_learning_evaluation_result(result)
    result["decision"] = "FAIL"
    result["result_sha256"] = learning_evaluation_result_sha256(result)
    assert verify_learning_evaluation_result(result)


def test_duplicate_gate_and_mutated_receipt_are_rejected() -> None:
    result = _result()
    gates = result["gate_results"]
    assert isinstance(gates, list)
    gates[-1] = deepcopy(gates[0])
    result["result_sha256"] = learning_evaluation_result_sha256(result)
    assert not verify_learning_evaluation_result(result)
    result = _result()
    result["suite_revision"] = "changed"
    assert not verify_learning_evaluation_result(result)


def test_sqlite_evaluation_receipt_is_tenant_scoped_immutable_and_idempotent(
    tmp_path: Path,
) -> None:
    repository = SqliteRepository(f"sqlite:///{tmp_path / 'evaluations.sqlite'}")
    result = _result()
    assert repository.append_learning_evaluation_result(
        result, tenant_principal_id="tenant-a"
    ) == (result, False)
    assert repository.append_learning_evaluation_result(
        result, tenant_principal_id="tenant-a"
    ) == (result, True)
    assert repository.get_learning_evaluation_result(
        "eval-1", tenant_principal_id="tenant-b"
    ) is None
    assert repository.get_learning_evaluation_result(
        "eval-1", tenant_principal_id="tenant-a"
    ) == result
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repository._conn.execute(
            "UPDATE learning_evaluation_results SET result_json = '{}' WHERE evaluation_id = ?",
            ("eval-1",),
        )
    repository.close()


def test_evaluation_store_rejects_cross_tenant_or_mutated_receipt(tmp_path: Path) -> None:
    repository = SqliteRepository(f"sqlite:///{tmp_path / 'evaluation-reject.sqlite'}")
    result = _result()
    with pytest.raises(ValueError, match="another tenant"):
        repository.append_learning_evaluation_result(result, tenant_principal_id="tenant-b")
    changed = {**result, "suite_revision": "suite-tampered"}
    with pytest.raises(ValueError, match="invalid"):
        repository.append_learning_evaluation_result(changed, tenant_principal_id="tenant-a")
    repository.close()


def _attested_result() -> tuple[dict[str, Any], dict[str, dict[str, Any]], Ed25519PrivateKey]:
    private_key = Ed25519PrivateKey.generate()
    request = _result()
    request.pop("tenant_principal_id")
    request.pop("recorded_by_principal_id")
    request.pop("result_sha256")
    request.pop("schema_version")
    request["evaluation_id"] = "eval-attested-1"
    request["tenant_binding_sha256"] = learning_evaluation_tenant_binding_sha256("tenant-a")
    signed_request = sign_learning_evaluation_runner_submission(
        request,
        runner_id="runner-isolated-test",
        key_id="runner-key-test-1",
        public_key_base64=_public_key_base64(private_key),
        sign=private_key.sign,
    )
    public_key_base64 = signed_request["runner_attestation"]["public_key_base64"]
    result = {
        **signed_request,
        "schema_version": "learning-evaluation-result.v2",
        "tenant_principal_id": "tenant-a",
        "recorded_by_principal_id": "controller-a",
        "result_sha256": "0" * 64,
    }
    result["result_sha256"] = learning_evaluation_result_sha256(result)
    trusted_keys = {
        "runner-key-test-1": {
            "runner_id": "runner-isolated-test",
            "public_key_base64": public_key_base64,
            "runner_image_sha256": "d" * 64,
            "allowed_suite_revisions": ["suite-1"],
        }
    }
    return result, trusted_keys, private_key


def test_runner_signing_helper_is_reproducible_and_does_not_mutate_submission() -> None:
    private_key = Ed25519PrivateKey.generate()
    submission = {
        "evaluation_id": "eval-signing-helper",
        "tenant_binding_sha256": learning_evaluation_tenant_binding_sha256("tenant-a"),
        "dataset_id": "dataset-1",
        "dataset_revision_sha256": "a" * 64,
        "candidate_model_sha256": "b" * 64,
        "baseline_model_sha256": "c" * 64,
        "suite_revision": "suite-1",
        "runner_image_sha256": "d" * 64,
        "gate_results": [
            {"invariant_id": gate_id, "passed": True, "gate_status": "PASS", "metric_digest": "e" * 64}
            for gate_id in range(1, 9)
        ],
        "decision": "PASS",
        "created_at": "2026-12-05T12:00:00Z",
    }
    original = deepcopy(submission)
    signed = sign_learning_evaluation_runner_submission(
        submission,
        runner_id="runner-isolated-test",
        key_id="runner-key-test-1",
        public_key_base64=_public_key_base64(private_key),
        sign=private_key.sign,
    )
    repeated = sign_learning_evaluation_runner_submission(
        submission,
        runner_id="runner-isolated-test",
        key_id="runner-key-test-1",
        public_key_base64=_public_key_base64(private_key),
        sign=private_key.sign,
    )
    assert submission == original
    assert signed == repeated
    assert verify_trusted_learning_evaluation_runner(
        signed,
        {
            "runner-key-test-1": {
                "runner_id": "runner-isolated-test",
                "public_key_base64": signed["runner_attestation"]["public_key_base64"],
                "runner_image_sha256": "d" * 64,
                "allowed_suite_revisions": ["suite-1"],
            }
        },
        tenant_principal_id="tenant-a",
    )
    with pytest.raises(ValueError, match="server-owned"):
        sign_learning_evaluation_runner_submission(
            {**submission, "tenant_principal_id": "tenant-a"},
            runner_id="runner-isolated-test",
            key_id="runner-key-test-1",
            public_key_base64=_public_key_base64(private_key),
            sign=private_key.sign,
        )
    with pytest.raises(ValueError, match="supplied public key"):
        sign_learning_evaluation_runner_submission(
            submission,
            runner_id="runner-isolated-test",
            key_id="runner-key-test-1",
            public_key_base64=_public_key_base64(private_key),
            sign=lambda _statement: b"x" * 64,
        )


def test_attested_v2_result_verifies_signature_and_authenticated_tenant_binding() -> None:
    result, trusted_keys, _private_key = _attested_result()
    request = {key: value for key, value in result.items() if key not in {
        "tenant_principal_id", "recorded_by_principal_id", "result_sha256"
    }}
    assert verify_trusted_learning_evaluation_runner(
        request, trusted_keys, tenant_principal_id="tenant-a"
    )
    assert verify_learning_evaluation_result(result)
    assert not verify_trusted_learning_evaluation_runner(
        request, trusted_keys, tenant_principal_id="tenant-b"
    )


def test_attested_v2_rejects_metric_mutation_and_untrusted_key() -> None:
    result, trusted_keys, private_key = _attested_result()
    request = {key: value for key, value in result.items() if key not in {
        "tenant_principal_id", "recorded_by_principal_id", "result_sha256"
    }}
    tampered = deepcopy(request)
    tampered["gate_results"][0]["metric_digest"] = "f" * 64
    assert not verify_trusted_learning_evaluation_runner(
        tampered, trusted_keys, tenant_principal_id="tenant-a"
    )
    untrusted = deepcopy(request)
    untrusted["runner_attestation"]["key_id"] = "unknown-key"
    assert not verify_trusted_learning_evaluation_runner(
        untrusted, trusted_keys, tenant_principal_id="tenant-a"
    )

    for field, value in (
        ("runner_image_sha256", "e" * 64),
        ("suite_revision", "unapproved-suite"),
    ):
        changed_claim = {
            key: item
            for key, item in request.items()
            if key not in {"runner_attestation", "schema_version"}
        }
        changed_claim[field] = value
        correctly_signed = sign_learning_evaluation_runner_submission(
            changed_claim,
            runner_id="runner-isolated-test",
            key_id="runner-key-test-1",
            public_key_base64=_public_key_base64(private_key),
            sign=private_key.sign,
        )
        assert not verify_trusted_learning_evaluation_runner(
            correctly_signed, trusted_keys, tenant_principal_id="tenant-a"
        )
