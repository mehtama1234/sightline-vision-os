#!/usr/bin/env python3
"""Run the fixture-only baseline acceptance suite and emit a deterministic attestation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import jsonschema
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SUITE_PATHS = (
    Path("specs/acceptance/test_invariants.py"),
    Path("specs/acceptance/test_v2_extensions.py"),
)
SCHEMA_VERSION = "acceptance-conformance-attestation.v1"


def _canonical_json_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _suite_sha256() -> str:
    inputs = [
        Path("AGENTS.md"),
        Path("specs/EXTENSION-GUIDE.md"),
        *SUITE_PATHS,
        *sorted(Path("specs/fixtures").rglob("*.json")),
        *sorted(Path("specs/contracts").glob("*.json")),
        Path("specs/contracts/openapi.yaml"),
    ]
    pinned = {
        path.as_posix(): hashlib.sha256((REPO_ROOT / path).read_bytes()).hexdigest()
        for path in inputs
    }
    return _canonical_json_sha256(pinned)


def _read_results(junit_path: Path) -> list[dict[str, str]]:
    root = ET.parse(junit_path).getroot()
    cases: list[dict[str, str]] = []
    for case in root.iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            status = "failed"
        elif case.find("skipped") is not None:
            status = "skipped"
        else:
            status = "passed"
        cases.append(
            {
                "case_id": f"{case.get('classname', '')}::{case.get('name', '')}",
                "status": status,
            }
        )
    return sorted(cases, key=lambda item: item["case_id"])


def _clean_source_commit() -> str:
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if status:
        raise RuntimeError("Acceptance attestation requires a clean tracked and untracked source tree.")
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def build_attestation(source_commit: str, cases: list[dict[str, str]]) -> dict[str, Any]:
    counts = {outcome: sum(case["status"] == outcome for case in cases) for outcome in ("passed", "failed", "skipped")}
    attestation: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "suite_id": "sightline-acceptance-invariants-1-through-8-and-v2-extensions",
        "suite_sha256": _suite_sha256(),
        "source_commit": source_commit,
        "python_version": ".".join(str(part) for part in sys.version_info[:3]),
        "pytest_version": pytest.__version__,
        "execution_profile": {
            "worker_mode": "mock-and-local-cpu",
            "cuda_visible_devices": "",
            "rocr_visible_devices": "",
            "hip_visible_devices": "",
            "transformers_offline": "1",
            "credential_environment_filtered": True,
            "network_isolation_enforced": False,
        },
        "cases": cases,
        "counts": {"total": len(cases), **counts},
    }
    attestation["attestation_sha256"] = _canonical_json_sha256(attestation)
    return attestation


def validate_attestation(attestation: dict[str, Any]) -> None:
    schema_path = REPO_ROOT / "specs/contracts/acceptance-conformance-attestation.v1.schema.json"
    jsonschema.validate(
        attestation,
        json.loads(schema_path.read_text(encoding="utf-8")),
        format_checker=jsonschema.FormatChecker(),
    )
    cases = attestation["cases"]
    expected_counts = {
        "total": len(cases),
        **{
            outcome: sum(case["status"] == outcome for case in cases)
            for outcome in ("passed", "failed", "skipped")
        },
    }
    if attestation["counts"] != expected_counts:
        raise ValueError("Conformance counts do not match the per-case results.")
    unsigned = {key: value for key, value in attestation.items() if key != "attestation_sha256"}
    if attestation["attestation_sha256"] != _canonical_json_sha256(unsigned):
        raise ValueError("Conformance attestation digest does not match its canonical contents.")


def run(output_path: Path) -> int:
    source_commit = _clean_source_commit()
    environment = os.environ.copy()
    credential_markers = ("TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "API_KEY")
    for variable in list(environment):
        if any(marker in variable.upper() for marker in credential_markers):
            environment.pop(variable)
    environment.update(
        {
            "SIGHTLINE_WORKER_MODE": "mock",
            "CUDA_VISIBLE_DEVICES": "",
            "ROCR_VISIBLE_DEVICES": "",
            "HIP_VISIBLE_DEVICES": "",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_OFFLINE": "1",
            "UV_OFFLINE": "1",
        }
    )
    with tempfile.TemporaryDirectory(prefix="sightline-acceptance-") as temporary:
        junit_path = Path(temporary) / "junit.xml"
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--junitxml",
            str(junit_path),
            *(path.as_posix() for path in SUITE_PATHS),
        ]
        result = subprocess.run(command, cwd=REPO_ROOT, env=environment, check=False)
        if not junit_path.exists():
            raise RuntimeError(f"Pytest produced no JUnit report (exit code {result.returncode}).")
        attestation = build_attestation(source_commit, _read_results(junit_path))
    if _clean_source_commit() != source_commit:
        raise RuntimeError("Acceptance execution changed the source tree or source commit.")
    validate_attestation(attestation)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(attestation, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(attestation["counts"], sort_keys=True))
    print(f"attestation_sha256={attestation['attestation_sha256']}")
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="Path for the JSON attestation")
    args = parser.parse_args()
    try:
        return run(args.output.resolve())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
