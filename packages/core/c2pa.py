"""Deterministic offline C2PA mock signer and tamper-detecting verifier (Invariant 1 & 5)."""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

from packages.core.crypto import canonical_json, is_valid_sha256, sha256_bytes
from packages.core.models import C2PAManifest

DEFAULT_C2PA_SECRET = "sightline-vision-os-offline-c2pa-hmac-key-v1"
DEFAULT_C2PA_ISSUER = "sightline-vision-os-c2pa-mock"


def _signing_key(secret: str | None = None) -> bytes:
    raw = secret if secret is not None else os.environ.get("SIGHTLINE_C2PA_SECRET", DEFAULT_C2PA_SECRET)
    return raw.encode("utf-8")


def _build_signing_payload(
    *,
    asset_sha256: str,
    claim_generator: str,
    issuer: str,
    actions: list[str],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    return {
        "asset_sha256": asset_sha256,
        "claim_generator": claim_generator,
        "issuer": issuer,
        "actions": list(actions),
        "metadata": dict(metadata),
    }


def sign_c2pa_manifest(
    *,
    asset_sha256: str,
    claim_generator: str,
    actions: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    issuer: str = DEFAULT_C2PA_ISSUER,
    secret: str | None = None,
) -> C2PAManifest:
    """Deterministically sign a C2PA manifest with HMAC-SHA256."""
    if not is_valid_sha256(asset_sha256):
        raise ValueError(f"asset_sha256 must be a 64-char lowercase hex SHA-256, got: {asset_sha256!r}")

    action_list = list(actions or ["c2pa.created"])
    meta = dict(metadata or {})
    signing_payload = _build_signing_payload(
        asset_sha256=asset_sha256,
        claim_generator=claim_generator,
        issuer=issuer,
        actions=action_list,
        metadata=meta,
    )
    canonical = canonical_json(signing_payload).encode("utf-8")
    payload_digest = sha256_bytes(canonical)
    signature = hmac.new(_signing_key(secret), canonical, hashlib.sha256).hexdigest()
    manifest_id = f"c2pa-{payload_digest[:12]}"

    return C2PAManifest(
        manifest_id=manifest_id,
        asset_sha256=asset_sha256,
        claim_generator=claim_generator,
        issuer=issuer,
        actions=action_list,
        metadata=meta,
        payload_digest=payload_digest,
        signature_hmac_sha256=signature,
        verified=True,
    )


def verify_c2pa_manifest(
    manifest: C2PAManifest | dict[str, Any],
    *,
    expected_asset_sha256: str | None = None,
    secret: str | None = None,
) -> bool:
    """Verify C2PA manifest payload digest and HMAC-SHA256 signature; detects any tampering."""
    data = manifest.model_dump(mode="json") if isinstance(manifest, C2PAManifest) else dict(manifest)

    asset_sha = data.get("asset_sha256")
    payload_digest = data.get("payload_digest")
    signature = data.get("signature_hmac_sha256")
    claim_generator = data.get("claim_generator")
    issuer = data.get("issuer")
    actions = data.get("actions")
    metadata = data.get("metadata")

    if not (
        isinstance(asset_sha, str)
        and is_valid_sha256(asset_sha)
        and isinstance(payload_digest, str)
        and is_valid_sha256(payload_digest)
        and isinstance(signature, str)
        and is_valid_sha256(signature)
        and isinstance(claim_generator, str)
        and isinstance(issuer, str)
        and isinstance(actions, list)
        and isinstance(metadata, dict)
    ):
        return False

    if expected_asset_sha256 is not None and asset_sha != expected_asset_sha256:
        return False

    signing_payload = _build_signing_payload(
        asset_sha256=asset_sha,
        claim_generator=claim_generator,
        issuer=issuer,
        actions=actions,
        metadata=metadata,
    )
    canonical = canonical_json(signing_payload).encode("utf-8")
    expected_digest = sha256_bytes(canonical)
    if not hmac.compare_digest(payload_digest, expected_digest):
        return False

    expected_manifest_id = f"c2pa-{expected_digest[:12]}"
    if not hmac.compare_digest(str(data.get("manifest_id", "")), expected_manifest_id):
        return False

    expected_signature = hmac.new(_signing_key(secret), canonical, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected_signature)
