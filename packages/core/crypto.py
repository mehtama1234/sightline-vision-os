"""Canonical SHA-256 hashing, Evidence Bundle builder, and tamper verification (Invariant 1)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import jsonschema

from packages.core.models import (
    FUNDAMENTAL_LIMITS,
    EvidenceBundle,
)

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
CANONICAL_EVIDENCE_BUNDLE_SCHEMA = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "specs"
        / "contracts"
        / "canonical-evidence-bundle.schema.json"
    ).read_text(encoding="utf-8")
)
_CANONICAL_EVIDENCE_BUNDLE_VALIDATOR = jsonschema.Draft202012Validator(
    CANONICAL_EVIDENCE_BUNDLE_SCHEMA
)


def is_valid_sha256(value: Any) -> bool:
    """Return True iff value is a lowercase 64-hex SHA-256 string."""
    return isinstance(value, str) and bool(SHA256_RE.match(value))


def sha256_bytes(data: bytes) -> str:
    """Compute lowercase hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def canonical_json(payload: Any) -> str:
    """Serialize payload into deterministic canonical JSON (sorted keys, compact separators)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def compute_params_hash(params: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash over a pipeline parameter dictionary."""
    return sha256_bytes(canonical_json(params).encode("utf-8"))


def compute_bundle_sha256(doc: dict[str, Any]) -> str:
    """Compute canonical bundle_sha256 excluding the bundle_sha256 field itself.

    Matches specs/acceptance/test_invariants.py::compute_bundle_sha256 byte-for-byte.
    """
    payload = {k: v for k, v in doc.items() if k != "bundle_sha256"}
    return sha256_bytes(canonical_json(payload).encode("utf-8"))


def scope_evidence_bundle_to_tenant(
    doc: dict[str, Any], tenant_principal_id: str
) -> dict[str, Any]:
    """Bind a deterministic run identity to its verified tenant before persistence.

    The raw tenant ID is not included in the public identifier. Its SHA-256 fingerprint
    is a stable pseudonym, not a confidentiality control: callers who can guess tenant
    IDs can hash candidates offline. The fingerprint makes otherwise identical tenant
    executions produce distinct canonical bundle digests while preserving same-tenant
    replay IDs.
    """
    if not tenant_principal_id.strip():
        raise ValueError("tenant_principal_id must not be empty")
    run_id = doc.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise ValueError("Evidence Bundle run_id must be a non-empty string")
    tenant_fingerprint = sha256_bytes(tenant_principal_id.encode("utf-8"))
    run_id_base = re.sub(r"-tenant-[a-f0-9]{64}$", "", run_id)
    doc["run_id"] = f"{run_id_base}-tenant-{tenant_fingerprint}"
    doc["bundle_sha256"] = compute_bundle_sha256(doc)
    return doc


def build_evidence_bundle(doc: dict[str, Any]) -> EvidenceBundle:
    """Attach canonical bundle_sha256 and validate as an EvidenceBundle."""
    payload = {k: v for k, v in doc.items() if k != "bundle_sha256" and v is not None}
    payload.setdefault("schema_version", "1.0.0")
    payload["bundle_sha256"] = compute_bundle_sha256(payload)
    return EvidenceBundle.model_validate(payload)


def verify_evidence_bundle(bundle: dict[str, Any] | EvidenceBundle) -> tuple[bool, list[str]]:
    """Verify SHA-256 integrity and canonical bundle hash without trusting stored digest."""
    doc = (
        bundle.model_dump(mode="json", exclude_none=True)
        if isinstance(bundle, EvidenceBundle)
        else dict(bundle)
    )
    errors: list[str] = []

    for field_name in ("input_sha256", "params_hash", "bundle_sha256"):
        val = doc.get(field_name)
        if not is_valid_sha256(val):
            errors.append(f"invalid_{field_name}")

    if doc.get("fundamental_limit") not in FUNDAMENTAL_LIMITS:
        errors.append("invalid_fundamental_limit")

    if not isinstance(doc.get("c2pa_verified"), bool):
        errors.append("invalid_c2pa_verified")

    if is_valid_sha256(doc.get("bundle_sha256")):
        expected = compute_bundle_sha256(doc)
        if doc["bundle_sha256"] != expected:
            errors.append("bundle_sha256_tamper_mismatch")

    return (len(errors) == 0, errors)


def verify_canonical_evidence_bundle(
    bundle: dict[str, Any] | EvidenceBundle,
) -> tuple[bool, list[str]]:
    """Validate the platform-neutral Evidence Bundle envelope and provenance shape."""
    doc = (
        bundle.model_dump(mode="json", exclude_none=True)
        if isinstance(bundle, EvidenceBundle)
        else dict(bundle)
    )
    errors = sorted(
        error.message for error in _CANONICAL_EVIDENCE_BUNDLE_VALIDATOR.iter_errors(doc)
    )
    return not errors, errors
