"""Dataset revisions persist as a tenant-scoped immutable hash chain."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from packages.core.learning_dataset import (
    learning_dataset_revision_sha256,
    verify_learning_dataset_history,
)
from packages.storage.repository import SqliteRepository


def _manifest(revision: int, parent: str | None = None) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "schema_version": "learning-dataset-revision.v1",
        "dataset_id": "dataset-storage-01",
        "revision": revision,
        "revision_id": f"revision-storage-{revision}",
        "tenant_principal_id": "tenant-storage-a",
        "admitted_by_principal_id": "tenant-data-owner",
        "use_scope": "training",
        "policy_revision": "policy-v1",
        "example_count": 1,
        "source": {
            "consent_id": "consent-storage-01",
            "consent_event_sha256": "a" * 64,
            "bundle_sha256": "b" * 64,
            "claim_id": "claim-storage-01",
            "review_receipt_sha256": "c" * 64,
        },
        "parent_revision_sha256": parent,
        "created_at": f"2026-12-05T12:10:0{revision}Z",
        "manifest_sha256": "0" * 64,
    }
    manifest["manifest_sha256"] = learning_dataset_revision_sha256(manifest)
    return manifest


def test_sqlite_dataset_revision_chain_is_tenant_scoped_and_idempotent(tmp_path: Path) -> None:
    repository = SqliteRepository(f"sqlite:///{tmp_path / 'datasets.sqlite'}")
    first = _manifest(1)
    second = _manifest(2, first["manifest_sha256"])
    assert repository.append_learning_dataset_revision(first, tenant_principal_id="tenant-storage-a") == (first, False)
    assert repository.append_learning_dataset_revision(first, tenant_principal_id="tenant-storage-a") == (first, True)
    assert repository.append_learning_dataset_revision(second, tenant_principal_id="tenant-storage-a") == (second, False)
    assert repository.list_learning_dataset_revisions("dataset-storage-01", tenant_principal_id="tenant-storage-b") == []
    assert repository.list_learning_dataset_revisions("dataset-storage-01", tenant_principal_id="tenant-storage-a") == [first, second]
    assert verify_learning_dataset_history([first, second])
    repository.close()


def test_sqlite_dataset_revision_rows_are_append_only(tmp_path: Path) -> None:
    repository = SqliteRepository(f"sqlite:///{tmp_path / 'datasets.sqlite'}")
    first = _manifest(1)
    repository.append_learning_dataset_revision(first, tenant_principal_id="tenant-storage-a")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repository._conn.execute(
            "UPDATE learning_dataset_revisions SET manifest_json = '{}' WHERE revision_id = ?",
            (first["revision_id"],),
        )
    repository.close()


def test_dataset_history_rejects_digest_and_sequence_mutations() -> None:
    first = _manifest(1)
    second = _manifest(2, first["manifest_sha256"])
    assert not verify_learning_dataset_history([{**first, "manifest_sha256": "d" * 64}])
    assert not verify_learning_dataset_history([first, {**second, "revision": 3}])
