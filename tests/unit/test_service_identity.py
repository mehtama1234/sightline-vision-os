"""Tests for server-side identity binding and scoped bearer credentials."""

import json

import pytest
from pydantic import ValidationError

from packages.core.service_identity import (
    ServiceCredentialBinding,
    ServicePrincipalRegistry,
)

TOKEN_OLD = "active-and-retiring-service-token-" + "a" * 24
TOKEN_NEW = "new-active-service-token-" + "b" * 28
TENANT_TOKEN = "other-tenant-service-token-" + "c" * 27


def _binding(token_list: list[str] | None = None, **overrides: object):
    values: dict[str, object] = {
        "principal_id": "sightline-geometry-submitter",
        "capabilities": ["gpu:jobs:submit", "gpu:jobs:read", "gpu:jobs:cancel"],
        "tenant_principal_id": "tenant-acme",
        "tokens": token_list or [TOKEN_OLD, TOKEN_NEW],
    }
    values.update(overrides)
    return ServiceCredentialBinding.model_validate(values)


def test_active_and_overlap_credentials_resolve_to_same_server_identity() -> None:
    registry = ServicePrincipalRegistry((_binding(),))

    for token in (TOKEN_OLD, TOKEN_NEW):
        principal = registry.resolve_bearer(
            f"Bearer {token}", required_capability="gpu:jobs:submit"
        )
        assert principal.principal_id == "sightline-geometry-submitter"
        assert principal.tenant_principal_id == "tenant-acme"
        assert token not in principal.model_dump_json()


def test_retired_and_wrong_scope_credentials_fail_closed() -> None:
    registry = ServicePrincipalRegistry((_binding([TOKEN_NEW]),))
    with pytest.raises(PermissionError, match="valid bearer"):
        registry.resolve_bearer(f"Bearer {TOKEN_OLD}", required_capability="gpu:jobs:submit")
    with pytest.raises(PermissionError, match="not authorized"):
        registry.resolve_bearer(f"Bearer {TOKEN_NEW}", required_capability="gpu:jobs:work")


@pytest.mark.parametrize(
    "authorization",
    [None, "Basic abc", "Bearer", f"Bearer  {TOKEN_NEW}", f"Bearer {TOKEN_NEW} extra"],
)
def test_malformed_authorization_fails_closed(authorization: str | None) -> None:
    registry = ServicePrincipalRegistry((_binding(),))
    with pytest.raises(PermissionError):
        registry.resolve_bearer(authorization, required_capability="gpu:jobs:submit")


def test_registry_rejects_duplicate_principal_and_cross_principal_tokens() -> None:
    first = _binding()
    duplicate_principal = _binding(["third-distinct-token-" + "d" * 30])
    with pytest.raises(ValueError, match="one credential binding"):
        ServicePrincipalRegistry((first, duplicate_principal))

    other = _binding(
        [TENANT_TOKEN],
        principal_id="tenant-b-submitter",
        tenant_principal_id="tenant-b",
    )
    shared = _binding([TOKEN_OLD])
    with pytest.raises(ValueError, match="unique across"):
        ServicePrincipalRegistry((shared, other.model_copy(update={"tokens": (TOKEN_OLD,)})))


def test_json_config_validation_rejects_short_secrets() -> None:
    value = {
        "principal_id": "service-a",
        "capabilities": ["gpu:jobs:submit"],
        "tenant_principal_id": "tenant-a",
        "tokens": ["too-short"],
    }
    with pytest.raises(ValidationError):
        ServiceCredentialBinding.model_validate(value)
    with pytest.raises(ValueError, match="configuration is invalid"):
        ServicePrincipalRegistry.from_json(json.dumps([value]))
