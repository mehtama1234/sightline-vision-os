"""Run an isolated Postgres + S3-compatible evidence backup/restore rehearsal.

Requirements: Docker with the pinned ``pgvector/pg16`` image below available, plus boto3,
psycopg, cryptography, and ``moto[server]`` in the invoking Python environment. The script
starts a tmpfs-backed disposable Postgres container and an in-process Moto S3
endpoint, uses only local ephemeral ports, and removes both services in finally.
It never reads or writes the shared Compose fleet.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

POSTGRES_IMAGE = (
    "pgvector/pgvector@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
)


def _run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, check=True, **kwargs)  # type: ignore[arg-type]


def _free_loopback_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wait_for_postgres(container: str) -> None:
    for _ in range(45):
        ready = subprocess.run(
            ["docker", "exec", container, "pg_isready", "-U", "fleet_test", "-d", "fleet_source"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if ready.returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError("Disposable PostgreSQL did not become ready.")


def _wait_for_s3(endpoint: str, process: subprocess.Popen[bytes]) -> None:
    for _ in range(45):
        try:
            with urlopen(f"{endpoint}/moto-api/", timeout=1):
                return
        except Exception:
            if process.poll() is not None:
                raise RuntimeError("Moto S3-compatible service exited during startup.") from None
            time.sleep(1)
    raise RuntimeError("Moto S3-compatible service did not become ready.")


def main() -> None:
    # Imports are delayed so the missing optional test dependencies fail before
    # any disposable service is started.
    import boto3
    import jsonschema
    from botocore.config import Config
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    from fastapi.testclient import TestClient

    from apps.api.main import create_app
    from packages.core.crypto import sha256_bytes
    from packages.storage.cas import S3CasBlobStore
    from packages.storage.schema import POSTGRES_SCHEMA_SQL

    temp_root = Path(tempfile.mkdtemp(prefix="fleet-pg-s3-recovery-", dir="/dev/shm"))
    postgres = f"fleet-recovery-pg-{os.getpid()}"
    moto: subprocess.Popen[bytes] | None = None
    try:
        _run(
            [
                "docker",
                "run",
                "--rm",
                "-d",
                "--name",
                postgres,
                "--tmpfs",
                "/var/lib/postgresql/data",
                "-e",
                "POSTGRES_USER=fleet_test",
                "-e",
                "POSTGRES_PASSWORD=fleet_test_password",
                "-e",
                "POSTGRES_DB=fleet_source",
                "-p",
                "127.0.0.1::5432",
                POSTGRES_IMAGE,
            ],
            stdout=subprocess.DEVNULL,
        )
        postgres_port = int(
            subprocess.check_output(["docker", "port", postgres, "5432/tcp"], text=True).rsplit(
                ":", 1
            )[1]
        )
        _wait_for_postgres(postgres)

        s3_port = _free_loopback_port()
        endpoint = f"http://127.0.0.1:{s3_port}"
        moto = subprocess.Popen(
            [sys.executable, "-m", "moto.server", "-H", "127.0.0.1", "-p", str(s3_port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _wait_for_s3(endpoint, moto)

        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="us-east-1",
            aws_access_key_id="local-test-only",
            aws_secret_access_key="local-test-only",
            config=Config(s3={"addressing_style": "path"}),
        )
        source_bucket, backup_bucket, corrupt_bucket = (
            "fleet-source",
            "fleet-backup",
            "fleet-corrupt",
        )
        for bucket in (source_bucket, backup_bucket, corrupt_bucket):
            s3.create_bucket(Bucket=bucket)

        reviewer_token = "recovery-review-token-" + "r" * 40
        controller_token = "recovery-controller-token-" + "c" * 40
        tenant_principal_id = "recovery-tenant"
        os.environ.update(
            {
                "SIGHTLINE_CAS_BACKEND": "s3",
                "SIGHTLINE_S3_BUCKET": source_bucket,
                "SIGHTLINE_S3_PREFIX": "evidence",
                "SIGHTLINE_S3_ENDPOINT_URL": endpoint,
                "SIGHTLINE_S3_REGION": "us-east-1",
                "AWS_ACCESS_KEY_ID": "local-test-only",
                "AWS_SECRET_ACCESS_KEY": "local-test-only",
                "SIGHTLINE_ENFORCE_ROUTE_AUTH": "true",
                "SIGHTLINE_API_SERVICE_PRINCIPALS": json.dumps(
                    [
                        {
                            "principal_id": "recovery-data-controller",
                            "tenant_principal_id": tenant_principal_id,
                            "capabilities": [
                                "assets:write",
                                "product:verify:execute",
                                "meaning_review:decide",
                                "runs:read",
                                "learning:consent",
                                "learning:dataset:admit",
                                "learning:dataset:read",
                                "learning:evaluation:record",
                                "learning:evaluation:read",
                            ],
                            "tokens": [controller_token],
                        }
                    ]
                ),
                "SIGHTLINE_MEANING_REVIEW_CREDENTIALS": json.dumps(
                    {"recovery-reviewer": [reviewer_token]}
                ),
            }
        )
        api_headers = {"Authorization": f"Bearer {controller_token}"}
        source_url = (
            f"postgresql://fleet_test:fleet_test_password@127.0.0.1:{postgres_port}/fleet_source"
        )
        payload = b"coordinated Postgres and S3 recovery fixture"
        digest = sha256_bytes(payload)

        with TestClient(create_app("mock", source_url)) as source:
            uploaded = source.post(
                "/v1/assets/upload",
                files={"file": ("recovery.bin", payload, "application/octet-stream")},
                data={"media_type": "image", "c2pa_verified": "true"},
                headers=api_headers,
            )
            assert uploaded.status_code == 201, uploaded.text
            assert uploaded.json()["payload_sha256"] == digest

            verify = source.post(
                "/v1/verify/query",
                json={"asset_sha256": digest, "question": "Check the recovery fixture."},
                headers=api_headers,
            )
            assert verify.status_code == 200, verify.text
            events = [
                (
                    frame.partition("\n")[0].removeprefix("event: "),
                    json.loads(frame.partition("data: ")[2]),
                )
                for frame in verify.text.split("\n\n")
                if frame.strip()
            ]
            bundle = next(data for event, data in events if event == "bundle")
            claim = next(
                data for event, data in events if event == "claim" and data["swap_test_pass"]
            )
            reviewed = source.post(
                f"/v1/runs/{bundle['run_id']}/meaning-review",
                json={
                    "bundle_sha256": bundle["bundle_sha256"],
                    "claim_id": claim["claim_id"],
                    "decision": "approve",
                    "rationale": "Validated for the local recovery drill.",
                },
                headers={
                    **api_headers,
                    "X-Meaning-Review-Credential": f"Bearer {reviewer_token}",
                    "Idempotency-Key": "postgres-s3-restore-review-001",
                },
            )
            assert reviewed.status_code == 200, reviewed.text
            receipt = reviewed.json()["review_receipt"]
            consent_response = source.post(
                "/v2/learning/consents",
                json={
                    "consent_id": "postgres-s3-recovery-consent",
                    "bundle_sha256": bundle["bundle_sha256"],
                    "claim_id": claim["claim_id"],
                    "use_scope": "calibration",
                    "purpose": "Calibrate recovery fixture",
                    "policy_revision": "recovery-policy-v1",
                    "data_handling_policy": {
                        "legal_basis_reference": "controller-record:recovery-drill",
                        "allowed_use_scopes": ["calibration"],
                        "source_categories": ["source_image", "grounded_claim"],
                        "retention_anchor": "asset_registered_at",
                        "retention_days": 90,
                        "expiry_action": "block_future_learning_use",
                        "redaction_profile_sha256": "c" * 64,
                        "differential_privacy_profile_sha256": "d" * 64,
                    },
                },
                headers={**api_headers, "Idempotency-Key": "postgres-s3-recovery-consent-001"},
            )
            assert consent_response.status_code == 200, consent_response.text
            consent_grant = consent_response.json()["event"]
            admission = source.post(
                "/v2/learning/datasets/recovery-dataset/revisions",
                json={"consent_id": "postgres-s3-recovery-consent"},
                headers={**api_headers, "Idempotency-Key": "postgres-s3-dataset-admit-001"},
            )
            assert admission.status_code == 200, admission.text
            dataset_revision = admission.json()["revision"]
            evaluation_request = {
                "evaluation_id": "postgres-s3-recovery-evaluation",
                "dataset_id": "recovery-dataset",
                "dataset_revision_sha256": dataset_revision["manifest_sha256"],
                "candidate_model_sha256": "d" * 64,
                "baseline_model_sha256": "e" * 64,
                "suite_revision": "recovery-suite-v1",
                "runner_image_sha256": "f" * 64,
                "gate_results": [
                    {
                        "invariant_id": invariant_id,
                        "passed": True,
                        "gate_status": "PASS",
                        "metric_digest": "a" * 64,
                    }
                    for invariant_id in range(1, 9)
                ],
                "decision": "PASS",
                "created_at": datetime.now(UTC).isoformat(),
            }
            evaluation_response = source.post(
                "/v1/learning/evaluations", json=evaluation_request, headers=api_headers
            )
            assert evaluation_response.status_code == 200, evaluation_response.text
            evaluation_result = evaluation_response.json()["evaluation"]
            revocation = source.post(
                "/v1/learning/consents/postgres-s3-recovery-consent/revoke",
                headers={**api_headers, "Idempotency-Key": "postgres-s3-consent-revoke-001"},
            )
            assert revocation.status_code == 200, revocation.text
            consent_revoke = revocation.json()["event"]
            assert consent_revoke["previous_event_sha256"] == consent_grant["event_sha256"]

        # Writers are stopped, so the database dump and object copy represent
        # the same stable test point.
        dump_path = temp_root / "fleet.dump"
        with dump_path.open("wb") as dump:
            _run(
                [
                    "docker",
                    "exec",
                    postgres,
                    "pg_dump",
                    "-U",
                    "fleet_test",
                    "-d",
                    "fleet_source",
                    "--format=custom",
                    "--no-owner",
                ],
                stdout=dump,
            )
        objects = s3.list_objects_v2(Bucket=source_bucket).get("Contents", [])
        if len(objects) != 1:
            raise AssertionError(
                f"Expected one CAS object in the recovery fixture; found {len(objects)}."
            )
        for item in objects:
            s3.copy_object(
                Bucket=backup_bucket,
                Key=item["Key"],
                CopySource={"Bucket": source_bucket, "Key": item["Key"]},
                MetadataDirective="COPY",
            )

        snapshot_objects = []
        for item in objects:
            object_key = str(item["Key"])
            object_bytes = s3.get_object(Bucket=backup_bucket, Key=object_key)["Body"].read()
            object_sha256 = hashlib.sha256(object_bytes).hexdigest()
            if object_sha256 != object_key.rsplit("/", 1)[-1]:
                raise ValueError(
                    f"CAS snapshot object does not match its digest address: {object_key}"
                )
            snapshot_objects.append(
                {
                    "key": object_key,
                    "size_bytes": len(object_bytes),
                    "sha256": object_sha256,
                }
            )

        project_root = Path(__file__).resolve().parents[1]
        source_revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=project_root, text=True
        ).strip()
        source_dirty = bool(
            subprocess.check_output(["git", "status", "--porcelain"], cwd=project_root, text=True)
        )
        postgres_version = subprocess.check_output(
            [
                "docker",
                "exec",
                postgres,
                "psql",
                "-U",
                "fleet_test",
                "-d",
                "fleet_source",
                "-Atc",
                "SELECT version()",
            ],
            text=True,
        ).strip()
        manifest_payload = {
            "manifest_version": "fleet-backup-manifest-v1",
            "created_at": datetime.now(UTC).isoformat(),
            "source": {
                "repository": "sightline-vision-os",
                "revision": source_revision,
                "dirty": source_dirty,
            },
            "postgres_image": POSTGRES_IMAGE,
            "database": {
                "filename": dump_path.name,
                "sha256": _sha256_file(dump_path),
                "engine_version": postgres_version,
                "schema_ddl_sha256": hashlib.sha256(
                    POSTGRES_SCHEMA_SQL.encode("utf-8")
                ).hexdigest(),
            },
            "object_snapshot": {
                "provider": "Moto S3-compatible test endpoint",
                "bucket": backup_bucket,
                "object_count": len(snapshot_objects),
                "objects": snapshot_objects,
            },
            "evidence_anchor": {
                "bundle_sha256": bundle["bundle_sha256"],
                "consent_id": "postgres-s3-recovery-consent",
                "consent_tip_sha256": consent_revoke["event_sha256"],
                "dataset_id": "recovery-dataset",
                "dataset_revision_tip_sha256": dataset_revision["manifest_sha256"],
                "evaluation_id": evaluation_result["evaluation_id"],
                "evaluation_result_sha256": evaluation_result["result_sha256"],
            },
        }
        signing_key = Ed25519PrivateKey.generate()
        public_key_bytes = signing_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        trusted_public_key_bytes = public_key_bytes
        manifest_signature = signing_key.sign(_canonical_json(manifest_payload))
        manifest_envelope = {
            "algorithm": "Ed25519",
            "public_key": base64.b64encode(public_key_bytes).decode("ascii"),
            "payload": manifest_payload,
            "signature": base64.b64encode(manifest_signature).decode("ascii"),
        }
        manifest_path = temp_root / "backup-manifest.json"
        manifest_path.write_bytes(_canonical_json(manifest_envelope))

        # Verify signature and artifact hashes before restoring either artifact.
        restored_envelope = json.loads(manifest_path.read_bytes())
        contract_path = (
            Path(__file__).resolve().parents[1] / "specs/contracts/backup-manifest.schema.json"
        )
        jsonschema.validate(
            restored_envelope,
            json.loads(contract_path.read_text(encoding="utf-8")),
            format_checker=jsonschema.FormatChecker(),
        )
        if restored_envelope.get("algorithm") != "Ed25519":
            raise ValueError("Backup manifest signature algorithm is unsupported.")
        envelope_public_key = base64.b64decode(restored_envelope["public_key"])
        if envelope_public_key != trusted_public_key_bytes:
            raise ValueError("Backup manifest signing key does not match the trusted test key.")
        verification_key = Ed25519PublicKey.from_public_bytes(trusted_public_key_bytes)
        verification_key.verify(
            base64.b64decode(restored_envelope["signature"]),
            _canonical_json(restored_envelope["payload"]),
        )
        if _sha256_file(dump_path) != restored_envelope["payload"]["database"]["sha256"]:
            raise ValueError("Database dump does not match the signed backup manifest.")
        tampered_dump_path = temp_root / "tampered-fleet.dump"
        tampered_dump_path.write_bytes(dump_path.read_bytes() + b"corruption")
        if _sha256_file(tampered_dump_path) == restored_envelope["payload"]["database"]["sha256"]:
            raise AssertionError("Tampered database dump was not rejected by its manifest digest.")
        for snapshot_object in restored_envelope["payload"]["object_snapshot"]["objects"]:
            restored_bytes = s3.get_object(Bucket=backup_bucket, Key=snapshot_object["key"])[
                "Body"
            ].read()
            if hashlib.sha256(restored_bytes).hexdigest() != snapshot_object["sha256"]:
                raise ValueError("CAS object does not match the signed backup manifest.")
        if restored_envelope["payload"]["object_snapshot"]["object_count"] != len(
            restored_envelope["payload"]["object_snapshot"]["objects"]
        ):
            raise ValueError("Manifest object count does not match its object inventory.")

        tampered_payload = dict(restored_envelope["payload"])
        tampered_payload["database"] = {"filename": dump_path.name, "sha256": "0" * 64}
        try:
            verification_key.verify(
                base64.b64decode(restored_envelope["signature"]),
                _canonical_json(tampered_payload),
            )
        except InvalidSignature:
            pass
        else:
            raise AssertionError("Tampered backup manifest was not rejected.")

        _run(["docker", "exec", postgres, "createdb", "-U", "fleet_test", "fleet_restore"])
        with dump_path.open("rb") as dump:
            _run(
                [
                    "docker",
                    "exec",
                    "-i",
                    postgres,
                    "pg_restore",
                    "-U",
                    "fleet_test",
                    "-d",
                    "fleet_restore",
                    "--no-owner",
                ],
                stdin=dump,
            )

        os.environ["SIGHTLINE_S3_BUCKET"] = backup_bucket
        restore_url = (
            f"postgresql://fleet_test:fleet_test_password@127.0.0.1:{postgres_port}/fleet_restore"
        )
        with TestClient(create_app("mock", restore_url)) as restored:
            assert (
                restored.app.state.asset_store.get(
                    digest, tenant_principal_id=tenant_principal_id
                )
                is not None
            )
            assert (
                restored.app.state.cas_store.get_bytes(
                    digest, tenant_principal_id=tenant_principal_id
                )
                == payload
            )
            detail = restored.get(f"/v1/runs/{bundle['run_id']}", headers=api_headers)
            assert detail.status_code == 200, detail.text
            restored_run = detail.json()
            assert restored_run["evidence_bundle"]["bundle_sha256"] == bundle["bundle_sha256"]
            assert restored_run["grounded_claims"]
            assert restored_run["meaning_reviews"] == [receipt]
            restored_consent = restored.get(
                "/v1/learning/consents/postgres-s3-recovery-consent", headers=api_headers
            )
            assert restored_consent.status_code == 200, restored_consent.text
            assert restored_consent.json()["active"] is False
            assert restored_consent.json()["events"][-1] == consent_revoke
            restored_dataset = restored.get(
                "/v2/learning/datasets/recovery-dataset/revisions", headers=api_headers
            )
            assert restored_dataset.status_code == 200, restored_dataset.text
            assert restored_dataset.json()["revisions"] == [dataset_revision]
            restored_evaluation = restored.get(
                "/v1/learning/evaluations/postgres-s3-recovery-evaluation", headers=api_headers
            )
            assert restored_evaluation.status_code == 200, restored_evaluation.text
            assert restored_evaluation.json()["evaluation"] == evaluation_result
            assert (
                restored_envelope["payload"]["evidence_anchor"]["evaluation_result_sha256"]
                == restored_evaluation.json()["evaluation"]["result_sha256"]
            )
            assert (
                restored_envelope["payload"]["evidence_anchor"]["consent_tip_sha256"]
                == restored_consent.json()["events"][-1]["event_sha256"]
            )
            assert (
                restored_envelope["payload"]["evidence_anchor"]["dataset_revision_tip_sha256"]
                == restored_dataset.json()["revisions"][-1]["manifest_sha256"]
            )
            denied_admission = restored.post(
                "/v2/learning/datasets/recovery-dataset/revisions",
                json={"consent_id": "postgres-s3-recovery-consent"},
                headers={**api_headers, "Idempotency-Key": "postgres-s3-dataset-admit-002"},
            )
            assert denied_admission.status_code == 409

        item = objects[0]
        s3.put_object(
            Bucket=corrupt_bucket,
            Key=item["Key"],
            Body=b"corrupted recovery object",
            Metadata={"sha256": digest},
        )
        corrupt_store = S3CasBlobStore(
            corrupt_bucket,
            prefix="evidence",
            endpoint_url=endpoint,
            region_name="us-east-1",
        )
        try:
            corrupt_store.get_bytes(digest, tenant_principal_id=tenant_principal_id)
        except ValueError as exc:
            if "integrity" not in str(exc).lower():
                raise
        else:
            raise AssertionError("Corrupt S3-compatible object was not rejected.")

        print(
            json.dumps(
                {
                    "result": "pass",
                    "postgres": "pgvector/pg16",
                    "object_store": "Moto S3-compatible server",
                    "restored_objects": len(objects),
                    "restored_bundle_sha256": bundle["bundle_sha256"],
                    "restored_review_id": receipt["review_id"],
                    "restored_consent_tip_sha256": consent_revoke["event_sha256"],
                    "restored_dataset_revision_sha256": dataset_revision["manifest_sha256"],
                    "restored_evaluation_sha256": evaluation_result["result_sha256"],
                    "corrupt_object": "failed closed",
                    "signed_manifest": "verified; modified payload rejected",
                    "manifest_sha256": _sha256_file(manifest_path),
                    "database_dump_sha256": manifest_payload["database"]["sha256"],
                    "snapshot_order": "writes stopped before database dump and object copy",
                }
            )
        )
    finally:
        if moto is not None:
            moto.terminate()
            try:
                moto.wait(timeout=5)
            except subprocess.TimeoutExpired:
                moto.kill()
                moto.wait()
        subprocess.run(
            ["docker", "rm", "-f", postgres], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
