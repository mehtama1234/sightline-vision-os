"""In-memory content-addressed media asset store keyed by payload_sha256 (Invariant 1)."""

from __future__ import annotations

from datetime import UTC, datetime

from packages.core.c2pa import sign_c2pa_manifest, verify_c2pa_manifest
from packages.core.models import AssetCreateRequest, AssetRecord


class ContentAddressedAssetStore:
    """Content-addressed store keyed by 64-hex SHA-256 digest."""

    def __init__(self) -> None:
        self._assets: dict[str, AssetRecord] = {}

    def register(self, request: AssetCreateRequest) -> AssetRecord:
        """Register or return an existing SHA-256 pinned media asset."""
        existing = self._assets.get(request.payload_sha256)
        if existing is not None:
            return existing

        manifest = sign_c2pa_manifest(
            asset_sha256=request.payload_sha256,
            claim_generator="sightline-ingest-gateway-v1",
            actions=["c2pa.opened", "sightline.sha256_pin"],
            metadata={
                "media_type": request.media_type,
                "storage_uri": request.storage_uri,
                "client_asserted_c2pa": request.c2pa_verified,
            },
        )
        manifest_valid = verify_c2pa_manifest(
            manifest,
            expected_asset_sha256=request.payload_sha256,
        )
        effective_c2pa = bool(request.c2pa_verified and manifest_valid)
        if not effective_c2pa:
            manifest = manifest.model_copy(update={"verified": False})

        record = AssetRecord(
            asset_id=f"ast-{request.payload_sha256[:12]}",
            media_type=request.media_type,
            payload_sha256=request.payload_sha256,
            storage_uri=request.storage_uri,
            c2pa_verified=effective_c2pa,
            c2pa_manifest=manifest,
            registered_at=datetime.now(UTC).isoformat(),
        )
        self._assets[request.payload_sha256] = record
        return record

    def get(self, payload_sha256: str) -> AssetRecord | None:
        return self._assets.get(payload_sha256)

    def count(self) -> int:
        return len(self._assets)

    def clear(self) -> None:
        self._assets.clear()
