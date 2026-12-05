from __future__ import annotations

from copy import deepcopy

from packages.core.learning_evaluation import (
    learning_evaluation_result_sha256,
    verify_learning_evaluation_result,
)


def _result() -> dict[str, object]:
    digest = "a" * 64
    result: dict[str, object] = {
        "schema_version": "learning-evaluation-result.v1",
        "evaluation_id": "eval-1",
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
