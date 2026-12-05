from __future__ import annotations

import sqlite3
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from packages.core.learning_evaluation import (
    learning_evaluation_result_sha256,
    verify_learning_evaluation_result,
)
from packages.storage.repository import SqliteRepository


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
