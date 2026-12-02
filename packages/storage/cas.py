"""Content-Addressed Media Blob Store (`data/cas/<sha256[:2]>/<sha256>`)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from packages.core.crypto import is_valid_sha256, sha256_bytes

DEFAULT_CAS_DIR = Path("data/cas")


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

    @property
    def root_dir(self) -> Path:
        return self._root

    def _safe_blob_path(self, digest: str) -> Path:
        if not is_valid_sha256(digest):
            raise ValueError(f"Invalid SHA-256 digest for CAS lookup: {digest!r}")
        subdir = self._root / digest[:2]
        candidate = (subdir / digest).resolve()
        root_resolved = self._root.resolve()
        if root_resolved not in candidate.parents:
            raise ValueError(f"Resolved CAS path escapes root directory: {digest!r}")
        return candidate

    def put_bytes(self, data: bytes) -> tuple[str, Path]:
        """Store raw bytes atomically under `<root>/<sha[:2]>/<sha>` and return `(sha256, path)`."""
        digest = sha256_bytes(data)
        target = self._safe_blob_path(digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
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

    def exists(self, sha256: str) -> bool:
        """Return True iff a valid SHA-256 blob exists in the CAS."""
        if not is_valid_sha256(sha256):
            return False
        return self._safe_blob_path(sha256).is_file()

    def get_path(self, sha256: str) -> Path | None:
        """Return the resolved path to a stored blob, or None if absent."""
        target = self._safe_blob_path(sha256)
        return target if target.is_file() else None

    def get_bytes(self, sha256: str) -> bytes | None:
        """Read raw bytes for a stored SHA-256 blob, or return None if absent."""
        target = self.get_path(sha256)
        if target is None:
            return None
        return target.read_bytes()

    @staticmethod
    def format_uri(sha256: str) -> str:
        """Return canonical CAS URI `cas://<sha[:2]>/<sha>`."""
        if not is_valid_sha256(sha256):
            raise ValueError(f"Invalid SHA-256 digest: {sha256!r}")
        return f"cas://{sha256[:2]}/{sha256}"
