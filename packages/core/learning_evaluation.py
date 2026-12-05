"""Validation for immutable, non-compensatory learning evaluation receipts.

This verifies structure and content integrity, not the authenticity or correctness of
metrics. A verified receipt is not model-activation authorization.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import jsonschema

_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "specs/contracts/learning-evaluation-result.schema.json"
)


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(_SCHEMA_PATH.read_text(encoding="utf-8")))


def learning_evaluation_result_sha256(result: dict[str, Any]) -> str:
    """Hash canonical receipt content without its self digest."""
    payload = {key: value for key, value in result.items() if key != "result_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def verify_learning_evaluation_result(result: dict[str, Any]) -> bool:
    """Verify shape, exact gate coverage, non-compensatory decision, and digest."""
    try:
        jsonschema.validate(result, _schema(), format_checker=jsonschema.FormatChecker())
    except jsonschema.ValidationError:
        return False
    gate_results = result["gate_results"]
    if sorted(item["invariant_id"] for item in gate_results) != list(range(1, 9)):
        return False
    all_pass = all(item["passed"] and item["gate_status"] == "PASS" for item in gate_results)
    if result["decision"] != ("PASS" if all_pass else "FAIL"):
        return False
    return bool(result["result_sha256"] == learning_evaluation_result_sha256(result))
