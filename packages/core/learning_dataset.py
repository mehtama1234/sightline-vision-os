"""Validation for immutable, consent-backed learning dataset revision manifests."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import jsonschema

_SCHEMA_PATH = (
    Path(__file__).resolve().parents[2] / "specs/contracts/learning-dataset-revision.schema.json"
)


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(_SCHEMA_PATH.read_text(encoding="utf-8")))


def validate_learning_dataset_revision(manifest: dict[str, Any]) -> None:
    """Validate the versioned immutable dataset manifest schema."""
    jsonschema.validate(manifest, _schema(), format_checker=jsonschema.FormatChecker())


def learning_dataset_revision_sha256(manifest: dict[str, Any]) -> str:
    """Hash canonical manifest content without its self digest."""
    payload = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def verify_learning_dataset_history(manifests: list[dict[str, Any]]) -> bool:
    """Check one dataset's sequence, tenant, parent links, schemas, and digests."""
    if not manifests:
        return True
    dataset_id = manifests[0].get("dataset_id")
    tenant_id = manifests[0].get("tenant_principal_id")
    previous: str | None = None
    for index, manifest in enumerate(manifests, start=1):
        try:
            validate_learning_dataset_revision(manifest)
        except jsonschema.ValidationError:
            return False
        if (
            manifest.get("dataset_id") != dataset_id
            or manifest.get("tenant_principal_id") != tenant_id
            or type(manifest.get("revision")) is not int
            or manifest.get("revision") != index
            or manifest.get("parent_revision_sha256") != previous
            or manifest.get("manifest_sha256") != learning_dataset_revision_sha256(manifest)
        ):
            return False
        previous = str(manifest["manifest_sha256"])
    return True


def validate_learning_dataset_append(
    manifest: dict[str, Any],
    history: list[dict[str, Any]],
    *,
    tenant_principal_id: str,
) -> None:
    """Require a valid next immutable revision extending the tenant's current chain tip."""
    validate_learning_dataset_revision(manifest)
    if not verify_learning_dataset_history(history):
        raise ValueError("Existing learning dataset history failed chain verification.")
    expected_revision = len(history) + 1
    expected_parent = history[-1]["manifest_sha256"] if history else None
    expected_dataset_id = history[0]["dataset_id"] if history else manifest["dataset_id"]
    if manifest["tenant_principal_id"] != tenant_principal_id:
        raise ValueError("Learning dataset tenant does not match the authenticated tenant.")
    if manifest["dataset_id"] != expected_dataset_id:
        raise ValueError("Learning dataset revision cannot change dataset identity.")
    if manifest["revision"] != expected_revision:
        raise ValueError("Learning dataset revision is not the next sequence number.")
    if manifest["parent_revision_sha256"] != expected_parent:
        raise ValueError("Learning dataset revision does not extend the current chain tip.")
    if manifest["manifest_sha256"] != learning_dataset_revision_sha256(manifest):
        raise ValueError("Learning dataset revision digest is invalid.")
    if not verify_learning_dataset_history([*history, manifest]):
        raise ValueError("Learning dataset revision breaks the manifest chain.")
