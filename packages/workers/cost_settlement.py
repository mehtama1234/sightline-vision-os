"""Trust boundary for provider-signed GPU usage settlement receipts.

This module verifies a provider's signed statement. It does not create a receipt,
dispatch work, or imply that a real provider is configured.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GpuCostSettlementReceipt(BaseModel):
    """Immutable provider assertion of metered usage and final cost for one attempt."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["gpu-cost-settlement.v1"]
    provider_id: str = Field(min_length=1, max_length=128)
    key_id: str = Field(min_length=1, max_length=128)
    receipt_id: UUID
    job_id: UUID
    tenant_principal_id: str = Field(min_length=1, max_length=128)
    attempt_count: int = Field(ge=1, le=3)
    execution_id: str = Field(min_length=1, max_length=256)
    currency: Literal["USD"]
    actual_cost_usd: Decimal = Field(ge=0, max_digits=18, decimal_places=8)
    actual_gpu_seconds: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    issued_at: datetime
    signature_base64: str = Field(min_length=1, max_length=256)

    @field_validator("issued_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Provider settlement timestamp must include a timezone.")
        return value

    def signed_payload(self) -> bytes:
        """Canonical, domain-separated payload covered by the provider signature."""
        material = self.model_dump(mode="json", exclude={"signature_base64"})
        canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return b"sightline.gpu-cost-settlement.v1\0" + canonical.encode("utf-8")

    def receipt_sha256(self) -> str:
        """Digest the complete signed envelope for immutable storage and replay checks."""
        envelope = self.model_dump(mode="json")
        canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class GpuCostSettlementRecord(BaseModel):
    """Minimal ledger result, with tenant and attempt scope visible to operators."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider_id: str
    receipt_id: UUID
    job_id: UUID
    tenant_principal_id: str
    attempt_count: int = Field(ge=1, le=3)
    receipt_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    recorded_at: datetime

    @field_validator("recorded_at")
    @classmethod
    def require_recorded_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Settlement recording time must include a timezone.")
        return value.astimezone(UTC)


class GpuCostSettlementConflict(ValueError):
    """A provider receipt conflicts with a previously settled job attempt."""


def reconciled_gpu_job_budget_cost(
    *,
    estimated_cost_usd: Decimal,
    status: str,
    attempt_count: int,
    settlements: Sequence[GpuCostSettlementReceipt],
) -> Decimal:
    """Keep estimates held until every terminal attempt has a signed settlement.

    Active or incompletely settled jobs reserve at least the original estimate and
    increase that hold if reported actual cost is already higher. Once a job is
    terminal and each attempted execution has a receipt, replace the estimate with
    the sum of provider-reported actual costs.
    """
    actual_cost = sum((receipt.actual_cost_usd for receipt in settlements), Decimal("0"))
    actual_attempts = {receipt.attempt_count for receipt in settlements}
    all_terminal_attempts_settled = (
        status in {"succeeded", "failed", "cancelled"}
        and attempt_count > 0
        and len(settlements) == attempt_count
        and actual_attempts == set(range(1, attempt_count + 1))
    )
    if all_terminal_attempts_settled:
        return actual_cost
    return max(estimated_cost_usd, actual_cost)


def verify_provider_settlement(
    receipt: GpuCostSettlementReceipt,
    *,
    trusted_public_keys: dict[tuple[str, str], bytes],
    expected_tenant_principal_id: str,
    expected_job_id: UUID,
    expected_attempt_count: int,
) -> str:
    """Verify signature and attempt binding; return the canonical envelope digest.

    Trusted keys are provisioned out-of-band by deployment configuration. Unknown
    providers/keys, malformed signatures, or cross-tenant/job/attempt receipts fail
    closed. The caller must persist the digest with an idempotency constraint before
    reporting settlement; signature validity alone is not durable settlement.
    """
    if (
        receipt.tenant_principal_id != expected_tenant_principal_id
        or receipt.job_id != expected_job_id
        or receipt.attempt_count != expected_attempt_count
    ):
        raise ValueError("Provider settlement receipt does not match the leased tenant job attempt.")
    public_key = trusted_public_keys.get((receipt.provider_id, receipt.key_id))
    if public_key is None or len(public_key) != 32:
        raise ValueError("Provider settlement signing key is not configured or invalid.")
    try:
        signature = base64.b64decode(receipt.signature_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Provider settlement signature is malformed.") from exc
    if len(signature) != 64:
        raise ValueError("Provider settlement signature is malformed.")
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:  # pragma: no cover - packaging contract
        raise RuntimeError("Provider settlement verification requires cryptography.") from exc
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, receipt.signed_payload())
    except (InvalidSignature, ValueError) as exc:
        raise ValueError("Provider settlement signature verification failed.") from exc
    return receipt.receipt_sha256()
