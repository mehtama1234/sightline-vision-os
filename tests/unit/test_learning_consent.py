"""Learning consent is scoped, append-only, and hash chained."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    verify_learning_consent_history,
)


def _event(index: int, event_type: str, previous_digest: str | None = None) -> dict[str, Any]:
    event: dict[str, Any] = {
        "schema_version": "learning-consent-event.v1",
        "consent_id": "consent-01",
        "event_id": f"event-{index}",
        "event_index": index,
        "event_type": event_type,
        "tenant_principal_id": "tenant-a",
        "bundle_sha256": "a" * 64,
        "claim_id": "claim-01",
        "review_receipt_sha256": "b" * 64,
        "use_scope": "calibration",
        "purpose": "Calibrate chart legend grounding",
        "policy_revision": "learning-policy-v1",
        "actor_principal_id": "tenant-data-owner",
        "occurred_at": f"2026-12-05T12:00:0{index}Z",
        "previous_event_sha256": previous_digest,
        "event_sha256": "0" * 64,
    }
    event["event_sha256"] = learning_consent_event_sha256(event)
    return event


def test_consent_event_matches_versioned_schema() -> None:
    schema_path = Path(__file__).parents[2] / "specs/contracts/learning-consent-event.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(_event(1, "grant"), schema, format_checker=jsonschema.FormatChecker())


def test_active_grant_is_eligible_for_the_scoped_use() -> None:
    grant = _event(1, "grant")

    assert verify_learning_consent_history([grant])


def test_revocation_invalidates_the_prior_grant() -> None:
    grant = _event(1, "grant")
    revoke = _event(2, "revoke", grant["event_sha256"])

    assert not verify_learning_consent_history([grant, revoke])


def test_event_chain_rejects_mutation() -> None:
    grant = _event(1, "grant")
    changed = {**grant, "purpose": "Use for a different purpose"}

    assert not verify_learning_consent_history([changed])


def test_event_chain_rejects_out_of_order_or_scope_changes() -> None:
    grant = _event(1, "grant")
    revoke = _event(2, "revoke", grant["event_sha256"])
    revoke["tenant_principal_id"] = "tenant-b"
    revoke["event_sha256"] = learning_consent_event_sha256(revoke)

    assert not verify_learning_consent_history([grant, revoke])


def test_event_chain_rejects_schema_invalid_record_even_with_recomputed_digest() -> None:
    grant = _event(1, "grant")
    grant["event_index"] = True
    grant["event_sha256"] = learning_consent_event_sha256(grant)

    assert not verify_learning_consent_history([grant])
