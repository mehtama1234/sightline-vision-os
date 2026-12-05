"""Canonical hashing and state checks for tenant-scoped learning consent history."""

from __future__ import annotations

import hashlib
import json
from typing import Any

_CONSENT_SCOPE_FIELDS = (
    "consent_id",
    "tenant_principal_id",
    "bundle_sha256",
    "claim_id",
    "review_receipt_sha256",
    "use_scope",
    "purpose",
    "policy_revision",
)


def learning_consent_event_sha256(event: dict[str, Any]) -> str:
    """Hash canonical event content, excluding the digest field itself."""
    payload = {key: value for key, value in event.items() if key != "event_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_learning_consent_history(events: list[dict[str, Any]]) -> bool:
    """Verify one grant and optional revocation form an intact, single-scope event chain."""
    if not events:
        return False
    first = events[0]
    if first.get("event_type") != "grant":
        return False
    reference = {field: first.get(field) for field in _CONSENT_SCOPE_FIELDS}
    previous_digest: str | None = None
    active = False
    for index, event in enumerate(events, start=1):
        if any(event.get(field) != value for field, value in reference.items()):
            return False
        if event.get("event_index") != index:
            return False
        if event.get("previous_event_sha256") != previous_digest:
            return False
        event_type = event.get("event_type")
        if event_type == "grant" and not active and index == 1:
            active = True
        elif event_type == "revoke" and active and index > 1:
            active = False
        else:
            return False
        digest = event.get("event_sha256")
        if not isinstance(digest, str) or learning_consent_event_sha256(event) != digest:
            return False
        previous_digest = digest
    return active
