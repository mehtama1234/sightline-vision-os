"""Integrity checks for the platform's dated release-evidence catalog."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

EVIDENCE_DIRECTORY = PurePosixPath("docs/vision/evidence")
_GATE_PREFIX = re.compile(r"^([1-7])(?:\b|[-_])")


def _gate_number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 7 else None
    if isinstance(value, str):
        match = _GATE_PREFIX.match(value)
        if match:
            return int(match.group(1))
    return None


def validate_release_evidence(root: Path) -> list[dict[str, Any]]:
    """Validate every indexed evidence artifact and require coverage of all seven gates."""
    root = root.resolve()
    evidence_root = (root / EVIDENCE_DIRECTORY).resolve()
    index_path = evidence_root / "index.json"
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read evidence index: {error}") from error
    if not isinstance(index, dict) or index.get("schema_version") != "release-evidence-index.v1":
        raise ValueError("Evidence index has an unsupported schema_version.")
    entries = index.get("artifacts")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Evidence index must contain a non-empty artifacts array.")

    indexed_paths: set[str] = set()
    covered_gates: set[int] = set()
    for position, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"Evidence index entry {position} must be an object.")
        relative_path = entry.get("path")
        gate = _gate_number(entry.get("gate"))
        expected_digest = entry.get("sha256")
        if not isinstance(relative_path, str) or gate is None:
            raise ValueError(f"Evidence index entry {position} requires a valid path and gate 1-7.")
        if relative_path in indexed_paths:
            raise ValueError(f"Evidence index contains duplicate path: {relative_path}")
        indexed_paths.add(relative_path)
        normalized = PurePosixPath(relative_path)
        if normalized.is_absolute() or ".." in normalized.parts:
            raise ValueError(f"Evidence path escapes the repository: {relative_path}")
        artifact_path = (root / normalized).resolve()
        if artifact_path.parent != evidence_root or not artifact_path.is_file():
            raise ValueError(
                f"Evidence artifact is missing or outside its catalog: {relative_path}"
            )
        data = artifact_path.read_bytes()
        actual_digest = hashlib.sha256(data).hexdigest()
        if not isinstance(expected_digest, str) or actual_digest != expected_digest:
            raise ValueError(f"Evidence artifact digest mismatch: {relative_path}")
        try:
            record = json.loads(data)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"Evidence artifact is not valid JSON: {relative_path}") from error
        if not isinstance(record, dict):
            raise ValueError(f"Evidence artifact must be a JSON object: {relative_path}")
        recorded_gate = _gate_number(record.get("gate"))
        if recorded_gate is None or recorded_gate != gate:
            raise ValueError(f"Evidence gate does not match its catalog entry: {relative_path}")
        covered_gates.add(gate)

    actual_paths = {
        str(EVIDENCE_DIRECTORY / path.name)
        for path in evidence_root.glob("*.json")
        if path.name != "index.json"
    }
    missing = sorted(actual_paths - indexed_paths)
    if missing:
        raise ValueError(f"Evidence index omits JSON artifacts: {', '.join(missing)}")
    if actual_paths != indexed_paths:
        stale = sorted(indexed_paths - actual_paths)
        if stale:
            raise ValueError(f"Evidence index references absent JSON artifacts: {', '.join(stale)}")
    missing_gates = sorted(set(range(1, 8)) - covered_gates)
    if missing_gates:
        raise ValueError(f"Evidence index has no artifact for gates: {missing_gates}")
    return entries
