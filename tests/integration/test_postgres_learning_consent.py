"""PostgreSQL consent event storage, tenant isolation, and append-only checks."""

from __future__ import annotations

import os
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import pytest

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    verify_learning_consent_history,
)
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
    finally:
        if repository is not None:
            repository.close()
        with psycopg.connect(POSTGRES_URL) as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
            )
