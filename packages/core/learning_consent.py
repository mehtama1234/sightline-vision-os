"""Canonical hashing and state checks for tenant-scoped learning consent history."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import jsonschema

_CONSENT_SCOPE_FIELDS = (
    "schema_version",
    "consent_id",
    "tenant_principal_id",
    "bundle_sha256",
    "claim_id",
    "review_receipt_sha256",
    "use_scope",
    "purpose",
    "policy_revision",
)
_CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "specs/contracts"


@lru_cache(maxsize=2)
def _learning_consent_schema(schema_version: str) -> dict[str, Any]:
    filenames = {
        "learning-consent-event.v1": "learning-consent-event.schema.json",
        "learning-consent-event.v2": "learning-consent-event-v2.schema.json",
    }
    try:
        path = _CONTRACTS_DIR / filenames[schema_version]
    except KeyError as exc:
        raise jsonschema.ValidationError("Unsupported learning consent event version.") from exc
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def _learning_data_handling_policy_schema() -> dict[str, Any]:
    path = _CONTRACTS_DIR / "learning-data-handling-policy.schema.json"
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def learning_data_handling_policy_sha256(policy: dict[str, Any]) -> str:
    """Hash a policy snapshot, excluding its self-referential digest."""
    payload = {key: value for key, value in policy.items() if key != "policy_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_learning_data_handling_policy(
    policy: dict[str, Any],
    *,
    tenant_principal_id: str,
    controller_principal_id: str,
    policy_revision: str,
    use_scope: str,
) -> bool:
    """Check policy structure, canonical digest, and its consent binding."""
    try:
        jsonschema.validate(
            policy,
            _learning_data_handling_policy_schema(),
            format_checker=jsonschema.FormatChecker(),
        )
    except jsonschema.ValidationError:
        return False
    return (
        policy.get("policy_sha256") == learning_data_handling_policy_sha256(policy)
        and policy.get("tenant_principal_id") == tenant_principal_id
        and policy.get("controller_principal_id") == controller_principal_id
        and policy.get("policy_revision") == policy_revision
        and use_scope in policy.get("allowed_use_scopes", [])
    )


def validate_learning_consent_event(event: dict[str, Any]) -> None:
    """Validate an event against the versioned JSON Schema contract."""
    schema_version = event.get("schema_version")
    if not isinstance(schema_version, str):
        raise jsonschema.ValidationError("Consent event schema_version is required.")
    schema = _learning_consent_schema(schema_version)
    jsonschema.validate(event, schema, format_checker=jsonschema.FormatChecker())
    if schema_version == "learning-consent-event.v2" and not verify_learning_data_handling_policy(
        event["data_handling_policy"],
        tenant_principal_id=str(event["tenant_principal_id"]),
        controller_principal_id=str(event["actor_principal_id"]),
        policy_revision=str(event["policy_revision"]),
        use_scope=str(event["use_scope"]),
    ):
        raise jsonschema.ValidationError("Consent policy snapshot is invalid or mismatched.")


def learning_consent_event_sha256(event: dict[str, Any]) -> str:
    """Hash canonical event content, excluding the digest field itself."""
    payload = {key: value for key, value in event.items() if key != "event_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_learning_consent_history(events: list[dict[str, Any]]) -> bool:
    """Return whether an intact consent chain ends with permission active."""
    return learning_consent_history_state(events) is True


def learning_consent_history_state(events: list[dict[str, Any]]) -> bool | None:
    """Return active/inactive for a valid chain, or None for empty/invalid history."""
    if not events:
        return None
    first = events[0]
    if first.get("event_type") != "grant":
        return None
    reference = {field: first.get(field) for field in _CONSENT_SCOPE_FIELDS}
    previous_digest: str | None = None
    active = False
    for index, event in enumerate(events, start=1):
        try:
            validate_learning_consent_event(event)
        except jsonschema.ValidationError:
            return None
        if any(event.get(field) != value for field, value in reference.items()):
            return None
        if type(event.get("event_index")) is not int or event.get("event_index") != index:
            return None
        if event.get("previous_event_sha256") != previous_digest:
            return None
        event_type = event.get("event_type")
        if event_type == "grant" and not active and index == 1:
            active = True
        elif event_type == "revoke" and active and index > 1:
            active = False
        else:
            return None
        digest = event.get("event_sha256")
        if not isinstance(digest, str) or learning_consent_event_sha256(event) != digest:
            return None
        previous_digest = digest
    return active


def validate_learning_consent_append(
    event: dict[str, Any], history: list[dict[str, Any]], *, tenant_principal_id: str
) -> None:
    """Require a schema-valid, tenant-bound next grant or revocation in the chain."""
    validate_learning_consent_event(event)
    if event["tenant_principal_id"] != tenant_principal_id:
        raise ValueError("Learning consent tenant does not match the authenticated tenant.")
    current_state = learning_consent_history_state(history)
    if history and current_state is None:
        raise ValueError("Existing learning consent history is invalid.")
    expected_type = "grant" if not history else "revoke" if current_state else None
    if event["event_type"] != expected_type:
        raise ValueError("Consent history permits one grant and at most one revocation.")
    if event["event_index"] != len(history) + 1:
        raise ValueError("Learning consent event index is not the next sequence number.")
    previous_digest = history[-1]["event_sha256"] if history else None
    if event["previous_event_sha256"] != previous_digest:
        raise ValueError("Learning consent event does not extend the current chain tip.")
    if learning_consent_history_state([*history, event]) is None:
        raise ValueError("Learning consent event breaks its scope or digest chain.")
