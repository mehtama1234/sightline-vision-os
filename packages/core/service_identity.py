"""Server-side bearer credential resolution into stable service principals.

This module provides identity context for internal control-plane callers. It does
not provide transport encryption, human federation, or an HTTP middleware by itself.
"""

from __future__ import annotations

import json
import secrets
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from packages.core.models import WorkerPool


class ServiceCredentialBinding(BaseModel):
    """Server-configured active/overlap credentials for one stable principal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    principal_id: str = Field(min_length=1, max_length=128)
    capabilities: frozenset[str] = Field(min_length=1)
    tenant_principal_id: str | None = Field(default=None, min_length=1, max_length=128)
    worker_pools: frozenset[WorkerPool] = Field(default_factory=frozenset)
    tokens: tuple[str, ...] = Field(min_length=1)

    @field_validator("principal_id", "tenant_principal_id")
    @classmethod
    def valid_stable_id(cls, value: str | None) -> str | None:
        if value is not None and (value.strip() != value or not value.isprintable()):
            raise ValueError("Principal IDs must be printable strings without surrounding whitespace.")
        return value

    @field_validator("capabilities")
    @classmethod
    def valid_capabilities(cls, value: frozenset[str]) -> frozenset[str]:
        if any(not item or item.strip() != item or not item.isascii() for item in value):
            raise ValueError("Capabilities must be non-empty ASCII tokens.")
        return value

    @field_validator("tokens")
    @classmethod
    def valid_tokens(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(
            len(token) < 32
            or token.strip() != token
            or any(character.isspace() for character in token)
            or not token.isascii()
            or not token.isprintable()
            for token in value
        ):
            raise ValueError("Service credentials must be printable ASCII tokens of at least 32 characters.")
        if len(set(value)) != len(value):
            raise ValueError("A principal cannot repeat a credential.")
        return value


class VerifiedServicePrincipal(BaseModel):
    """Resolved identity and authorization context; raw credentials are never returned."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    principal_id: str
    capabilities: frozenset[str]
    tenant_principal_id: str | None
    worker_pools: frozenset[WorkerPool] = Field(default_factory=frozenset)


class ServicePrincipalRegistry:
    """Resolve bearer credentials without accepting identity headers from callers."""

    def __init__(self, bindings: tuple[ServiceCredentialBinding, ...]) -> None:
        if not bindings:
            raise ValueError("At least one service credential binding is required.")
        principal_ids = [binding.principal_id for binding in bindings]
        all_tokens = [token for binding in bindings for token in binding.tokens]
        if len(set(principal_ids)) != len(principal_ids):
            raise ValueError("Each stable principal must have one credential binding.")
        if len(set(all_tokens)) != len(all_tokens):
            raise ValueError("Service credentials must be unique across principal bindings.")
        self._bindings = bindings

    @property
    def bindings(self) -> tuple[ServiceCredentialBinding, ...]:
        """Read-only server configuration for validation and rotation checks."""
        return self._bindings

    @property
    def configured_tokens(self) -> tuple[str, ...]:
        """Credentials are exposed only for startup validation, never resolution results."""
        return tuple(token for binding in self._bindings for token in binding.tokens)

    @classmethod
    def from_json(cls, config_json: str) -> Self:
        try:
            parsed = json.loads(config_json)
            if not isinstance(parsed, list):
                raise ValueError("Service principal configuration must be a JSON array.")
            bindings = tuple(ServiceCredentialBinding.model_validate(row) for row in parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError("Service principal configuration is invalid.") from exc
        return cls(bindings)

    def resolve_bearer(
        self, authorization: str | None, *, required_capability: str
    ) -> VerifiedServicePrincipal:
        """Return a server-bound principal only for an exact configured bearer token."""
        scheme, separator, supplied = (authorization or "").partition(" ")
        if not separator or scheme.lower() != "bearer" or not supplied or supplied.strip() != supplied:
            raise PermissionError("A valid bearer credential is required.")
        matched: ServiceCredentialBinding | None = None
        for binding in self._bindings:
            for configured in binding.tokens:
                if secrets.compare_digest(supplied, configured):
                    matched = binding
        if matched is None:
            raise PermissionError("A valid bearer credential is required.")
        if required_capability not in matched.capabilities:
            raise PermissionError("Credential is not authorized for this capability.")
        return VerifiedServicePrincipal(
            principal_id=matched.principal_id,
            capabilities=matched.capabilities,
            tenant_principal_id=matched.tenant_principal_id,
            worker_pools=matched.worker_pools,
        )
