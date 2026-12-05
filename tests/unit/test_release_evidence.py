"""Tests for release evidence catalog integrity and coverage."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from packages.core.release_evidence import validate_release_evidence


def _write_catalog(root: Path, artifacts: list[dict[str, object]]) -> None:
    evidence = root / "docs/vision/evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "index.json").write_text(
        json.dumps({"schema_version": "release-evidence-index.v1", "artifacts": artifacts}),
        encoding="utf-8",
    )


def _artifact(root: Path, name: str, gate: int) -> dict[str, object]:
    relative_path = f"docs/vision/evidence/{name}"
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"gate": gate, "result": "recorded"}), encoding="utf-8")
    return {
        "path": relative_path,
        "gate": gate,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def test_catalog_accepts_complete_gate_coverage(tmp_path: Path) -> None:
    entries = [_artifact(tmp_path, f"gate-{gate}.json", gate) for gate in range(1, 8)]
    _write_catalog(tmp_path, entries)

    assert len(validate_release_evidence(tmp_path)) == 7


def test_catalog_rejects_changed_artifact(tmp_path: Path) -> None:
    entry = _artifact(tmp_path, "gate-1.json", 1)
    _write_catalog(tmp_path, [entry])
    (tmp_path / entry["path"]).write_text('{"gate":1,"result":"tampered"}', encoding="utf-8")

    with pytest.raises(ValueError, match="digest mismatch"):
        validate_release_evidence(tmp_path)


def test_catalog_rejects_gate_mismatch(tmp_path: Path) -> None:
    entry = _artifact(tmp_path, "gate-1.json", 2)
    entry["gate"] = 1
    _write_catalog(tmp_path, [entry])

    with pytest.raises(ValueError, match="does not match"):
        validate_release_evidence(tmp_path)


def test_catalog_rejects_unindexed_json(tmp_path: Path) -> None:
    entries = [_artifact(tmp_path, f"gate-{gate}.json", gate) for gate in range(1, 8)]
    evidence = tmp_path / "docs/vision/evidence"
    (evidence / "unindexed.json").write_text('{"gate":1}', encoding="utf-8")
    _write_catalog(tmp_path, entries)

    with pytest.raises(ValueError, match="omits JSON artifacts"):
        validate_release_evidence(tmp_path)


def test_catalog_rejects_path_traversal(tmp_path: Path) -> None:
    _write_catalog(
        tmp_path,
        [{"path": "docs/vision/evidence/../../secret.json", "gate": 1, "sha256": "0" * 64}],
    )

    with pytest.raises(ValueError, match="escapes"):
        validate_release_evidence(tmp_path)
