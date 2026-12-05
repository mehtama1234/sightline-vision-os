"""Content-addressed media asset store backed by StorageRepository & CasBlobStore (Invariant 1)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from packages.core.c2pa import sign_c2pa_manifest, verify_c2pa_manifest
from packages.core.models import AssetCreateRequest, AssetRecord, MediaType
from packages.storage.cas import BlobStore, CasBlobStore
from packages.storage.repository import (
    DEFAULT_TENANT_PRINCIPAL_ID,
    SqliteRepository,
    StorageRepository,
)


class ContentAddressedAssetStore:
    """Content-addressed store keyed by 64-hex SHA-256 digest, persisted to SQLite/Postgres + CAS."""

    def __init__(
        self,
        repository: StorageRepository | None = None,
        cas_store: BlobStore | None = None,
    ) -> None:
        self._repository: StorageRepository = repository or SqliteRepository("sqlite:///:memory:")
        self._cas_store: BlobStore = cas_store or CasBlobStore()

    @property
    def cas_store(self) -> BlobStore:
        return self._cas_store

    def register(
        self,
        request: AssetCreateRequest,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
        filename: str | None = None,
        content_type: str | None = None,
        byte_size: int | None = None,
    ) -> AssetRecord:
        """Register or return an existing SHA-256 pinned media asset."""
        existing = self._repository.get_asset(
            request.payload_sha256,
            tenant_principal_id=tenant_principal_id,
        )
        if existing is not None:
            return existing

        manifest = sign_c2pa_manifest(
            asset_sha256=request.payload_sha256,
            claim_generator="sightline-ingest-gateway-v2",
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
            asset_id=(
                f"ast-{hashlib.sha256(tenant_principal_id.encode()).hexdigest()[:12]}-"
                f"{request.payload_sha256[:12]}"
            ),
            media_type=request.media_type,
            payload_sha256=request.payload_sha256,
            storage_uri=request.storage_uri,
            c2pa_verified=effective_c2pa,
            c2pa_manifest=manifest,
            registered_at=datetime.now(UTC).isoformat(),
            filename=filename,
            content_type=content_type,
            byte_size=byte_size,
        )
        return self._repository.save_asset(
            record,
            tenant_principal_id=tenant_principal_id,
            filename=filename,
            content_type=content_type,
            byte_size=byte_size,
        )

    def upload_bytes(
        self,
        data: bytes,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
        media_type: MediaType = "image",
        filename: str | None = None,
        content_type: str | None = None,
        c2pa_verified: bool = True,
    ) -> AssetRecord:
        """Persist raw bytes into the verified tenant namespace and register metadata."""
        digest, _location = self._cas_store.put_bytes(
            data, tenant_principal_id=tenant_principal_id
        )
        req = AssetCreateRequest(
            media_type=media_type,
            payload_sha256=digest,
            storage_uri=self._cas_store.uri_for(
                digest, tenant_principal_id=tenant_principal_id
            ),
            c2pa_verified=c2pa_verified,
        )
        return self.register(
            req,
            tenant_principal_id=tenant_principal_id,
            filename=filename,
            content_type=content_type,
            byte_size=len(data),
        )

    def get(
        self,
        payload_sha256: str,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> AssetRecord | None:
        return self._repository.get_asset(
            payload_sha256,
            tenant_principal_id=tenant_principal_id,
        )

    def count(self) -> int:
        return self._repository.count_assets()
