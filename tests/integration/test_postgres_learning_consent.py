"""PostgreSQL consent event storage, tenant isolation, and append-only checks."""

from __future__ import annotations

import os
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    learning_data_handling_policy_sha256,
    verify_learning_consent_history,
)
from packages.core.learning_dataset import (
    learning_dataset_revision_sha256,
    verify_learning_dataset_history,
)
from packages.core.learning_evaluation import learning_evaluation_result_sha256
from packages.storage.repository import PostgresRepository

POSTGRES_URL = os.environ.get("SIGHTLINE_TEST_POSTGRES_URL", "").strip()


def _event(
    consent_id: str, event_id: str, index: int, event_type: str, previous: str | None
) -> dict[str, object]:
    event: dict[str, object] = {
        "schema_version": "learning-consent-event.v1",
        "consent_id": consent_id,
        "event_id": event_id,
        "event_index": index,
        "event_type": event_type,
        "tenant_principal_id": "tenant-postgres-consent",
        "bundle_sha256": "e" * 64,
        "claim_id": "claim-postgres-consent",
        "review_receipt_sha256": "f" * 64,
        "use_scope": "calibration",
        "purpose": "Calibrate chart region grounding",
        "policy_revision": "policy-postgres-v1",
        "actor_principal_id": "tenant-data-controller",
        "occurred_at": f"2026-12-05T12:20:0{index}Z",
        "previous_event_sha256": previous,
        "event_sha256": "0" * 64,
    }
    event["event_sha256"] = learning_consent_event_sha256(event)
    return event


@pytest.mark.skipif(
    not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration."
)
def test_postgres_consent_events_are_tenant_scoped_and_append_only() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "learning_consent_" + uuid4().hex[:16]
    parts = urlsplit(POSTGRES_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema},public"
    scoped_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment)
    )
    repository: PostgresRepository | None = None
    try:
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector")

        repository = PostgresRepository(scoped_url)
        consent_id = "consent-postgres-" + uuid4().hex
        grant = _event(consent_id, "event-grant", 1, "grant", None)
        saved, replayed = repository.append_learning_consent_event(
            grant, tenant_principal_id="tenant-postgres-consent"
        )
        assert saved == grant and not replayed
        saved, replayed = repository.append_learning_consent_event(
            grant, tenant_principal_id="tenant-postgres-consent"
        )
        assert saved == grant and replayed
        assert (
            repository.list_learning_consent_events(consent_id, tenant_principal_id="tenant-other")
            == []
        )

        policy: dict[str, object] = {
            "schema_version": "learning-data-handling-policy.v1",
            "tenant_principal_id": "tenant-postgres-consent",
            "controller_principal_id": "tenant-data-controller",
            "policy_revision": "policy-postgres-v1",
            "legal_basis_reference": "controller-record:postgres-test",
            "allowed_use_scopes": ["calibration"],
            "source_categories": ["source_image", "grounded_claim"],
            "retention_anchor": "asset_registered_at",
            "retention_days": 90,
            "expiry_action": "block_future_learning_use",
            "redaction_profile_sha256": "c" * 64,
            "differential_privacy_profile_sha256": "d" * 64,
            "policy_sha256": "0" * 64,
        }
        policy["policy_sha256"] = learning_data_handling_policy_sha256(policy)
        assert repository.register_learning_data_handling_policy(
            policy, tenant_principal_id="tenant-postgres-consent"
        ) == (policy, False)
        assert repository.register_learning_data_handling_policy(
            policy, tenant_principal_id="tenant-postgres-consent"
        ) == (policy, True)
        conflicting_policy = {**policy, "retention_days": 180, "policy_sha256": "0" * 64}
        conflicting_policy["policy_sha256"] = learning_data_handling_policy_sha256(
            conflicting_policy
        )
        with pytest.raises(ValueError, match="reused with different content"):
            repository.register_learning_data_handling_policy(
                conflicting_policy,
                tenant_principal_id="tenant-postgres-consent",
            )

        revoke = _event(consent_id, "event-revoke", 2, "revoke", str(grant["event_sha256"]))
        repository.append_learning_consent_event(
            revoke, tenant_principal_id="tenant-postgres-consent"
        )
        history = repository.list_learning_consent_events(
            consent_id, tenant_principal_id="tenant-postgres-consent"
        )
        assert history == [grant, revoke]
        assert not verify_learning_consent_history(history)

        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            repository._ensure_connection().execute(
                "UPDATE learning_consent_events SET event_json = '{}'::jsonb WHERE consent_id = %s",
                (consent_id,),
            )
        repository._ensure_connection().rollback()
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            repository._ensure_connection().execute(
                "DELETE FROM learning_data_handling_policies WHERE tenant_principal_id = %s",
                ("tenant-postgres-consent",),
            )
        repository._ensure_connection().rollback()
    finally:
        if repository is not None:
            repository.close()
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
            )


