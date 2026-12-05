"""Content-Addressed Media Blob Store (`data/cas/<sha256[:2]>/<sha256>`)."""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Protocol, cast

from packages.core.crypto import is_valid_sha256, sha256_bytes

DEFAULT_CAS_DIR = Path("data/cas")
DEFAULT_TENANT_PRINCIPAL_ID = "sightline-local-default"
_CURRENT_TENANT: ContextVar[str] = ContextVar(
    "sightline_cas_tenant", default=DEFAULT_TENANT_PRINCIPAL_ID
)


def _tenant_namespace(tenant_principal_id: str | None = None) -> str:
    tenant = (
        tenant_principal_id
        if tenant_principal_id is not None
        else _CURRENT_TENANT.get()
    )
    if not tenant.strip():
        raise ValueError("CAS tenant principal ID must not be blank.")
    return hashlib.sha256(tenant.encode("utf-8")).hexdigest()


class BlobStore(Protocol):
    """The verified content-addressed byte interface used by APIs and CPU workers."""

    def put_bytes(
        self, data: bytes, *, tenant_principal_id: str | None = None
    ) -> tuple[str, Path | str]: ...

    def tenant_scope(self, tenant_principal_id: str) -> AbstractContextManager[None]: ...

    def exists(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool: ...

    def get_bytes(self, sha256: str, *, tenant_principal_id: str | None = None) -> bytes | None: ...

    def verify(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool: ...

    def uri_for(self, sha256: str, *, tenant_principal_id: str | None = None) -> str: ...


def resolve_cas_dir(explicit_dir: str | Path | None = None) -> Path:
    """Resolve the CAS root directory from explicit argument or SIGHTLINE_CAS_DIR."""
    if explicit_dir is not None:
        return Path(explicit_dir)
    env_dir = os.environ.get("SIGHTLINE_CAS_DIR")
    if env_dir and env_dir.strip():
        return Path(env_dir.strip())
    return DEFAULT_CAS_DIR


class CasBlobStore:
    """Content-addressed blob storage partitioned by first 2 hex characters of SHA-256."""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self._root = resolve_cas_dir(root_dir)
        self._root.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def tenant_scope(self, tenant_principal_id: str) -> Iterator[None]:
        """Set the tenant used by worker CAS reads for the current request context."""
        if not tenant_principal_id.strip():
            raise ValueError("CAS tenant principal ID must not be blank.")
        token = _CURRENT_TENANT.set(tenant_principal_id)
        try:
            yield
        finally:
            _CURRENT_TENANT.reset(token)

    @property
    def root_dir(self) -> Path:
        return self._root

    def _safe_blob_path(self, digest: str, tenant_principal_id: str | None = None) -> Path:
        if not is_valid_sha256(digest):
            raise ValueError(f"Invalid SHA-256 digest for CAS lookup: {digest!r}")
        subdir = self._root / "tenants" / _tenant_namespace(tenant_principal_id) / digest[:2]
        candidate = (subdir / digest).resolve()
        root_resolved = self._root.resolve()
        if root_resolved not in candidate.parents:
            raise ValueError(f"Resolved CAS path escapes root directory: {digest!r}")
        return candidate

    def put_bytes(
        self, data: bytes, *, tenant_principal_id: str | None = None
    ) -> tuple[str, Path]:
        """Store raw bytes atomically in the namespace of the owning tenant."""
        digest = sha256_bytes(data)
        target = self._safe_blob_path(digest, tenant_principal_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            try:
                existing = self.get_bytes(digest, tenant_principal_id=tenant_principal_id)
            except ValueError as exc:
                raise ValueError(f"Existing local CAS object is corrupt: {digest}") from exc
            if existing != data:
                raise ValueError(f"Existing local CAS object is corrupt: {digest}")
            return digest, target

        fd, tmp_name = tempfile.mkstemp(prefix=".cas-", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return digest, target

    def exists(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool:
        """Return True iff a valid SHA-256 blob exists in the CAS."""
        if not is_valid_sha256(sha256):
            return False
        return self.get_path(sha256, tenant_principal_id=tenant_principal_id) is not None

    def get_path(self, sha256: str, *, tenant_principal_id: str | None = None) -> Path | None:
        """Return the resolved path to a stored blob, or None if absent."""
        target = self._safe_blob_path(sha256, tenant_principal_id)
        if target.is_file():
            return target
        # Older local/demo databases used one global CAS root. Preserve reads for
        # the local-default principal only; tenant principals never fall back.
        tenant = (
            tenant_principal_id
            if tenant_principal_id is not None
            else _CURRENT_TENANT.get()
        )
        if tenant == DEFAULT_TENANT_PRINCIPAL_ID:
            legacy = self._root / sha256[:2] / sha256
            if legacy.is_file():
                return legacy
        return None

    def get_bytes(self, sha256: str, *, tenant_principal_id: str | None = None) -> bytes | None:
        """Read raw bytes for a stored SHA-256 blob, or return None if absent."""
        target = self.get_path(sha256, tenant_principal_id=tenant_principal_id)
        if target is None:
            return None
        data = target.read_bytes()
        if sha256_bytes(data) != sha256:
            raise ValueError(f"Local CAS integrity check failed: {sha256}")
        return data

    def verify(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool:
        """Verify a stored object with bounded memory and return False when absent."""
        target = self.get_path(sha256, tenant_principal_id=tenant_principal_id)
        if target is None:
            return False
        with target.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != sha256:
            raise ValueError(f"Local CAS integrity check failed: {sha256}")
        return True

    def uri_for(self, sha256: str, *, tenant_principal_id: str | None = None) -> str:
        if not is_valid_sha256(sha256):
            raise ValueError(f"Invalid SHA-256 digest: {sha256!r}")
        namespace = _tenant_namespace(tenant_principal_id)
        return f"cas://tenants/{namespace}/{sha256[:2]}/{sha256}"

    @staticmethod
    def format_uri(sha256: str) -> str:
        """Return canonical CAS URI `cas://<sha[:2]>/<sha>`."""
        if not is_valid_sha256(sha256):
            raise ValueError(f"Invalid SHA-256 digest: {sha256!r}")
        return f"cas://{sha256[:2]}/{sha256}"


class S3CasBlobStore:
    """S3/R2 compatible immutable CAS with digest verification on every read."""

    def __init__(
        self,
        bucket: str,
        *,
        prefix: str = "sightline-cas",
        endpoint_url: str | None = None,
        region_name: str | None = None,
        client: Any | None = None,
    ) -> None:
        if not bucket or not bucket.strip():
            raise ValueError("S3 CAS bucket must be configured.")
        self.bucket = bucket.strip()
        self.prefix = prefix.strip("/")
        if client is None:
            try:
                import boto3
            except ImportError as exc:
                raise RuntimeError("S3 CAS requires the 's3' optional dependency (boto3).") from exc
            client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region_name)
        self._client = client

    @contextmanager
    def tenant_scope(self, tenant_principal_id: str) -> Iterator[None]:
        """Set the tenant used by worker CAS reads for the current request context."""
        if not tenant_principal_id.strip():
            raise ValueError("CAS tenant principal ID must not be blank.")
        token = _CURRENT_TENANT.set(tenant_principal_id)
        try:
            yield
        finally:
            _CURRENT_TENANT.reset(token)

    def _key(self, sha256: str, tenant_principal_id: str | None = None) -> str:
        if not is_valid_sha256(sha256):
            raise ValueError(f"Invalid SHA-256 digest for CAS lookup: {sha256!r}")
        namespace = _tenant_namespace(tenant_principal_id)
        path = f"tenants/{namespace}/{sha256[:2]}/{sha256}"
        return f"{self.prefix}/{path}" if self.prefix else path

    def _legacy_key(self, sha256: str) -> str:
        return f"{self.prefix}/{sha256[:2]}/{sha256}" if self.prefix else f"{sha256[:2]}/{sha256}"

    @staticmethod
    def _is_not_found(exc: Exception) -> bool:
        response = getattr(exc, "response", None)
        if not isinstance(response, dict):
            return False
        error = response.get("Error", {})
        return isinstance(error, dict) and str(error.get("Code")) in {
            "404", "NoSuchKey", "NotFound",
        }

    @staticmethod
    def _is_conditional_conflict(exc: Exception) -> bool:
        response = getattr(exc, "response", None)
        if not isinstance(response, dict):
            return False
        error = response.get("Error", {})
        metadata = response.get("ResponseMetadata", {})
        code = str(error.get("Code", "")) if isinstance(error, dict) else ""
        status = metadata.get("HTTPStatusCode") if isinstance(metadata, dict) else None
        return code in {"409", "412", "ConditionalRequestConflict", "PreconditionFailed"} or status in {409, 412}

    def _verify_existing(self, key: str, digest: str, data: bytes) -> bool:
        try:
            existing = self._client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            if self._is_not_found(exc):
                return False
            raise
        stored = existing["Body"].read()
        metadata = existing.get("Metadata", {})
        metadata_digest = metadata.get("sha256") if isinstance(metadata, dict) else None
        if (
            sha256_bytes(stored) != digest
            or stored != data
            or (metadata_digest is not None and metadata_digest != digest)
        ):
            raise ValueError(f"Existing S3 CAS object is corrupt or inconsistent: {key}")
        return True

    def _put_if_absent(self, key: str, digest: str, data: bytes) -> None:
        kwargs = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": data,
            "ContentLength": len(data),
            "Metadata": {"sha256": digest},
            "IfNoneMatch": "*",
        }
        try:
            self._client.put_object(**kwargs)
            return
        except Exception as exc:
            if not self._is_conditional_conflict(exc):
                raise
            if self._verify_existing(key, digest, data):
                return
        try:
            self._client.put_object(**kwargs)
            return
        except Exception as exc:
            if not self._is_conditional_conflict(exc):
                raise
            if self._verify_existing(key, digest, data):
                return
            raise ValueError(f"S3 conditional create still conflicted after one retry: {key}") from exc

    def put_bytes(
        self, data: bytes, *, tenant_principal_id: str | None = None
    ) -> tuple[str, str]:
        digest = sha256_bytes(data)
        key = self._key(digest, tenant_principal_id)
        try:
            existing = self._client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            if not self._is_not_found(exc):
                raise
        else:
            stored = existing["Body"].read()
            metadata = existing.get("Metadata", {})
            metadata_digest = metadata.get("sha256") if isinstance(metadata, dict) else None
            if sha256_bytes(stored) != digest or stored != data or (
                metadata_digest is not None and metadata_digest != digest
            ):
                raise ValueError(f"Existing S3 CAS object is corrupt or inconsistent: {key}")
            return digest, self.uri_for(digest, tenant_principal_id=tenant_principal_id)

        self._put_if_absent(key, digest, data)
        return digest, self.uri_for(digest, tenant_principal_id=tenant_principal_id)

    def exists(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool:
        if not is_valid_sha256(sha256):
            return False
        key = self._key(sha256, tenant_principal_id)
        keys = [key]
        tenant = tenant_principal_id or _CURRENT_TENANT.get()
        if tenant == DEFAULT_TENANT_PRINCIPAL_ID:
            keys.append(self._legacy_key(sha256))
        for candidate in keys:
            try:
                self._client.head_object(Bucket=self.bucket, Key=candidate)
                return True
            except Exception as exc:
                if not self._is_not_found(exc):
                    raise
        return False

    def get_bytes(self, sha256: str, *, tenant_principal_id: str | None = None) -> bytes | None:
        key = self._key(sha256, tenant_principal_id)
        tenant = tenant_principal_id or _CURRENT_TENANT.get()
        candidates = [key]
        if tenant == DEFAULT_TENANT_PRINCIPAL_ID:
            candidates.append(self._legacy_key(sha256))
        response = None
        for candidate in candidates:
            try:
                response = self._client.get_object(Bucket=self.bucket, Key=candidate)
                key = candidate
                break
            except Exception as exc:
                if not self._is_not_found(exc):
                    raise
        if response is None:
            return None
        data = cast(bytes, response["Body"].read())
        if sha256_bytes(data) != sha256:
            raise ValueError(f"S3 CAS integrity check failed for {key}")
        metadata = response.get("Metadata", {})
        stored_digest = metadata.get("sha256") if isinstance(metadata, dict) else None
        if stored_digest is not None and stored_digest != sha256:
            raise ValueError(f"S3 CAS metadata digest mismatch for {key}")
        return data

    def verify(self, sha256: str, *, tenant_principal_id: str | None = None) -> bool:
        """Stream a full object read to verify its digest without buffering the bytes."""
        key = self._key(sha256, tenant_principal_id)
        tenant = tenant_principal_id or _CURRENT_TENANT.get()
        candidates = [key]
        if tenant == DEFAULT_TENANT_PRINCIPAL_ID:
            candidates.append(self._legacy_key(sha256))
        response = None
        for candidate in candidates:
            try:
                response = self._client.get_object(Bucket=self.bucket, Key=candidate)
                key = candidate
                break
            except Exception as exc:
                if not self._is_not_found(exc):
                    raise
        if response is None:
            return False
        body = response["Body"]
        digest = hashlib.sha256()
        try:
            while True:
                chunk = body.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(cast(bytes, chunk))
        finally:
            close = getattr(body, "close", None)
            if callable(close):
                close()
        if digest.hexdigest() != sha256:
            raise ValueError(f"S3 CAS integrity check failed for {key}")
        metadata = response.get("Metadata", {})
        stored_digest = metadata.get("sha256") if isinstance(metadata, dict) else None
        if stored_digest is not None and stored_digest != sha256:
            raise ValueError(f"S3 CAS metadata digest mismatch for {key}")
        return True

    def uri_for(self, sha256: str, *, tenant_principal_id: str | None = None) -> str:
        return f"s3://{self.bucket}/{self._key(sha256, tenant_principal_id)}"


def create_blob_store(local_dir: str | Path | None = None) -> BlobStore:
    """Select local CAS by default or an explicitly configured S3/R2 bucket."""
    if local_dir is not None:
        return CasBlobStore(local_dir)
    backend = os.getenv("SIGHTLINE_CAS_BACKEND", "local").strip().lower()
    if backend == "local":
        return CasBlobStore(local_dir)
    if backend == "s3":
        bucket = os.getenv("SIGHTLINE_S3_BUCKET", "").strip()
        if not bucket:
            raise ValueError("SIGHTLINE_S3_BUCKET is required when SIGHTLINE_CAS_BACKEND=s3.")
        return S3CasBlobStore(
            bucket,
            prefix=os.getenv("SIGHTLINE_S3_PREFIX", "sightline-cas"),
            endpoint_url=os.getenv("SIGHTLINE_S3_ENDPOINT_URL") or None,
            region_name=os.getenv("SIGHTLINE_S3_REGION") or None,
        )
    raise ValueError(f"Unsupported SIGHTLINE_CAS_BACKEND: {backend!r}")
