"""Provider-signed usage receipts fail closed unless bound to trusted work."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import jsonschema
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packages.workers.cost_settlement import (
    GpuCostSettlementReceipt,
    reconciled_gpu_job_budget_cost,
    verify_provider_settlement,
)

JOB_ID = UUID("a0e46df0-0b1f-4a0d-96cf-df60a8c57221")
TENANT_ID = "tenant-alpha"


def _signed_receipt(
    private_key: Ed25519PrivateKey | None = None,
    *,
    attempt_count: int = 2,
    actual_cost_usd: str = "0.12500000",
) -> tuple[GpuCostSettlementReceipt, bytes]:
    key = private_key or Ed25519PrivateKey.generate()
    unsigned = GpuCostSettlementReceipt(
        schema_version="gpu-cost-settlement.v1",
        provider_id="provider-test",
        key_id="key-2026-01",
        receipt_id=UUID("8da8d08f-529a-48c7-a7fd-3a9eeb5b0239"),
        job_id=JOB_ID,
        tenant_principal_id=TENANT_ID,
        attempt_count=attempt_count,
        execution_id="provider-execution-19",
        currency="USD",
        actual_cost_usd=Decimal(actual_cost_usd),
        actual_gpu_seconds=Decimal("11.500000"),
        issued_at=datetime(2026, 12, 5, tzinfo=UTC),
        signature_base64="AA==",
    )
    signature = key.sign(unsigned.signed_payload())
    receipt = unsigned.model_copy(update={"signature_base64": base64.b64encode(signature).decode()})
    public_key = key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return receipt, public_key


def _verify(receipt: GpuCostSettlementReceipt, public_key: bytes) -> str:
    return verify_provider_settlement(
        receipt,
        trusted_public_keys={(receipt.provider_id, receipt.key_id): public_key},
        expected_tenant_principal_id=TENANT_ID,
        expected_job_id=JOB_ID,
        expected_attempt_count=2,
    )


def test_signed_receipt_verifies_and_has_stable_envelope_digest() -> None:
    receipt, public_key = _signed_receipt()
    digest = _verify(receipt, public_key)
    assert len(digest) == 64
    assert _verify(receipt, public_key) == digest


@pytest.mark.parametrize(
    ("expected_tenant", "expected_job", "expected_attempt"),
    [
        ("tenant-beta", JOB_ID, 2),
        (TENANT_ID, UUID("a0e46df0-0b1f-4a0d-96cf-df60a8c57222"), 2),
        (TENANT_ID, JOB_ID, 1),
    ],
)
def test_receipt_cannot_be_replayed_for_another_scope_or_attempt(
    expected_tenant: str, expected_job: UUID, expected_attempt: int
) -> None:
    receipt, public_key = _signed_receipt()
    with pytest.raises(ValueError, match="does not match"):
        verify_provider_settlement(
            receipt,
            trusted_public_keys={(receipt.provider_id, receipt.key_id): public_key},
            expected_tenant_principal_id=expected_tenant,
            expected_job_id=expected_job,
            expected_attempt_count=expected_attempt,
        )


def test_unknown_key_and_tampered_amount_fail_closed() -> None:
    receipt, public_key = _signed_receipt()
    with pytest.raises(ValueError, match="not configured"):
        verify_provider_settlement(
            receipt,
            trusted_public_keys={},
            expected_tenant_principal_id=TENANT_ID,
            expected_job_id=JOB_ID,
            expected_attempt_count=2,
        )

    tampered = receipt.model_copy(update={"actual_cost_usd": Decimal("0.13")})
    with pytest.raises(ValueError, match="signature verification failed"):
        _verify(tampered, public_key)


def test_a_different_providers_key_cannot_assert_usage() -> None:
    receipt, _ = _signed_receipt()
    _, different_key = _signed_receipt()
    with pytest.raises(ValueError, match="signature verification failed"):
        _verify(receipt, different_key)


def test_published_receipt_schema_accepts_the_runtime_envelope() -> None:
    receipt, _public_key = _signed_receipt()
    schema_path = Path(__file__).parents[2] / "specs/contracts/gpu-cost-settlement.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(receipt.model_dump(mode="json"), schema)
    invalid = receipt.model_dump(mode="json")
    invalid["unsigned_field"] = "not allowed"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid, schema)


def test_daily_budget_replaces_estimate_only_after_all_terminal_attempts_settle() -> None:
    receipt_one, _ = _signed_receipt(attempt_count=1, actual_cost_usd="0.10")
    receipt_two, _ = _signed_receipt(attempt_count=2, actual_cost_usd="0.08")
    estimate = Decimal("0.30")
    assert reconciled_gpu_job_budget_cost(
        estimated_cost_usd=estimate,
        status="succeeded",
        attempt_count=2,
        settlements=(receipt_one, receipt_two),
    ) == Decimal("0.18")
    assert reconciled_gpu_job_budget_cost(
        estimated_cost_usd=estimate,
        status="succeeded",
        attempt_count=2,
        settlements=(receipt_one,),
    ) == estimate
    assert reconciled_gpu_job_budget_cost(
        estimated_cost_usd=estimate,
        status="queued",
        attempt_count=1,
        settlements=(receipt_one,),
    ) == estimate
    expensive_receipt, _ = _signed_receipt(attempt_count=1, actual_cost_usd="0.45")
    assert reconciled_gpu_job_budget_cost(
        estimated_cost_usd=estimate,
        status="failed",
        attempt_count=1,
        settlements=(expensive_receipt,),
    ) == Decimal("0.45")