@pytest.mark.skipif(
    not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration."
)
def test_postgres_dataset_revisions_are_tenant_scoped_and_append_only() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "learning_dataset_" + uuid4().hex[:16]
    parts = urlsplit(POSTGRES_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema},public"
    scoped_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment)
    )
    repository: PostgresRepository | None = None
    try:
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        repository = PostgresRepository(scoped_url)
        first: dict[str, object] = {
            "schema_version": "learning-dataset-revision.v1",
            "dataset_id": "dataset-postgres-01",
            "revision": 1,
            "revision_id": "revision-postgres-01",
            "tenant_principal_id": "tenant-postgres-dataset",
            "admitted_by_principal_id": "tenant-data-controller",
            "use_scope": "calibration",
            "policy_revision": "policy-postgres-v1",
            "example_count": 1,
            "source": {
                "consent_id": "consent-postgres-01",
                "consent_event_sha256": "a" * 64,
                "bundle_sha256": "b" * 64,
                "claim_id": "claim-postgres-01",
                "review_receipt_sha256": "c" * 64,
            },
            "parent_revision_sha256": None,
            "created_at": "2026-12-05T12:30:01Z",
            "manifest_sha256": "0" * 64,
        }
        first["manifest_sha256"] = learning_dataset_revision_sha256(first)
        assert repository.append_learning_dataset_revision(
            first, tenant_principal_id="tenant-postgres-dataset"
        ) == (first, False)
        assert repository.append_learning_dataset_revision(
            first, tenant_principal_id="tenant-postgres-dataset"
        ) == (first, True)
        history = repository.list_learning_dataset_revisions(
            "dataset-postgres-01", tenant_principal_id="tenant-postgres-dataset"
        )
        assert history == [first] and verify_learning_dataset_history(history)
        assert repository.list_learning_dataset_revisions(
            "dataset-postgres-01", tenant_principal_id="tenant-other"
        ) == []
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            repository._ensure_connection().execute(
                "UPDATE learning_dataset_revisions SET manifest_json = '{}'::jsonb WHERE revision_id = %s",
                (first["revision_id"],),
            )
        repository._ensure_connection().rollback()
    finally:
        if repository is not None:
            repository.close()
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.skipif(
    not POSTGRES_URL, reason="Set SIGHTLINE_TEST_POSTGRES_URL for Postgres integration."
)
def test_postgres_learning_evaluations_are_tenant_scoped_and_append_only() -> None:
    psycopg = pytest.importorskip("psycopg")
    from psycopg import sql

    schema = "learning_evaluation_" + uuid4().hex[:16]
    parts = urlsplit(POSTGRES_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema},public"
    scoped_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment)
    )
    repository: PostgresRepository | None = None
    try:
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        repository = PostgresRepository(scoped_url)
        digest = "a" * 64
        result: dict[str, object] = {
            "schema_version": "learning-evaluation-result.v1",
            "evaluation_id": "evaluation-postgres-01",
            "tenant_principal_id": "tenant-postgres-eval",
            "recorded_by_principal_id": "evaluation-runner",
            "dataset_id": "dataset-postgres-01",
            "dataset_revision_sha256": digest,
            "candidate_model_sha256": "b" * 64,
            "baseline_model_sha256": "c" * 64,
            "suite_revision": "suite-postgres-v1",
            "runner_image_sha256": "d" * 64,
            "gate_results": [
                {"invariant_id": invariant_id, "passed": True, "gate_status": "PASS", "metric_digest": digest}
                for invariant_id in range(1, 9)
            ],
            "decision": "PASS",
            "created_at": "2026-12-05T13:00:00Z",
            "result_sha256": "0" * 64,
        }
        result["result_sha256"] = learning_evaluation_result_sha256(result)
        assert repository.append_learning_evaluation_result(
            result, tenant_principal_id="tenant-postgres-eval"
        ) == (result, False)
        assert repository.append_learning_evaluation_result(
            result, tenant_principal_id="tenant-postgres-eval"
        ) == (result, True)
        assert repository.get_learning_evaluation_result(
            "evaluation-postgres-01", tenant_principal_id="tenant-postgres-eval"
        ) == result
        assert repository.get_learning_evaluation_result(
            "evaluation-postgres-01", tenant_principal_id="tenant-other"
        ) is None
        with pytest.raises(ValueError, match="another tenant"):
            repository.append_learning_evaluation_result(result, tenant_principal_id="tenant-other")
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            repository._ensure_connection().execute(
                "UPDATE learning_evaluation_results SET result_json = '{}'::jsonb WHERE evaluation_id = %s",
                ("evaluation-postgres-01",),
            )
        repository._ensure_connection().rollback()
    finally:
        if repository is not None:
            repository.close()
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
