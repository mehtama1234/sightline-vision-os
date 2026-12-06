"""Dataset revisions persist as a tenant-scoped immutable hash chain."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    learning_data_handling_policy_sha256,
)
from packages.core.learning_dataset import (
    learning_dataset_revision_sha256,
    verify_learning_dataset_evaluation_eligibility,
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
        "policy_revision": "policy-v2",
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


def _eligible_fixture(*, revoke: bool = False) -> tuple[
    list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, str]
]:
    manifest = _manifest(1)
    policy: dict[str, Any] = {
        "schema_version": "learning-data-handling-policy.v1",
        "tenant_principal_id": "tenant-storage-a",
        "controller_principal_id": "tenant-data-owner",
        "policy_revision": "policy-v2",
        "legal_basis_reference": "controller-record:dataset-fixture",
        "allowed_use_scopes": ["training"],
        "source_categories": ["source_image", "grounded_claim"],
        "retention_anchor": "asset_registered_at",
        "retention_days": 60,
        "expiry_action": "block_future_learning_use",
        "redaction_profile_sha256": "e" * 64,
        "differential_privacy_profile_sha256": "f" * 64,
        "policy_sha256": "0" * 64,
    }
    policy["policy_sha256"] = learning_data_handling_policy_sha256(policy)
    manifest["schema_version"] = "learning-dataset-revision.v2"
    manifest["source"]["data_policy_sha256"] = policy["policy_sha256"]
    manifest["manifest_sha256"] = learning_dataset_revision_sha256(manifest)
    grant: dict[str, Any] = {
        "schema_version": "learning-consent-event.v2",
        "consent_id": "consent-storage-01",
        "event_id": "consent-event-1",
        "event_index": 1,
        "event_type": "grant",
        "tenant_principal_id": "tenant-storage-a",
        "bundle_sha256": "b" * 64,
        "claim_id": "claim-storage-01",
        "review_receipt_sha256": "c" * 64,
        "use_scope": "training",
        "purpose": "Train reviewed claim examples",
        "policy_revision": "policy-v2",
        "data_handling_policy": policy,
        "actor_principal_id": "tenant-data-owner",
        "occurred_at": "2026-12-05T12:00:01Z",
        "previous_event_sha256": None,
        "event_sha256": "0" * 64,
    }
    grant["event_sha256"] = learning_consent_event_sha256(grant)
    manifest["source"]["consent_event_sha256"] = grant["event_sha256"]
    manifest["manifest_sha256"] = learning_dataset_revision_sha256(manifest)
    history = [grant]
    if revoke:
        revoke_event = {**grant}
        revoke_event.update(
            {
                "event_id": "consent-event-2",
                "event_index": 2,
                "event_type": "revoke",
                "occurred_at": "2026-12-05T12:00:02Z",
                "previous_event_sha256": grant["event_sha256"],
                "event_sha256": "0" * 64,
            }
        )
        revoke_event["event_sha256"] = learning_consent_event_sha256(revoke_event)
        history.append(revoke_event)
    return [manifest], {"consent-storage-01": history}, {"consent-storage-01": "c" * 64}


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


def test_dataset_evaluation_eligibility_requires_active_matching_consent() -> None:
    manifests, histories, reviews = _eligible_fixture()
    assert verify_learning_dataset_evaluation_eligibility(
        manifests, histories, reviews, tenant_principal_id="tenant-storage-a"
    )
    revoked_manifests, revoked_histories, revoked_reviews = _eligible_fixture(revoke=True)
    assert not verify_learning_dataset_evaluation_eligibility(
        revoked_manifests, revoked_histories, revoked_reviews,
        tenant_principal_id="tenant-storage-a",
    )


def test_dataset_evaluation_eligibility_rejects_changed_review_and_tenant() -> None:
    manifests, histories, reviews = _eligible_fixture()
    changed_review = {"consent-storage-01": "d" * 64}
    assert not verify_learning_dataset_evaluation_eligibility(
        manifests, histories, changed_review, tenant_principal_id="tenant-storage-a"
    )
    assert not verify_learning_dataset_evaluation_eligibility(
        manifests, histories, reviews, tenant_principal_id="tenant-storage-b"
    )
