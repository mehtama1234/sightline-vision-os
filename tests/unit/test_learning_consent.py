"""Learning consent is scoped, append-only, and hash chained."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from packages.core.learning_consent import (
    learning_consent_event_sha256,
    learning_data_handling_policy_sha256,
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


def _v2_event(index: int, event_type: str, previous_digest: str | None = None) -> dict[str, Any]:
    policy: dict[str, Any] = {
        "schema_version": "learning-data-handling-policy.v1",
        "tenant_principal_id": "tenant-a",
        "controller_principal_id": "tenant-data-owner",
        "policy_revision": "tenant-policy-2026-01",
        "legal_basis_reference": "controller-record:privacy-review-42",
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
    event: dict[str, Any] = {
        **_event(index, event_type, previous_digest),
        "schema_version": "learning-consent-event.v2",
        "data_handling_policy": policy,
        "policy_revision": policy["policy_revision"],
    }
    event["event_sha256"] = learning_consent_event_sha256(event)
    return event


def test_v2_consent_binds_canonical_tenant_policy_and_revokes_cleanly() -> None:
    grant = _v2_event(1, "grant")
    revoke = _v2_event(2, "revoke", grant["event_sha256"])
    contracts = Path(__file__).parents[2] / "specs/contracts"
    policy_schema = json.loads(
        (contracts / "learning-data-handling-policy.schema.json").read_text(encoding="utf-8")
    )
    event_schema = json.loads(
        (contracts / "learning-consent-event-v2.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.Draft202012Validator.check_schema(policy_schema)
    jsonschema.Draft202012Validator.check_schema(event_schema)

    assert verify_learning_consent_history([grant])
    assert not verify_learning_consent_history([grant, revoke])


def test_v2_consent_rejects_policy_scope_tenant_controller_and_digest_mismatch() -> None:
    grant = _v2_event(1, "grant")
    for path, value in (
        (("data_handling_policy", "tenant_principal_id"), "tenant-b"),
        (("data_handling_policy", "controller_principal_id"), "different-controller"),
        (("data_handling_policy", "allowed_use_scopes"), ["training"]),
        (("data_handling_policy", "policy_sha256"), "e" * 64),
    ):
        changed = json.loads(json.dumps(grant))
        target = changed
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        changed["event_sha256"] = learning_consent_event_sha256(changed)
        assert not verify_learning_consent_history([changed])


def test_v1_and_v2_events_cannot_be_mixed_in_one_immutable_chain() -> None:
    legacy = _event(1, "grant")
    v2_revoke = _v2_event(2, "revoke", legacy["event_sha256"])

    assert not verify_learning_consent_history([legacy, v2_revoke])
