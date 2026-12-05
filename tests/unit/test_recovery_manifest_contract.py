"""Contract checks for the versioned fleet backup manifest envelope."""

from __future__ import annotations

import base64
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import jsonschema
import pytest

CONTRACT_PATH = Path(__file__).parents[2] / "specs/contracts/backup-manifest.schema.json"


def _manifest_contract() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(contract)
    return contract


def _valid_manifest() -> dict[str, Any]:
    digest = "a" * 64
    return {
        "algorithm": "Ed25519",
        "public_key": base64.b64encode(b"p" * 32).decode("ascii"),
        "signature": base64.b64encode(b"s" * 64).decode("ascii"),
        "payload": {
            "manifest_version": "fleet-backup-manifest-v1",
            "created_at": "2026-12-05T11:00:00+00:00",
            "source": {
                "repository": "sightline-vision-os",
                "revision": "b" * 40,
                "dirty": False,
            },
            "postgres_image": f"pgvector/pgvector@sha256:{'c' * 64}",
            "database": {
                "filename": "fleet.dump",
                "sha256": digest,
                "engine_version": "PostgreSQL 16",
                "schema_ddl_sha256": "d" * 64,
            },
            "object_snapshot": {
                "provider": "test object store",
                "bucket": "fleet-backup",
                "object_count": 1,
                "objects": [{"key": "cas/asset", "size_bytes": 7, "sha256": digest}],
            },
            "evidence_anchor": {
                "bundle_sha256": digest,
                "consent_id": "consent-restore-001",
                "consent_tip_sha256": "e" * 64,
                "dataset_id": "dataset-restore-001",
                "dataset_revision_tip_sha256": "f" * 64,
                "evaluation_id": "evaluation-restore-001",
                "evaluation_result_sha256": "9" * 64,
            },
        },
    }


def test_backup_manifest_contract_accepts_canonical_envelope() -> None:
    jsonschema.validate(
        _valid_manifest(),
        _manifest_contract(),
        format_checker=jsonschema.FormatChecker(),
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value.pop("signature"),
        lambda value: value["payload"]["database"].update(sha256="not-a-digest"),
        lambda value: value["payload"].update(manifest_version="unknown-v9"),
        lambda value: value["payload"]["source"].update(revision="not-a-git-revision"),
        lambda value: value["payload"]["evidence_anchor"].update(consent_tip_sha256="bad"),
        lambda value: value["payload"]["evidence_anchor"].pop("evaluation_result_sha256"),
        lambda value: value["payload"].update(created_at="not-a-time"),
    ],
)
def test_backup_manifest_contract_rejects_malformed_envelopes(mutate: Any) -> None:
    manifest = deepcopy(_valid_manifest())
    mutate(manifest)

    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            manifest,
            _manifest_contract(),
            format_checker=jsonschema.FormatChecker(),
        )
