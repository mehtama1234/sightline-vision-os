"""Tenant-scoped consent event persistence is append-only and idempotent."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    learning_data_handling_policy_sha256,
    verify_learning_consent_history,
)
from packages.storage.repository import SqliteRepository


def _event(index: int, event_type: str, previous_digest: str | None = None) -> dict[str, Any]:
    event: dict[str, Any] = {
        "schema_version": "learning-consent-event.v1",
        "consent_id": "consent-storage-01",
        "event_id": f"consent-storage-event-{index}",
        "event_index": index,
        "event_type": event_type,
        "tenant_principal_id": "tenant-storage-a",
        "bundle_sha256": "c" * 64,
        "claim_id": "claim-storage-01",
        "review_receipt_sha256": "d" * 64,
        "use_scope": "training",
        "purpose": "Train object localization confidence",
        "policy_revision": "learning-policy-storage-v1",
        "actor_principal_id": "tenant-data-owner",
        "occurred_at": f"2026-12-05T12:10:0{index}Z",
        "previous_event_sha256": previous_digest,
        "event_sha256": "0" * 64,
    }
    event["event_sha256"] = learning_consent_event_sha256(event)
    return event


def _repository(tmp_path: Path) -> SqliteRepository:
    return SqliteRepository(f"sqlite:///{tmp_path / 'learning-consent.sqlite'}")


def _policy(tenant: str, *, revision: str = "policy-1", retention_days: int = 90) -> dict[str, Any]:
    policy: dict[str, Any] = {
        "schema_version": "learning-data-handling-policy.v1",
        "tenant_principal_id": tenant,
        "controller_principal_id": f"{tenant}-controller",
        "policy_revision": revision,
        "legal_basis_reference": "controller-record:unit-test",
        "allowed_use_scopes": ["calibration"],
        "source_categories": ["source_image", "grounded_claim"],
        "retention_anchor": "asset_registered_at",
        "retention_days": retention_days,
        "expiry_action": "block_future_learning_use",
        "redaction_profile_sha256": "c" * 64,
        "differential_privacy_profile_sha256": "d" * 64,
        "policy_sha256": "0" * 64,
    }
    policy["policy_sha256"] = learning_data_handling_policy_sha256(policy)
    return policy


def test_sqlite_policy_revision_registry_is_immutable_idempotent_and_tenant_scoped(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    first = _policy("tenant-storage-a")
    assert repository.register_learning_data_handling_policy(
        first, tenant_principal_id="tenant-storage-a"
    ) == (first, False)
    assert repository.register_learning_data_handling_policy(
        first, tenant_principal_id="tenant-storage-a"
    ) == (first, True)
    assert repository.register_learning_data_handling_policy(
        _policy("tenant-storage-b"), tenant_principal_id="tenant-storage-b"
    ) == (_policy("tenant-storage-b"), False)
    with pytest.raises(ValueError, match="reused with different content"):
        repository.register_learning_data_handling_policy(
            _policy("tenant-storage-a", retention_days=180),
            tenant_principal_id="tenant-storage-a",
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repository._conn.execute(
            "UPDATE learning_data_handling_policies SET policy_sha256 = ? WHERE tenant_principal_id = ?",
            ("0" * 64, "tenant-storage-a"),
        )
    repository.close()


def test_sqlite_persists_grant_revoke_and_tenant_scoped_reads(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    grant = _event(1, "grant")
    revoke = _event(2, "revoke", grant["event_sha256"])

    assert repository.append_learning_consent_event(
        grant, tenant_principal_id="tenant-storage-a"
    ) == (
        grant,
        False,
    )
    assert repository.append_learning_consent_event(
        grant, tenant_principal_id="tenant-storage-a"
    ) == (
        grant,
        True,
    )
    assert (
        repository.list_learning_consent_events(
            grant["consent_id"], tenant_principal_id="tenant-storage-b"
        )
        == []
    )

    assert repository.append_learning_consent_event(
        revoke, tenant_principal_id="tenant-storage-a"
    ) == (revoke, False)
    history = repository.list_learning_consent_events(
        grant["consent_id"], tenant_principal_id="tenant-storage-a"
    )
    assert history == [grant, revoke]
    assert not verify_learning_consent_history(history)
    repository.close()


def test_sqlite_rejects_regrant_after_revocation_for_same_consent_id(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    grant = _event(1, "grant")
    revoke = _event(2, "revoke", grant["event_sha256"])
    repository.append_learning_consent_event(grant, tenant_principal_id="tenant-storage-a")
    repository.append_learning_consent_event(revoke, tenant_principal_id="tenant-storage-a")

    regrant = _event(3, "grant", revoke["event_sha256"])
    with pytest.raises(ValueError, match="permits one grant"):
        repository.append_learning_consent_event(regrant, tenant_principal_id="tenant-storage-a")
    repository.close()


def test_sqlite_append_only_trigger_rejects_row_mutation(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    grant = _event(1, "grant")
    repository.append_learning_consent_event(grant, tenant_principal_id="tenant-storage-a")

    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repository._conn.execute(
            "UPDATE learning_consent_events SET event_json = '{}' WHERE event_id = ?",
            (grant["event_id"],),
        )
    repository.close()


def test_two_sqlite_connections_converge_on_same_idempotent_event(tmp_path: Path) -> None:
    first = _repository(tmp_path)
    second = SqliteRepository(f"sqlite:///{tmp_path / 'learning-consent.sqlite'}")
    grant = _event(1, "grant")

    def append(repository: SqliteRepository) -> tuple[dict[str, Any], bool]:
        return repository.append_learning_consent_event(
            grant, tenant_principal_id="tenant-storage-a"
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(append, [first, second]))
    assert results.count((grant, False)) == 1
    assert results.count((grant, True)) == 1
    assert first.list_learning_consent_events(
        grant["consent_id"], tenant_principal_id="tenant-storage-a"
    ) == [grant]
    first.close()
    second.close()
