"""Validation for immutable, non-compensatory learning evaluation receipts.

This verifies structure and content integrity, not the authenticity or correctness of
metrics. A verified receipt is not model-activation authorization.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import jsonschema
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

_SCHEMA_PATH_V1 = (
    Path(__file__).resolve().parents[2] / "specs/contracts/learning-evaluation-result.schema.json"
)
_SCHEMA_PATH_V2 = (
    Path(__file__).resolve().parents[2] / "specs/contracts/learning-evaluation-result.v2.schema.json"
)

_RUNNER_REQUEST_FIELDS = (
    "evaluation_id",
    "tenant_binding_sha256",
    "dataset_id",
    "dataset_revision_sha256",
    "candidate_model_sha256",
    "baseline_model_sha256",
    "suite_revision",
    "runner_image_sha256",
    "gate_results",
    "decision",
    "created_at",
)


@lru_cache(maxsize=2)
def _schema(version: int) -> dict[str, Any]:
    path = _SCHEMA_PATH_V2 if version == 2 else _SCHEMA_PATH_V1
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def learning_evaluation_result_sha256(result: dict[str, Any]) -> str:
    """Hash canonical receipt content without its self digest."""
    payload = {key: value for key, value in result.items() if key != "result_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def learning_evaluation_tenant_binding_sha256(tenant_principal_id: str) -> str:
    """Return a domain-separated pseudonymous binding for signed runner submissions."""
    payload = b"sightline-learning-evaluation-tenant.v1\x00" + tenant_principal_id.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def learning_evaluation_runner_statement_bytes(payload: dict[str, Any]) -> bytes:
    """Canonical bytes an isolated runner signs; server-derived fields are excluded."""
    attestation = payload["runner_attestation"]
    statement = {key: payload[key] for key in _RUNNER_REQUEST_FIELDS}
    statement["schema_version"] = "learning-evaluation-result.v2"
    statement["runner_attestation"] = {
        "runner_id": attestation["runner_id"],
        "key_id": attestation["key_id"],
        "public_key_base64": attestation["public_key_base64"],
    }
    canonical = json.dumps(statement, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return canonical.encode("utf-8")


def sign_learning_evaluation_runner_submission(
    submission: dict[str, Any],
    *,
    runner_id: str,
    key_id: str,
    public_key_base64: str,
    sign: Callable[[bytes], bytes],
) -> dict[str, Any]:
    """Create a canonical receipt using a software key or external signing service."""
    if "schema_version" in submission:
        raise ValueError("Runner submissions omit the server-selected schema version.")
    if "runner_attestation" in submission or "tenant_principal_id" in submission:
        raise ValueError("Runner submissions cannot include server-owned receipt fields.")
    if not runner_id or not key_id:
        raise ValueError("Runner and key IDs must be non-empty.")

    public_key = _decode_canonical_base64(public_key_base64, 32)
    if public_key is None:
        raise ValueError("Runner public key must be canonical base64 Ed25519 key bytes.")
    attestation = {
        "runner_id": runner_id,
        "key_id": key_id,
        "public_key_base64": public_key_base64,
    }
    statement_payload = {
        **submission,
        "schema_version": "learning-evaluation-result.v2",
        "runner_attestation": attestation,
    }
    statement_bytes = learning_evaluation_runner_statement_bytes(statement_payload)
    signature = sign(statement_bytes)
    if not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError("Runner signer must return a 64-byte Ed25519 signature.")
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, statement_bytes)
    except InvalidSignature as exc:
        raise ValueError("Runner signer did not produce a signature for the supplied public key.") from exc
    return {
        **submission,
        "runner_attestation": {
            **attestation,
            "signature_base64": base64.b64encode(signature).decode("ascii"),
        },
    }


def _decode_canonical_base64(value: Any, expected_length: int) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        return None
    if len(decoded) != expected_length or base64.b64encode(decoded).decode("ascii") != value:
        return None
    return decoded


def verify_learning_evaluation_runner_signature(payload: dict[str, Any]) -> bool:
    """Verify an Ed25519 runner signature without deciding whether its key is trusted."""
    try:
        attestation = payload["runner_attestation"]
        public_bytes = _decode_canonical_base64(attestation["public_key_base64"], 32)
        signature = _decode_canonical_base64(attestation["signature_base64"], 64)
        if public_bytes is None or signature is None:
            return False
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(
            signature, learning_evaluation_runner_statement_bytes(payload)
        )
        return True
    except (KeyError, TypeError, ValueError, InvalidSignature):
        return False


def verify_trusted_learning_evaluation_runner(
    payload: dict[str, Any],
    trusted_keys: dict[str, dict[str, Any]],
    *,
    tenant_principal_id: str,
) -> bool:
    """Verify tenant, signer, suite, and runner image against active trust policy."""
    try:
        attestation = payload["runner_attestation"]
        key_id = attestation["key_id"]
        trusted = trusted_keys.get(key_id)
        if not isinstance(trusted, dict):
            return False
        if trusted.get("runner_id") != attestation.get("runner_id"):
            return False
        if trusted.get("public_key_base64") != attestation.get("public_key_base64"):
            return False
        if trusted.get("runner_image_sha256") != payload.get("runner_image_sha256"):
            return False
        allowed_suites = trusted.get("allowed_suite_revisions")
        if (
            not isinstance(allowed_suites, list)
            or not all(isinstance(revision, str) and revision for revision in allowed_suites)
            or payload.get("suite_revision") not in allowed_suites
        ):
            return False
        if payload.get("tenant_binding_sha256") != learning_evaluation_tenant_binding_sha256(
            tenant_principal_id
        ):
            return False
        return verify_learning_evaluation_runner_signature(payload)
    except (KeyError, TypeError):
        return False


def verify_learning_evaluation_result(result: dict[str, Any]) -> bool:
    """Verify shape, exact gate coverage, non-compensatory decision, and digest."""
    version = result.get("schema_version")
    if version not in {"learning-evaluation-result.v1", "learning-evaluation-result.v2"}:
        return False
    schema_version = 2 if version.endswith(".v2") else 1
    try:
        jsonschema.validate(result, _schema(schema_version), format_checker=jsonschema.FormatChecker())
    except (jsonschema.ValidationError, OSError, json.JSONDecodeError):
        return False
    if schema_version == 2 and (
        result["tenant_binding_sha256"]
        != learning_evaluation_tenant_binding_sha256(result["tenant_principal_id"])
        or not verify_learning_evaluation_runner_signature(result)
    ):
        return False
    gate_results = result["gate_results"]
    if sorted(item["invariant_id"] for item in gate_results) != list(range(1, 9)):
        return False
    all_pass = all(item["passed"] and item["gate_status"] == "PASS" for item in gate_results)
    if result["decision"] != ("PASS" if all_pass else "FAIL"):
        return False
    return bool(result["result_sha256"] == learning_evaluation_result_sha256(result))
