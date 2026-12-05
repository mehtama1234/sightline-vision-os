"""Validation for immutable, consent-backed learning dataset revision manifests."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import jsonschema

from packages.core.learning_consent import verify_learning_consent_history

_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "specs/contracts"


@lru_cache(maxsize=2)
def _schema(schema_version: str) -> dict[str, Any]:
    filenames = {
        "learning-dataset-revision.v1": "learning-dataset-revision.schema.json",
        "learning-dataset-revision.v2": "learning-dataset-revision-v2.schema.json",
    }
    try:
        path = _CONTRACTS_DIR / filenames[schema_version]
    except KeyError as exc:
        raise jsonschema.ValidationError("Unsupported learning dataset revision version.") from exc
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def validate_learning_dataset_revision(manifest: dict[str, Any]) -> None:
    """Validate the versioned immutable dataset manifest schema."""
    schema_version = manifest.get("schema_version")
    if not isinstance(schema_version, str):
        raise jsonschema.ValidationError("Dataset revision schema_version is required.")
    jsonschema.validate(manifest, _schema(schema_version), format_checker=jsonschema.FormatChecker())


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
    schema_version = manifests[0].get("schema_version")
    previous: str | None = None
    for index, manifest in enumerate(manifests, start=1):
        try:
            validate_learning_dataset_revision(manifest)
        except jsonschema.ValidationError:
            return False
        if (
            manifest.get("dataset_id") != dataset_id
            or manifest.get("tenant_principal_id") != tenant_id
            or manifest.get("schema_version") != schema_version
            or type(manifest.get("revision")) is not int
            or manifest.get("revision") != index
            or manifest.get("parent_revision_sha256") != previous
            or manifest.get("manifest_sha256") != learning_dataset_revision_sha256(manifest)
        ):
            return False
        previous = str(manifest["manifest_sha256"])
    return True


def verify_learning_dataset_evaluation_eligibility(
    manifests: list[dict[str, Any]],
    consent_histories: dict[str, list[dict[str, Any]]],
    current_review_receipts: dict[str, str],
    *,
    tenant_principal_id: str,
) -> bool:
    """Fail closed unless every admitted source remains consented and currently reviewed.

    `current_review_receipts` must contain only the latest approved, tenant-owned
    receipt digest for each consent ID. This helper validates supplied state; it does
    not load or authenticate that state itself.
    """
    if not manifests or not verify_learning_dataset_history(manifests):
        return False
    if any(item.get("tenant_principal_id") != tenant_principal_id for item in manifests):
        return False
    for manifest in manifests:
        source = manifest["source"]
        consent_id = source["consent_id"]
        history = consent_histories.get(consent_id)
        if not history or not verify_learning_consent_history(history):
            return False
        grant = history[0]
        if (
            grant.get("schema_version") != "learning-consent-event.v2"
            or manifest.get("schema_version") != "learning-dataset-revision.v2"
            or not isinstance(grant.get("data_handling_policy"), dict)
            or grant["data_handling_policy"].get("policy_sha256")
            != source.get("data_policy_sha256")
            or grant.get("consent_id") != consent_id
            or grant.get("tenant_principal_id") != tenant_principal_id
            or grant.get("event_sha256") != source["consent_event_sha256"]
            or grant.get("bundle_sha256") != source["bundle_sha256"]
            or grant.get("claim_id") != source["claim_id"]
            or grant.get("review_receipt_sha256") != source["review_receipt_sha256"]
            or current_review_receipts.get(consent_id) != source["review_receipt_sha256"]
            or grant.get("use_scope") != manifest["use_scope"]
            or grant.get("policy_revision") != manifest["policy_revision"]
        ):
            return False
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
