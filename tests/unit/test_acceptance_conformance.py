from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

RUNNER = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts/run-acceptance-conformance.py")
)
build_attestation = RUNNER["build_attestation"]
read_results = RUNNER["_read_results"]
validate_attestation = RUNNER["validate_attestation"]


def test_junit_results_are_sorted_and_attestation_is_reproducible(tmp_path: Path) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(
        """<testsuite tests="3" failures="1" skipped="1">
          <testcase classname="suite" name="z_pass" />
          <testcase classname="suite" name="a_fail"><failure message="failure" /></testcase>
          <testcase classname="suite" name="m_skip"><skipped /></testcase>
        </testsuite>""",
        encoding="utf-8",
    )
    results = read_results(junit)
    assert [case["status"] for case in results] == ["failed", "skipped", "passed"]
    first = build_attestation("a" * 40, results)
    second = build_attestation("a" * 40, results)
    assert first == second
    validate_attestation(first)


def test_attestation_rejects_modified_counts_or_case_results() -> None:
    report = build_attestation(
        "a" * 40,
        [{"case_id": "suite::test_one", "status": "passed"}],
    )
    broken_counts: dict[str, Any] = {**report, "counts": {**report["counts"], "passed": 0}}
    try:
        validate_attestation(broken_counts)
    except ValueError as exc:
        assert "counts" in str(exc)
    else:
        raise AssertionError("Modified counts must be rejected")

    broken_case: dict[str, Any] = {
        **report,
        "cases": [{"case_id": "suite::test_one", "status": "failed"}],
        "counts": {"total": 1, "passed": 0, "failed": 1, "skipped": 0},
    }
    try:
        validate_attestation(broken_case)
    except ValueError as exc:
        assert "digest" in str(exc)
    else:
        raise AssertionError("Modified test results must be rejected")
