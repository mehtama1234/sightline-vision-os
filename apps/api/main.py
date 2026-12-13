"""Sightline Vision OS FastAPI Gateway (v2).

Implements every v1 endpoint plus v2 Persistence/CAS (`/v1/assets/upload`, `/v1/runs`,
`/v1/runs/{run_id}`), Local CPU Inference Lane (`SIGHTLINE_WORKER_MODE=local`),
Product 6 Shield (`/v1/shield/inspect`), Product 7 Atlas (`/v1/atlas/analyze` and
`/v1/atlas/analyze-change`), and Cross-Product Flywheel (`/v1/flywheel/chain`).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import secrets
import struct
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, TypeVar
from urllib.parse import urlsplit

import httpx
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from apps.api.store import ContentAddressedAssetStore
from packages.core.agentic_search import (
    AgenticSpatialSearchRequest,
    SafeHoldDistillRequest,
    distill_safehold_trace,
    run_agentic_spatial_search,
)
from packages.core.crypto import (
    compute_bundle_sha256,
    compute_params_hash,
    scope_evidence_bundle_to_tenant,
    sha256_bytes,
    verify_canonical_evidence_bundle,
    verify_evidence_bundle,
)
from packages.core.invariants import evaluate_invariant_6
from packages.core.learning_consent import (
    learning_consent_event_sha256,
    learning_consent_history_state,
    learning_data_handling_policy_sha256,
)
from packages.core.learning_dataset import (
    learning_dataset_revision_sha256,
    verify_learning_dataset_evaluation_eligibility,
)
from packages.core.learning_evaluation import (
    learning_evaluation_result_sha256,
    verify_learning_evaluation_result,
    verify_trusted_learning_evaluation_runner,
)
from packages.core.models import (
    AssetCreateRequest,
    AssetRecord,
    AtlasAnalyzeRequest,
    EdgeTtaHeartbeatRequest,
    FlywheelChainRequest,
    HealthResponse,
    LearningConsentGrantRequest,
    LearningConsentGrantV2Request,
    LearningDatasetAdmissionRequest,
    LearningEvaluationSubmission,
    LearningEvaluationSubmissionV2,
    MeaningReviewReceipt,
    MeaningReviewRequest,
    MeaningReviewResponse,
    MediaType,
    PixelGridProvenance,
    PixelGridTransformToCapture,
    ProductName,
    ResearchTraceResponse,
    RunDetail,
    RunsListResponse,
    RunSummary,
    ShieldInspectRequest,
    SpatialCoordinateContract,
    SpatialPixelGridDeriveRequest,
    SpatialReconstructRequest,
    StudioGenerateRequest,
    VerifyQueryRequest,
)
from packages.core.route_security import required_route_capability
from packages.core.service_identity import ServicePrincipalRegistry, VerifiedServicePrincipal
from packages.observability.tracing import (
    configure_request_tracing,
    inject_current_trace_context,
    pipeline_stage_span,
    set_pipeline_gate_outcome,
)
from packages.orchestrator.dag import DeterministicDagOrchestrator
from packages.products.atlas import AtlasPipeline
from packages.products.edge import EdgePipeline
from packages.products.flywheel import FlywheelOrchestrator
from packages.products.reflex import ReflexController
from packages.products.research_trace import get_research_trace
from packages.products.shield import ShieldPipeline
from packages.products.spatial import SpatialPipeline
from packages.products.spatial.adaptive_surgeon import (
    AdaptiveGeometricSurgeon,
    AdaptiveRouteRequest,
)
from packages.products.spatial.image_adapter import derive_pixel_grid
from packages.products.spatial.online_stream import (
    OnlineStreamChunkRequest,
    process_online_stream_chunk,
)
from packages.products.studio import StudioPipeline
from packages.products.verify import VerifyPipeline
from packages.storage.cas import create_blob_store
from packages.storage.repository import (
    DEFAULT_TENANT_PRINCIPAL_ID,
    create_storage_repository,
    resolve_database_url,
)
from packages.workers.cost_settlement import (
    GpuCostSettlementConflict,
    GpuCostSettlementReceipt,
    GpuCostSettlementRecord,
)
from packages.workers.factory import create_worker, get_worker_mode
from packages.workers.gpu_control_plane import (
    GpuAttemptFinishRequest,
    GpuControlPlane,
    GpuJobEvent,
    GpuJobPage,
    GpuJobReservation,
    GpuJobSubmissionRequest,
    GpuJobTelemetry,
    GpuLeaseCheckRequest,
    GpuLeaseCheckResponse,
    GpuLeaseClaimRequest,
    GpuProviderKeyNotConfigured,
    load_gpu_control_plane_configuration,
)
from packages.workers.sqlite_job_ledger import GpuJobConflict

API_VERSION = "2.0.0"
REFLEX_TICK_SECONDS = 0.02  # 50 Hz
MAX_ASSET_UPLOAD_BYTES = 128 * 1024 * 1024
MAX_ASSET_UPLOAD_REQUEST_BYTES = 130 * 1024 * 1024
LOCAL_DEMO_INTEROP_TOKEN = "local-fleet-demo-token-change-before-deploy"
_GpuActionResult = TypeVar("_GpuActionResult")
GPU_BEARER_SCHEME = HTTPBearer(
    auto_error=False,
    scheme_name="GpuServiceBearerAuth",
    bearerFormat="opaque",
    description=(
        "Server-configured service credential resolving to a stable principal, tenant binding, "
        "and explicit GPU job capabilities. Active/overlap credentials retain one principal."
    ),
)


class UploadBodySizeLimitMiddleware:
    """Bound asset uploads before multipart parsing can spool them to disk."""

    def __init__(self, app: Any, *, path: str, max_bytes: int) -> None:
        self.app = app
        self.path = path
        self.max_bytes = max_bytes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("path") != self.path:
            await self.app(scope, receive, send)
            return

        headers = scope.get("headers", [])
        content_lengths = [value for name, value in headers if name.lower() == b"content-length"]
        has_transfer_encoding = any(name.lower() == b"transfer-encoding" for name, _ in headers)
        if len(content_lengths) > 1 or (has_transfer_encoding and content_lengths):
            await self._send_error(send, 400, "Ambiguous upload request framing is not supported.")
            return
        if content_lengths:
            raw_content_length = content_lengths[0]
            if not raw_content_length.isdigit():
                await self._send_error(send, 400, "Upload Content-Length must be a non-negative integer.")
                return
            if int(raw_content_length) > self.max_bytes:
                await self._send_error(send, 413, "Upload request exceeds the 130 MiB limit.")
                return

        received_bytes = 0
        body_too_large = False
        response_started = False

        async def limited_receive() -> Any:
            nonlocal received_bytes, body_too_large
            message = await receive()
            if message.get("type") == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_bytes:
                    body_too_large = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if body_too_large:
                return
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not body_too_large:
                raise
        if body_too_large and not response_started:
            await self._send_error(send, 413, "Upload request exceeds the 130 MiB limit.")

    async def _send_error(self, send: Any, status_code: int, detail: str) -> None:
        body = json.dumps({"detail": detail}, separators=(",", ":")).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class RouteBearerAuthMiddleware:
    """Optional fail-closed API perimeter for every non-public route.

    This perimeter credential establishes that a caller is authenticated; endpoint
    capabilities and tenant-scoped storage authorization remain separate controls.
    """

    def __init__(
        self,
        app: Any,
        *,
        token: str | None,
        principal_registry: ServicePrincipalRegistry | None = None,
    ) -> None:
        self.app = app
        self.token = token
        self.principal_registry = principal_registry

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        scope_type = scope.get("type")
        path = scope.get("path", "")
        method = scope.get("method", "").upper()
        if scope_type not in {"http", "websocket"} or not path.startswith(("/v1/", "/v2/")):
            await self.app(scope, receive, send)
            return
        capability = required_route_capability(method, path, scope_type=scope_type)
        if capability is None:
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers", [])
        authorization_values = [
            value.decode("latin-1") for name, value in headers if name.lower() == b"authorization"
        ]
        authorization = authorization_values[0] if len(authorization_values) == 1 else ""
        scheme, separator, supplied = authorization.partition(" ")
        authorization_header = authorization if separator else ""
        principal: VerifiedServicePrincipal | None = None
        authorization_error = ""
        if self.principal_registry is not None:
            try:
                principal = self.principal_registry.resolve_bearer(
                    authorization_header, required_capability=capability
                )
            except PermissionError as exc:
                authorization_error = str(exc)
        elif (
            not separator
            or scheme.lower() != "bearer"
            or not supplied
            or self.token is None
            or not secrets.compare_digest(supplied, self.token)
        ):
            authorization_error = "A valid bearer credential is required."
        else:
            principal = VerifiedServicePrincipal(
                principal_id="sightline-api-perimeter",
                capabilities=frozenset({"api:access"}),
                tenant_principal_id=None,
            )

        if authorization_error:
            forbidden = authorization_error.startswith("Credential is not authorized")
            if scope_type == "websocket":
                await send({"type": "websocket.close", "code": 4403 if forbidden else 4401})
                return
            detail = (
                "API principal is not authorized for this route."
                if forbidden
                else "Valid API bearer credentials are required."
            )
            body = json.dumps({"detail": detail}).encode()
            response_headers = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ]
            if not forbidden:
                response_headers.append((b"www-authenticate", b"Bearer"))
            await send(
                {
                    "type": "http.response.start",
                    "status": 403 if forbidden else 401,
                    "headers": response_headers,
                }
            )
            await send({"type": "http.response.body", "body": body})
            return
        if principal is not None:
            scope.setdefault("state", {})["verified_service_principal"] = principal.model_dump(mode="json")
        await self.app(scope, receive, send)


def _format_sse(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


def _previous_credentials(environment_variable: str) -> tuple[str, ...]:
    return tuple(
        credential.strip()
        for credential in os.environ.get(environment_variable, "").split(",")
        if credential.strip()
    )


def _verify_stored_bundle_lineage(
    bundle: dict[str, Any], storage: Any, tenant_principal_id: str
) -> bool:
    """Recompute each stored bundle digest and follow its exact parent chain."""
    current = bundle
    visited: set[str] = set()
    for _ in range(32):
        valid, _errors = verify_evidence_bundle(current)
        digest = current.get("bundle_sha256")
        if not valid or not isinstance(digest, str) or digest in visited:
            return False
        visited.add(digest)
        parent_digest = current.get("parent_bundle_sha256")
        if parent_digest is None:
            return True
        if not isinstance(parent_digest, str) or parent_digest in visited:
            return False
        parent = storage.get_evidence_bundle(parent_digest, tenant_principal_id=tenant_principal_id)
        if (
            not isinstance(parent, dict)
            or parent.get("bundle_sha256") != parent_digest
        ):
            return False
        current = parent
    return False


def _sanitize_validation_errors(obj: Any) -> Any:
    """Recursively replace non-finite floats so 422 JSON serialization never raises ValueError."""
    if isinstance(obj, float):
        return str(obj) if not math.isfinite(obj) else obj
    if isinstance(obj, dict):
        return {key: _sanitize_validation_errors(val) for key, val in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_validation_errors(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_sanitize_validation_errors(item) for item in obj)
    return obj


def create_app(
    worker_mode: str | None = None,
    database_url: str | None = None,
    cas_dir: str | Path | None = None,
    image_adapter_token: str | None = None,
) -> FastAPI:
    """Construct a configured Sightline Vision OS v2 FastAPI application."""
    resolved_mode = get_worker_mode(worker_mode)
    runtime_environment = os.environ.get(
        "SIGHTLINE_RUNTIME_ENVIRONMENT", "development"
    ).strip().lower()
    if runtime_environment not in {"development", "test", "production"}:
        raise RuntimeError(
            "SIGHTLINE_RUNTIME_ENVIRONMENT must be development, test, or production."
        )
    enforce_route_auth = os.environ.get("SIGHTLINE_ENFORCE_ROUTE_AUTH", "").strip().lower()
    if enforce_route_auth and enforce_route_auth not in {"1", "true", "yes", "0", "false", "no"}:
        raise RuntimeError("SIGHTLINE_ENFORCE_ROUTE_AUTH must be a boolean value when set.")
    route_auth_token = os.environ.get("SIGHTLINE_API_ACCESS_TOKEN", "").strip()
    route_principals_json = os.environ.get("SIGHTLINE_API_SERVICE_PRINCIPALS", "").strip()
    if runtime_environment == "production" and enforce_route_auth in {"0", "false", "no"}:
        raise RuntimeError("Production runtime cannot disable route authentication.")
    if runtime_environment == "production" and not route_principals_json:
        raise RuntimeError(
            "Production runtime requires SIGHTLINE_API_SERVICE_PRINCIPALS with tenant-bound identities."
        )
    route_auth_enabled = enforce_route_auth in {"1", "true", "yes"} or (
        runtime_environment == "production" and not enforce_route_auth
    )
    route_principal_registry: ServicePrincipalRegistry | None = None
    if route_principals_json:
        if route_auth_token:
            raise RuntimeError(
                "Configure SIGHTLINE_API_SERVICE_PRINCIPALS or SIGHTLINE_API_ACCESS_TOKEN, not both."
            )
        try:
            route_principal_registry = ServicePrincipalRegistry.from_json(route_principals_json)
        except ValueError as exc:
            raise RuntimeError("SIGHTLINE_API_SERVICE_PRINCIPALS configuration is invalid.") from exc
        if any(binding.tenant_principal_id is None for binding in route_principal_registry.bindings):
            raise RuntimeError("Every Sightline API service principal must be bound to a tenant.")
    if route_auth_enabled and route_principal_registry is None and (
        len(route_auth_token) < 32 or route_auth_token != os.environ.get("SIGHTLINE_API_ACCESS_TOKEN", "")
    ):
        raise RuntimeError(
            "Route-auth mode requires SIGHTLINE_API_SERVICE_PRINCIPALS or an explicit "
            "SIGHTLINE_API_ACCESS_TOKEN of at least 32 characters."
        )
    if route_principal_registry is not None and not route_auth_enabled:
        raise RuntimeError("SIGHTLINE_API_SERVICE_PRINCIPALS requires route authentication to be enabled.")
    configured_image_adapter_token = (
        image_adapter_token
        if image_adapter_token is not None
        else os.environ.get("SIGHTLINE_IMAGE_ADAPTER_TOKEN", "")
    ).strip()
    image_adapter_previous_tokens = _previous_credentials(
        "SIGHTLINE_IMAGE_ADAPTER_PREVIOUS_TOKENS"
    )
    configured_interop_token = os.environ.get("SIGHTLINE_TO_LUMEN_INTEROP_TOKEN", "").strip()
    lumen_graphics_api_url = os.environ.get(
        "LUMEN_GRAPHICS_API_URL", "http://lumen-api:8000"
    ).strip().rstrip("/")
    lumen_interop_token = configured_interop_token or os.environ.get(
        "LUMEN_INTEROP_TOKEN", ""
    ).strip()
    configured_review_token = os.environ.get("SIGHTLINE_MEANING_REVIEW_TOKEN", "").strip()
    review_previous_tokens = _previous_credentials("SIGHTLINE_MEANING_REVIEW_PREVIOUS_TOKENS")
    configured_reviewer_id = os.environ.get("SIGHTLINE_MEANING_REVIEWER_ID", "").strip()
    reviewer_credentials_json = os.environ.get("SIGHTLINE_MEANING_REVIEW_CREDENTIALS", "").strip()
    reviewer_credentials: tuple[tuple[str, str], ...]
    explicit_reviewer_credentials = bool(reviewer_credentials_json)
    if explicit_reviewer_credentials:
        if configured_review_token or review_previous_tokens or configured_reviewer_id:
            raise RuntimeError(
                "Use SIGHTLINE_MEANING_REVIEW_CREDENTIALS or the legacy single-reviewer settings, not both."
            )
        try:
            reviewer_config = json.loads(reviewer_credentials_json)
        except json.JSONDecodeError as exc:
            raise RuntimeError("SIGHTLINE_MEANING_REVIEW_CREDENTIALS must be a JSON object.") from exc
        if not isinstance(reviewer_config, dict) or not reviewer_config:
            raise RuntimeError("SIGHTLINE_MEANING_REVIEW_CREDENTIALS must be a non-empty JSON object.")
        reviewer_entries: list[tuple[str, str]] = []
        for reviewer_id, tokens in reviewer_config.items():
            if not isinstance(reviewer_id, str) or not isinstance(tokens, list) or not tokens:
                raise RuntimeError(
                    "Each Meaning Review credential entry must map a reviewer ID to a non-empty token list."
                )
            if (
                not reviewer_id
                or len(reviewer_id) > 128
                or not reviewer_id.isprintable()
                or reviewer_id.strip() != reviewer_id
                or any(not isinstance(token, str) or not token.strip() or token.strip() != token for token in tokens)
            ):
                raise RuntimeError("Meaning Review reviewer IDs and credentials must be valid strings.")
            reviewer_entries.extend((token, reviewer_id) for token in tokens)
        reviewer_credentials = tuple(reviewer_entries)
    elif configured_review_token and configured_reviewer_id:
        reviewer_credentials = tuple(
            (token, configured_reviewer_id)
            for token in (configured_review_token, *review_previous_tokens)
        )
    else:
        reviewer_credentials = ()
    gpu_control_plane_config = load_gpu_control_plane_configuration()
    if gpu_control_plane_config is not None:
        existing_capability_tokens = {
            configured_interop_token,
            *image_adapter_previous_tokens,
            *([configured_image_adapter_token] if configured_image_adapter_token else []),
            *(token for token, _reviewer_id in reviewer_credentials),
        } - {""}
        if existing_capability_tokens.intersection(
            gpu_control_plane_config.registry.configured_tokens
        ):
            raise RuntimeError("GPU service credentials must be unique across API capabilities.")
    enforce_scoped_credentials = os.environ.get(
        "SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS", ""
    ).strip().lower()
    if enforce_scoped_credentials and enforce_scoped_credentials not in {
        "1", "true", "yes", "0", "false", "no"
    }:
        raise RuntimeError("SIGHTLINE_ENFORCE_SCOPED_CREDENTIALS must be a boolean value when set.")
    if enforce_scoped_credentials in {"1", "true", "yes"}:
        credentials_by_capability = {
            "interop": (configured_interop_token,),
            "image_adapter": (configured_image_adapter_token, *image_adapter_previous_tokens),
            "meaning_review": tuple(token for token, _reviewer_id in reviewer_credentials),
        }
        if gpu_control_plane_config is not None:
            credentials_by_capability["gpu_control_plane"] = (
                gpu_control_plane_config.registry.configured_tokens
            )
        if any(not credentials or not credentials[0] for credentials in credentials_by_capability.values()):
            raise RuntimeError(
                "Strict scoped credential mode requires explicit interop, image-adapter, and meaning-review credentials."
            )
        used_credentials: set[str] = set()
        for credentials in credentials_by_capability.values():
            if any(len(token) < 32 or token.strip() != token for token in credentials):
                raise RuntimeError(
                    "Strict scoped credentials must be at least 32 characters and contain no surrounding whitespace."
                )
            if (
                len(set(credentials)) != len(credentials)
                or used_credentials.intersection(credentials)
            ):
                raise RuntimeError(
                    "Strict scoped credential mode requires unique credentials for every capability and rotation."
                )
            if LOCAL_DEMO_INTEROP_TOKEN in credentials:
                raise RuntimeError("Strict scoped credential mode cannot use the local demo credential.")
            used_credentials.update(credentials)
        if not explicit_reviewer_credentials:
            raise RuntimeError(
                "Strict scoped credential mode requires SIGHTLINE_MEANING_REVIEW_CREDENTIALS "
                "to bind each credential to an audited reviewer identity."
            )
        try:
            lumen_url = urlsplit(lumen_graphics_api_url)
            lumen_host = lumen_url.hostname
        except ValueError as exc:
            raise RuntimeError(
                "Strict scoped credential mode requires a valid HTTPS LUMEN_GRAPHICS_API_URL."
            ) from exc
        if (
            lumen_url.scheme.lower() != "https"
            or not lumen_host
            or lumen_url.port == 0
            or lumen_url.username is not None
            or lumen_url.password is not None
        ):
            raise RuntimeError(
                "Strict scoped credential mode requires LUMEN_GRAPHICS_API_URL to use HTTPS "
                "without embedded credentials."
            )

    resolved_database_url = resolve_database_url(database_url)
    storage = create_storage_repository(resolved_database_url)
    gpu_control_plane = (
        GpuControlPlane(gpu_control_plane_config, resolved_database_url)
        if gpu_control_plane_config is not None
        else None
    )
    cas_store = create_blob_store(cas_dir)
    worker = create_worker(resolved_mode, cas_store=cas_store)
    orchestrator = DeterministicDagOrchestrator(worker)
    # The safety loop owns a separate CPU-only worker and orchestrator even in GPU mode.
    reflex_worker = create_worker("local", cas_store=cas_store)
    reflex_orchestrator = DeterministicDagOrchestrator(reflex_worker)
    asset_store = ContentAddressedAssetStore(repository=storage, cas_store=cas_store)

    spatial_pipeline = SpatialPipeline(orchestrator)
    studio_pipeline = StudioPipeline(orchestrator)
    verify_pipeline = VerifyPipeline(orchestrator)
    edge_pipeline = EdgePipeline(orchestrator)
    shield_pipeline = ShieldPipeline(orchestrator)
    atlas_pipeline = AtlasPipeline(orchestrator)
    flywheel_orchestrator = FlywheelOrchestrator(
        orchestrator,
        storage,
        worker_mode=resolved_mode,
        reflex_orchestrator=reflex_orchestrator,
        spatial_pipeline=spatial_pipeline,
        shield_pipeline=shield_pipeline,
        verify_pipeline=verify_pipeline,
    )

    if route_auth_enabled:
        protected_credentials = {
            configured_interop_token,
            configured_image_adapter_token,
            *image_adapter_previous_tokens,
            *(token for token, _reviewer_id in reviewer_credentials),
            *(gpu_control_plane_config.registry.configured_tokens if gpu_control_plane_config else ()),
        } - {""}
        route_credentials = (
            route_principal_registry.configured_tokens
            if route_principal_registry is not None
            else (route_auth_token,)
        )
        if protected_credentials.intersection(route_credentials):
            raise RuntimeError("Route-auth credentials must be unique from endpoint credentials.")

    application = FastAPI(
        title="Sightline Vision OS API",
        version=API_VERSION,
        description=(
            "Composable Visual Intelligence Platform API powering Sightline Spatial, "
            "Studio, Verify, Reflex, Edge, Shield, Atlas, and Cross-Product Flywheel "
            "with persistent CAS/SQLite/PostgreSQL storage, SHA-256 provenance, "
            "deterministic Evidence Bundles, and 8 non-compensatory safety/grounding gates."
        ),
    )

    @application.exception_handler(RequestValidationError)
    async def request_validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized = _sanitize_validation_errors(
            jsonable_encoder(_sanitize_validation_errors(exc.errors()))
        )
        return JSONResponse(status_code=422, content={"detail": sanitized})

    application.add_middleware(
        UploadBodySizeLimitMiddleware,
        path="/v1/assets/upload",
        max_bytes=MAX_ASSET_UPLOAD_REQUEST_BYTES,
    )
    if route_auth_enabled:
        application.add_middleware(
            RouteBearerAuthMiddleware,
            token=route_auth_token if route_principal_registry is None else None,
            principal_registry=route_principal_registry,
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose internals on app.state for inspection & test verification
    application.state.worker_mode = resolved_mode
    application.state.storage = storage
    application.state.cas_store = cas_store
    application.state.orchestrator = orchestrator
    application.state.reflex_worker_mode = reflex_worker.mode
    application.state.reflex_orchestrator = reflex_orchestrator
    application.state.flywheel_orchestrator = flywheel_orchestrator
    adaptive_surgeon = AdaptiveGeometricSurgeon()
    application.state.asset_store = asset_store
    application.state.gpu_control_plane = gpu_control_plane
    application.state.adaptive_surgeon = adaptive_surgeon

    def meaning_review_configuration() -> tuple[tuple[tuple[str, str], ...], bool]:
        accepted_tokens = tuple(token for token, _reviewer_id in reviewer_credentials)
        configured = (
            bool(accepted_tokens)
            and all(len(token) >= 32 for token in accepted_tokens)
            and len(set(accepted_tokens)) == len(accepted_tokens)
            and all(
                reviewer_id and len(reviewer_id) <= 128 and reviewer_id.isprintable()
                for _token, reviewer_id in reviewer_credentials
            )
        )
        return reviewer_credentials, configured

    async def get_authenticated_tenant(request: Request) -> AsyncIterator[str]:
        """Bind the verified tenant to the whole request, including worker CAS reads."""
        state = request.scope.get("state")
        principal = (
            state.get("verified_service_principal")
            if isinstance(state, dict)
            else None
        )
        if isinstance(principal, dict):
            tenant = principal.get("tenant_principal_id")
            if isinstance(tenant, str) and tenant:
                with cas_store.tenant_scope(tenant):
                    yield tenant
                return
        with cas_store.tenant_scope(DEFAULT_TENANT_PRINCIPAL_ID):
            yield DEFAULT_TENANT_PRINCIPAL_ID

    def require_learning_controller(
        request: Request,
        tenant_principal_id: str,
        required_capability: str = "learning:consent",
    ) -> str:
        """Require a verified tenant-bound controller; caller identity headers are ignored."""
        state = request.scope.get("state")
        principal = state.get("verified_service_principal") if isinstance(state, dict) else None
        capabilities = principal.get("capabilities") if isinstance(principal, dict) else None
        if route_principal_registry is None:
            raise HTTPException(
                status_code=503,
                detail="Learning consent requires configured tenant-scoped service principals.",
            )
        if (
            not isinstance(principal, dict)
            or not isinstance(capabilities, list)
            or required_capability not in capabilities
            or principal.get("tenant_principal_id") != tenant_principal_id
            or not isinstance(principal.get("principal_id"), str)
        ):
            raise HTTPException(
                status_code=403,
                detail=f"A tenant-bound {required_capability} principal is required.",
            )
        return str(principal["principal_id"])

    def consent_event_id(tenant_principal_id: str, consent_id: str, idempotency_key: str) -> str:
        seed = f"{tenant_principal_id}:{consent_id}:{idempotency_key}".encode()
        return f"lce-{hashlib.sha256(seed).hexdigest()[:32]}"

    def load_learning_consent_history(
        consent_id: str, *, tenant_principal_id: str
    ) -> list[dict[str, Any]]:
        try:
            return storage.list_learning_consent_events(
                consent_id, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=409, detail="Stored consent history failed chain verification."
            ) from exc

    def load_learning_dataset_history(
        dataset_id: str, *, tenant_principal_id: str
    ) -> list[dict[str, Any]]:
        try:
            return storage.list_learning_dataset_revisions(
                dataset_id, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=409, detail="Stored learning dataset history failed chain verification."
            ) from exc

    def approved_consent_lineage(
        bundle_sha256: str,
        claim_id: str,
        *,
        tenant_principal_id: str,
        retention_days: int | None = None,
    ) -> tuple[dict[str, Any], str]:
        bundle = storage.get_evidence_bundle(
            bundle_sha256, tenant_principal_id=tenant_principal_id
        )
        if (
            bundle is None
            or bundle.get("bundle_sha256") != bundle_sha256
            or not _verify_stored_bundle_lineage(bundle, storage, tenant_principal_id)
        ):
            raise HTTPException(status_code=409, detail="Consent requires verified stored bundle lineage.")
        current_bundle = bundle
        for _ in range(32):
            if current_bundle.get("gate_status") != "PASS" or not current_bundle.get("c2pa_verified"):
                raise HTTPException(
                    status_code=409,
                    detail="Consent requires every stored upstream gate and provenance check to pass.",
                )
            parent_digest = current_bundle.get("parent_bundle_sha256")
            if parent_digest is None:
                break
            parent_bundle = storage.get_evidence_bundle(
                str(parent_digest), tenant_principal_id=tenant_principal_id
            )
            if parent_bundle is None:
                raise HTTPException(status_code=409, detail="Consent parent bundle is missing.")
            current_bundle = parent_bundle
        run_id = bundle.get("run_id")
        if not isinstance(run_id, str):
            raise HTTPException(status_code=409, detail="Stored bundle has no Verify run lineage.")
        run = storage.get_run(run_id, tenant_principal_id=tenant_principal_id)
        if (
            run is None
            or run.get("product") != "verify"
            or run.get("bundle_sha256") != bundle_sha256
            or run.get("gate_status") != "PASS"
            or bundle.get("gate_status") != "PASS"
            or bundle.get("claims_allowed") is not False
            or not bundle.get("c2pa_verified")
        ):
            raise HTTPException(status_code=409, detail="Consent requires a passing, tenant-owned Verify run.")
        source_asset_sha256 = bundle.get("input_sha256")
        if not isinstance(source_asset_sha256, str):
            raise HTTPException(status_code=409, detail="Stored bundle has no source asset digest.")
        require_tenant_owned_asset(
            source_asset_sha256,
            tenant_principal_id=tenant_principal_id,
            retention_days=retention_days,
        )
        claims = bundle.get("grounded_claims")
        claim = next(
            (item for item in claims if isinstance(item, dict) and item.get("claim_id") == claim_id),
            None,
        ) if isinstance(claims, list) else None
        if claim is None or not claim.get("swap_test_pass"):
            raise HTTPException(status_code=409, detail="Consent requires a grounded claim in the stored bundle.")
        reviews = storage.list_meaning_reviews(run_id, tenant_principal_id=tenant_principal_id)
        review = next((item for item in reversed(reviews) if item.get("claim_id") == claim_id), None)
        if (
            review is None
            or review.get("decision") != "approve"
            or review.get("review_status") != "approved"
            or review.get("claims_allowed") is not True
            or review.get("parent_bundle_sha256") != bundle_sha256
        ):
            raise HTTPException(
                status_code=409,
                detail="Consent requires the latest stored Meaning Review to approve this claim and bundle.",
            )
        return bundle, str(review["receipt_sha256"])

    def require_tenant_owned_asset(
        digest: str,
        *,
        tenant_principal_id: str,
        retention_days: int | None = None,
    ) -> None:
        """Require tenant-owned asset metadata and a present CAS object for scoped callers."""
        if route_principal_registry is None:
            return
        record = asset_store.get(digest, tenant_principal_id=tenant_principal_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Input asset is not available to this tenant.")
        try:
            verified = cas_store.verify(digest, tenant_principal_id=tenant_principal_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Input asset failed content-address verification.") from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Input asset storage is unavailable.") from exc
        if not verified:
            raise HTTPException(status_code=404, detail="Input asset is not available to this tenant.")
        if retention_days is not None:
            try:
                registered_at = datetime.fromisoformat(record.registered_at.replace("Z", "+00:00"))
                if registered_at.tzinfo is None:
                    registered_at = registered_at.replace(tzinfo=UTC)
            except (AttributeError, TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=409,
                    detail="Source asset has no valid policy retention timestamp.",
                ) from exc
            now = datetime.now(UTC)
            if registered_at > now:
                raise HTTPException(
                    status_code=409,
                    detail="Source asset has an invalid future policy retention timestamp.",
                )
            if now > registered_at + timedelta(days=retention_days):
                raise HTTPException(
                    status_code=409,
                    detail="Source asset exceeded the consented learning retention interval.",
                )

    def require_calibration_evidence(
        contract: SpatialCoordinateContract | None,
        *,
        tenant_principal_id: str,
    ) -> None:
        """Require a registered, verified CAS object for v2 calibration provenance."""
        if contract is None or contract.contract_version != "fleet-spatial-v2":
            return
        digest = contract.calibration_evidence_sha256
        if digest is None:
            raise HTTPException(status_code=422, detail="Calibration evidence digest is required.")
        record = asset_store.get(digest, tenant_principal_id=tenant_principal_id)
        if record is None or record.media_type != "calibration" or not record.c2pa_verified:
            raise HTTPException(
                status_code=422,
                detail="Calibration evidence must be registered as calibration and C2PA verified.",
            )
        try:
            evidence_bytes = cas_store.get_bytes(
                digest, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail="Calibration evidence failed content-address verification.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail="Calibration evidence storage is unavailable.",
            ) from exc
        if evidence_bytes is None or sha256_bytes(evidence_bytes) != digest:
            raise HTTPException(
                status_code=422,
                detail="Calibration evidence bytes are missing or do not match their digest.",
            )

    def _persist_pipeline_result(
        product: str,
        result: dict[str, Any],
        *,
        tenant_principal_id: str,
        grounded_claims: list[dict[str, Any]] | None = None,
        scope_run_identity: bool = True,
    ) -> None:
        bundle = result["evidence_bundle"]
        if scope_run_identity:
            scope_evidence_bundle_to_tenant(bundle, tenant_principal_id)
        run_id = str(bundle["run_id"])
        result["run_id"] = run_id
        storage.save_run(
            run_id=run_id,
            product=product,
            worker_mode=resolved_mode,
            bundle=bundle,
            response_payload=result,
            grounded_claims=grounded_claims,
            tenant_principal_id=tenant_principal_id,
        )

    @application.get("/v1/health", response_model=HealthResponse)
    async def get_health() -> HealthResponse:
        inv6 = evaluate_invariant_6(
            worker_mode=resolved_mode,
            offline_ready=(resolved_mode in ("mock", "local")),
        )
        return HealthResponse(
            status="ok" if inv6.passed else "degraded",
            worker_mode=resolved_mode,
            storage_backend=storage.backend_name,
            version=API_VERSION,
            meaning_review_available=meaning_review_configuration()[1],
        )

    def require_gpu_control_plane() -> GpuControlPlane:
        if gpu_control_plane is None:
            raise HTTPException(
                status_code=503,
                detail="GPU job control is disabled until server identity, budget, and rate-card configuration is complete.",
            )
        return gpu_control_plane

    def gpu_authorization_header(
        credentials: HTTPAuthorizationCredentials | None,
    ) -> str | None:
        if credentials is None:
            return None
        return f"{credentials.scheme} {credentials.credentials}"

    def run_gpu_action(action: Callable[[], _GpuActionResult]) -> _GpuActionResult:
        try:
            return action()
        except PermissionError as exc:
            raise HTTPException(
                status_code=401,
                detail="GPU service credential is invalid or lacks the required capability.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        except GpuJobConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except GpuCostSettlementConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except GpuProviderKeyNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail="GPU job was not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/v1/internal/gpu/jobs", response_model=GpuJobReservation)
    def submit_gpu_job(
        request: GpuJobSubmissionRequest,
        idempotency_key: Annotated[
            str,
            Header(alias="Idempotency-Key", min_length=1, max_length=128),
        ],
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuJobReservation:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.submit(
                authorization=gpu_authorization_header(credentials),
                idempotency_key=idempotency_key,
                request=request,
            )
        )

    @application.get("/v1/internal/gpu/jobs", response_model=GpuJobPage)
    def list_gpu_jobs(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        cursor: Annotated[str | None, Query(max_length=512)] = None,
    ) -> GpuJobPage:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.list_jobs(
                authorization=gpu_authorization_header(credentials),
                limit=limit,
                cursor=cursor,
            )
        )

    @application.get("/v1/internal/gpu/telemetry", response_model=GpuJobTelemetry)
    def get_gpu_job_telemetry(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
        sample_limit: Annotated[int, Query(ge=1, le=100)] = 100,
    ) -> GpuJobTelemetry:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.telemetry(
                authorization=gpu_authorization_header(credentials),
                sample_limit=sample_limit,
            )
        )

    @application.get(
        "/v1/internal/gpu/jobs/{job_id}", response_model=GpuJobReservation
    )
    def get_gpu_job(
        job_id: uuid.UUID,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuJobReservation:
        control_plane = require_gpu_control_plane()
        reservation = run_gpu_action(
            lambda: control_plane.get(authorization=gpu_authorization_header(credentials), job_id=job_id)
        )
        if reservation is None:
            raise HTTPException(status_code=404, detail="GPU job was not found.")
        return reservation

    @application.get(
        "/v1/internal/gpu/jobs/{job_id}/events", response_model=tuple[GpuJobEvent, ...]
    )
    def list_gpu_job_events(
        job_id: uuid.UUID,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> tuple[GpuJobEvent, ...]:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.list_events(
                authorization=gpu_authorization_header(credentials),
                job_id=job_id,
            )
        )

    @application.delete(
        "/v1/internal/gpu/jobs/{job_id}", response_model=GpuJobReservation
    )
    def cancel_gpu_job(
        job_id: uuid.UUID,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuJobReservation:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.cancel(authorization=gpu_authorization_header(credentials), job_id=job_id)
        )

    @application.post(
        "/v1/internal/gpu/jobs/claim", response_model=GpuJobReservation | None
    )
    def claim_gpu_job(
        request: GpuLeaseClaimRequest,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuJobReservation | None:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.claim(
                authorization=gpu_authorization_header(credentials),
                lease_seconds=request.lease_seconds,
            )
        )

    @application.post(
        "/v1/internal/gpu/jobs/{job_id}/finish", response_model=GpuJobReservation
    )
    def finish_gpu_job_attempt(
        job_id: uuid.UUID,
        request: GpuAttemptFinishRequest,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuJobReservation:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.finish(
                authorization=gpu_authorization_header(credentials),
                job_id=job_id,
                lease_token=request.lease_token,
                succeeded=request.succeeded,
            )
        )

    @application.post(
        "/v1/internal/gpu/settlements",
        response_model=GpuCostSettlementRecord,
        status_code=status.HTTP_201_CREATED,
        responses={409: {"description": "A conflicting settlement already exists for this attempt."}},
    )
    def record_gpu_cost_settlement(
        receipt: GpuCostSettlementReceipt,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuCostSettlementRecord:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.record_cost_settlement(
                authorization=gpu_authorization_header(credentials),
                receipt=receipt,
            )
        )

    @application.post(
        "/v1/internal/gpu/jobs/{job_id}/lease/check",
        response_model=GpuLeaseCheckResponse,
    )
    def check_gpu_job_lease(
        job_id: uuid.UUID,
        request: GpuLeaseCheckRequest,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(GPU_BEARER_SCHEME)
        ],
    ) -> GpuLeaseCheckResponse:
        control_plane = require_gpu_control_plane()
        return run_gpu_action(
            lambda: control_plane.lease_is_active(
                authorization=gpu_authorization_header(credentials),
                job_id=job_id,
                lease_token=request.lease_token,
            )
        )

    @application.post(
        "/v1/assets",
        response_model=AssetRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def register_asset(
        request: AssetCreateRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> AssetRecord:
        if route_principal_registry is not None:
            raise HTTPException(
                status_code=409,
                detail="Scoped principals must upload asset bytes; metadata-only registration cannot prove tenant ownership in the shared CAS.",
            )
        return asset_store.register(request, tenant_principal_id=tenant_principal_id)

    @application.post(
        "/v1/assets/upload",
        response_model=AssetRecord,
        status_code=status.HTTP_201_CREATED,
        responses={
            400: {"description": "Empty upload or ambiguous/invalid request framing."},
            413: {"description": "File or multipart request exceeds the configured size limit."},
        },
    )
    async def upload_asset(
        file: Annotated[UploadFile, File()],
        tenant_principal_id: str = Depends(get_authenticated_tenant),
        media_type: Annotated[MediaType, Form()] = "image",
        c2pa_verified: Annotated[bool, Form()] = True,
    ) -> AssetRecord:
        if file.size is not None and file.size > MAX_ASSET_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Uploaded file exceeds the 128 MiB limit.",
            )
        raw_bytes = await file.read(MAX_ASSET_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_ASSET_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Uploaded file exceeds the 128 MiB limit.",
            )
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        return asset_store.upload_bytes(
            raw_bytes,
            tenant_principal_id=tenant_principal_id,
            media_type=media_type,
            filename=file.filename,
            content_type=file.content_type,
            c2pa_verified=c2pa_verified,
        )

    @application.get("/v1/runs", response_model=RunsListResponse)
    async def list_runs(
        product: Annotated[ProductName | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> RunsListResponse:
        runs, total = storage.list_runs(product=product, limit=limit, offset=offset, tenant_principal_id=tenant_principal_id)
        return RunsListResponse(runs=[RunSummary.model_validate(run) for run in runs], total=total)

    @application.get(
        "/v1/runs/{run_id}",
        response_model=RunDetail,
        response_model_exclude_unset=True,
    )
    async def get_run_detail(
        run_id: str, tenant_principal_id: str = Depends(get_authenticated_tenant)
    ) -> RunDetail:
        try:
            record = storage.get_run(run_id, tenant_principal_id=tenant_principal_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Stored run evidence or review receipt failed integrity verification.",
            ) from exc
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run {run_id!r} not found.",
            )
        bundle = record.get("evidence_bundle")
        if not isinstance(bundle, dict) or not _verify_stored_bundle_lineage(bundle, storage, tenant_principal_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Stored Evidence Bundle or its parent lineage failed verification.",
            )
        return RunDetail.model_validate(record)

    @application.post(
        "/v1/runs/{run_id}/meaning-review",
        response_model=MeaningReviewResponse,
    )
    async def create_meaning_review(
        run_id: str,
        request: MeaningReviewRequest,
        authorization: Annotated[str | None, Header()] = None,
        reviewer_authorization: Annotated[
            str | None, Header(alias="X-Meaning-Review-Credential")
        ] = None,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=12, max_length=128)
        ] = None,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> MeaningReviewResponse:
        configured_credentials, configured = meaning_review_configuration()
        if not configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Meaning Review is unavailable until reviewer credentials are configured.",
            )
        supplied_authorization = (
            reviewer_authorization if route_principal_registry is not None else authorization
        )
        auth_scheme, _, supplied_token = (supplied_authorization or "").partition(" ")
        if auth_scheme.lower() != "bearer":
            supplied_token = ""
        reviewer_id: str | None = None
        for configured_token, configured_id in configured_credentials:
            if secrets.compare_digest(supplied_token, configured_token):
                reviewer_id = configured_id
        if reviewer_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid reviewer credentials are required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if idempotency_key is None:
            raise HTTPException(status_code=400, detail="Idempotency-Key header is required.")
        idempotency_key = idempotency_key.strip()
        if len(idempotency_key) < 12:
            raise HTTPException(
                status_code=400,
                detail="Idempotency-Key must contain at least 12 non-space characters.",
            )

        record = storage.get_run(run_id, tenant_principal_id=tenant_principal_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
        bundle = record.get("evidence_bundle")
        if record.get("product") != "verify" or not isinstance(bundle, dict):
            raise HTTPException(status_code=409, detail="Meaning Review requires a Verify run.")
        valid_bundle, errors = verify_evidence_bundle(bundle)
        if not valid_bundle:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Stored Evidence Bundle failed digest verification.",
                    "errors": errors,
                },
            )
        if request.bundle_sha256 != record.get("bundle_sha256"):
            raise HTTPException(
                status_code=409, detail="Review parent digest does not match this run."
            )

        claim = next(
            (
                item
                for item in bundle.get("grounded_claims", [])
                if item.get("claim_id") == request.claim_id
            ),
            None,
        )
        if claim is None:
            raise HTTPException(status_code=404, detail="Claim is not present in this Verify run.")
        lineage_clear = True
        parent_digest = bundle.get("parent_bundle_sha256")
        visited_digests = {str(bundle["bundle_sha256"])}
        while parent_digest is not None:
            if len(visited_digests) >= 32:
                lineage_clear = False
                break
            parent_digest = str(parent_digest)
            if parent_digest in visited_digests:
                lineage_clear = False
                break
            visited_digests.add(parent_digest)
            parent_bundle = storage.get_evidence_bundle(parent_digest, tenant_principal_id=tenant_principal_id)
            if (
                parent_bundle is None
                or parent_bundle.get("bundle_sha256") != parent_digest
                or not verify_evidence_bundle(parent_bundle)[0]
            ):
                lineage_clear = False
                break
            if parent_bundle.get("gate_status") != "PASS" or not parent_bundle.get("c2pa_verified"):
                lineage_clear = False
            parent_digest = parent_bundle.get("parent_bundle_sha256")

        can_approve = (
            record.get("gate_status") == "PASS"
            and bundle.get("gate_status") == "PASS"
            and bundle.get("claims_allowed") is False
            and bool(bundle.get("c2pa_verified"))
            and bool(claim.get("swap_test_pass"))
            and lineage_clear
        )
        if request.decision == "approve" and not can_approve:
            raise HTTPException(
                status_code=409,
                detail="A claim can be approved only when grounding, provenance, and every upstream gate pass.",
            )

        review_status = {
            "approve": "approved",
            "revise": "draft_awaiting_meaning_review",
            "reject": "rejected",
        }[request.decision]
        receipt: dict[str, Any] = {
            "schema_version": "meaning-review-v1",
            "review_id": f"mrv-{uuid.uuid4().hex}",
            "run_id": run_id,
            "claim_id": request.claim_id,
            "parent_bundle_sha256": request.bundle_sha256,
            "reviewer_id": reviewer_id,
            "decision": request.decision,
            "review_status": review_status,
            "claims_allowed": request.decision == "approve" and can_approve,
            "rationale": request.rationale,
            "idempotency_key": idempotency_key,
            "created_at": datetime.now(UTC).isoformat(),
        }
        receipt["receipt_sha256"] = compute_params_hash(receipt)
        try:
            stored_receipt, replayed = storage.save_meaning_review(
                receipt,
                idempotency_key=idempotency_key,
                tenant_principal_id=tenant_principal_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return MeaningReviewResponse(
            review_receipt=MeaningReviewReceipt.model_validate(stored_receipt),
            idempotent_replay=replayed,
        )

    @application.post("/v1/learning/consents")
    async def grant_learning_consent(
        request: LearningConsentGrantRequest,
        http_request: Request,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=12, max_length=128)
        ] = None,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        actor_principal_id = require_learning_controller(http_request, tenant_principal_id)
        if idempotency_key is None or idempotency_key.strip() != idempotency_key:
            raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required.")
        event_id = consent_event_id(tenant_principal_id, request.consent_id, idempotency_key)
        history = load_learning_consent_history(
            request.consent_id, tenant_principal_id=tenant_principal_id
        )
        if history:
            replay = next((item for item in history if item.get("event_id") == event_id), None)
            replay_request = {
                "event_type": "grant",
                "tenant_principal_id": tenant_principal_id,
                "bundle_sha256": request.bundle_sha256,
                "claim_id": request.claim_id,
                "use_scope": request.use_scope,
                "purpose": request.purpose,
                "policy_revision": request.policy_revision,
                "actor_principal_id": actor_principal_id,
            }
            if replay is not None and all(
                replay.get(key) == value for key, value in replay_request.items()
            ):
                return {"event": replay, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail="Consent ID already has a different event history.")

        _bundle, review_sha256 = approved_consent_lineage(
            request.bundle_sha256, request.claim_id, tenant_principal_id=tenant_principal_id
        )
        expected_grant = {
            "event_type": "grant",
            "tenant_principal_id": tenant_principal_id,
            "bundle_sha256": request.bundle_sha256,
            "claim_id": request.claim_id,
            "review_receipt_sha256": review_sha256,
            "use_scope": request.use_scope,
            "purpose": request.purpose,
            "policy_revision": request.policy_revision,
            "actor_principal_id": actor_principal_id,
        }
        event: dict[str, Any] = {
            "schema_version": "learning-consent-event.v1",
            "consent_id": request.consent_id,
            "event_id": event_id,
            "event_index": 1,
            "event_type": "grant",
            "tenant_principal_id": tenant_principal_id,
            "bundle_sha256": request.bundle_sha256,
            "claim_id": request.claim_id,
            "review_receipt_sha256": review_sha256,
            "use_scope": request.use_scope,
            "purpose": request.purpose,
            "policy_revision": request.policy_revision,
            "actor_principal_id": actor_principal_id,
            "occurred_at": datetime.now(UTC).isoformat(),
            "previous_event_sha256": None,
            "event_sha256": "0" * 64,
        }
        event["event_sha256"] = learning_consent_event_sha256(event)
        try:
            stored_event, replayed = storage.append_learning_consent_event(
                event, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            concurrent_history = load_learning_consent_history(
                request.consent_id, tenant_principal_id=tenant_principal_id
            )
            concurrent_replay = next(
                (item for item in concurrent_history if item.get("event_id") == event_id), None
            )
            if concurrent_replay is not None and all(
                concurrent_replay.get(key) == value for key, value in expected_grant.items()
            ):
                return {"event": concurrent_replay, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"event": stored_event, "idempotent_replay": replayed}

    @application.get("/v1/learning/consents/{consent_id}")
    @application.get("/v2/learning/consents/{consent_id}")
    async def get_learning_consent(
        consent_id: str,
        http_request: Request,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_learning_controller(http_request, tenant_principal_id)
        history = load_learning_consent_history(
            consent_id, tenant_principal_id=tenant_principal_id
        )
        if not history:
            raise HTTPException(status_code=404, detail="Consent history was not found.")
        return {
            "consent_id": consent_id,
            "active": learning_consent_history_state(history) is True,
            "events": history,
        }

    @application.post("/v2/learning/consents")
    async def grant_learning_consent_v2(
        request: LearningConsentGrantV2Request,
        http_request: Request,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=12, max_length=128)
        ] = None,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        """Record a policy-bound grant without changing the immutable v1 contract."""
        actor_principal_id = require_learning_controller(http_request, tenant_principal_id)
        if idempotency_key is None or idempotency_key.strip() != idempotency_key:
            raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required.")
        policy: dict[str, Any] = {
            "schema_version": "learning-data-handling-policy.v1",
            "tenant_principal_id": tenant_principal_id,
            "controller_principal_id": actor_principal_id,
            "policy_revision": request.policy_revision,
            **request.data_handling_policy.model_dump(mode="json"),
            "policy_sha256": "0" * 64,
        }
        policy["policy_sha256"] = learning_data_handling_policy_sha256(policy)
        event_id = consent_event_id(tenant_principal_id, request.consent_id, idempotency_key)
        expected_grant = {
            "schema_version": "learning-consent-event.v2",
            "event_type": "grant",
            "tenant_principal_id": tenant_principal_id,
            "bundle_sha256": request.bundle_sha256,
            "claim_id": request.claim_id,
            "use_scope": request.use_scope,
            "purpose": request.purpose,
            "policy_revision": request.policy_revision,
            "data_handling_policy": policy,
            "actor_principal_id": actor_principal_id,
        }
        history = load_learning_consent_history(
            request.consent_id, tenant_principal_id=tenant_principal_id
        )
        if history:
            replay = next((item for item in history if item.get("event_id") == event_id), None)
            if replay is not None and all(
                replay.get(key) == value for key, value in expected_grant.items()
            ):
                try:
                    storage.register_learning_data_handling_policy(
                        policy, tenant_principal_id=tenant_principal_id
                    )
                except ValueError as exc:
                    raise HTTPException(status_code=409, detail=str(exc)) from exc
                return {"event": replay, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail="Consent ID already has a different event history.")

        _bundle, review_sha256 = approved_consent_lineage(
            request.bundle_sha256,
            request.claim_id,
            tenant_principal_id=tenant_principal_id,
            retention_days=request.data_handling_policy.retention_days,
        )
        source_digest = _bundle.get("input_sha256")
        source_record = (
            asset_store.get(str(source_digest), tenant_principal_id=tenant_principal_id)
            if isinstance(source_digest, str)
            else None
        )
        category_by_media_type = {
            "image": "source_image",
            "video": "source_video",
            "multi_view": "multi_view_capture",
            "event_stream": "event_stream",
            "medical_wsi": "medical_wsi",
            "sar": "sar_capture",
            "calibration": "calibration_evidence",
        }
        required_categories = {
            "grounded_claim",
            category_by_media_type.get(source_record.media_type if source_record else ""),
        }
        if None in required_categories or not required_categories.issubset(
            set(policy["source_categories"])
        ):
            raise HTTPException(
                status_code=422,
                detail="Data handling policy does not cover the source media and grounded claim.",
            )
        try:
            storage.register_learning_data_handling_policy(
                policy, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        event: dict[str, Any] = {
            "schema_version": "learning-consent-event.v2",
            "consent_id": request.consent_id,
            "event_id": event_id,
            "event_index": 1,
            "event_type": "grant",
            "tenant_principal_id": tenant_principal_id,
            "bundle_sha256": request.bundle_sha256,
            "claim_id": request.claim_id,
            "review_receipt_sha256": review_sha256,
            "use_scope": request.use_scope,
            "purpose": request.purpose,
            "policy_revision": request.policy_revision,
            "data_handling_policy": policy,
            "actor_principal_id": actor_principal_id,
            "occurred_at": datetime.now(UTC).isoformat(),
            "previous_event_sha256": None,
            "event_sha256": "0" * 64,
        }
        event["event_sha256"] = learning_consent_event_sha256(event)
        try:
            stored_event, replayed = storage.append_learning_consent_event(
                event, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            concurrent_history = load_learning_consent_history(
                request.consent_id, tenant_principal_id=tenant_principal_id
            )
            concurrent_replay = next(
                (item for item in concurrent_history if item.get("event_id") == event_id), None
            )
            if concurrent_replay is not None and all(
                concurrent_replay.get(key) == value for key, value in expected_grant.items()
            ):
                return {"event": concurrent_replay, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"event": stored_event, "idempotent_replay": replayed}

    @application.post("/v1/learning/consents/{consent_id}/revoke")
    @application.post("/v2/learning/consents/{consent_id}/revoke")
    async def revoke_learning_consent(
        consent_id: str,
        http_request: Request,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=12, max_length=128)
        ] = None,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        actor_principal_id = require_learning_controller(http_request, tenant_principal_id)
        if idempotency_key is None or idempotency_key.strip() != idempotency_key:
            raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required.")
        history = load_learning_consent_history(
            consent_id, tenant_principal_id=tenant_principal_id
        )
        if not history:
            raise HTTPException(status_code=404, detail="Consent history was not found.")
        event_id = consent_event_id(tenant_principal_id, consent_id, idempotency_key)
        if learning_consent_history_state(history) is False:
            previous = history[-1]
            if (
                previous.get("event_id") == event_id
                and previous.get("event_type") == "revoke"
                and previous.get("actor_principal_id") == actor_principal_id
            ):
                return {"event": previous, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail="Consent is already revoked.")
        if learning_consent_history_state(history) is not True:
            raise HTTPException(status_code=409, detail="Consent history is invalid or inactive.")
        previous = history[-1]
        event: dict[str, Any] = {
            **{
                key: value
                for key, value in previous.items()
                if key not in {"event_id", "event_index", "event_type", "occurred_at", "previous_event_sha256", "event_sha256", "actor_principal_id"}
            },
            "event_id": event_id,
            "event_index": len(history) + 1,
            "event_type": "revoke",
            "actor_principal_id": actor_principal_id,
            "occurred_at": datetime.now(UTC).isoformat(),
            "previous_event_sha256": previous["event_sha256"],
            "event_sha256": "0" * 64,
        }
        event["event_sha256"] = learning_consent_event_sha256(event)
        try:
            stored_event, replayed = storage.append_learning_consent_event(
                event, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            concurrent_history = load_learning_consent_history(
                consent_id, tenant_principal_id=tenant_principal_id
            )
            concurrent_replay = next(
                (item for item in concurrent_history if item.get("event_id") == event_id), None
            )
            if (
                concurrent_replay is not None
                and concurrent_replay.get("event_type") == "revoke"
                and concurrent_replay.get("actor_principal_id") == actor_principal_id
                and concurrent_replay.get("previous_event_sha256") == previous.get("event_sha256")
            ):
                return {"event": concurrent_replay, "idempotent_replay": True}
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"event": stored_event, "idempotent_replay": replayed}

    @application.post("/v2/learning/datasets/{dataset_id}/revisions")
    async def admit_learning_dataset_revision(
        dataset_id: str,
        request: LearningDatasetAdmissionRequest,
        http_request: Request,
        idempotency_key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=12, max_length=128)
        ] = None,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        actor_principal_id = require_learning_controller(
            http_request, tenant_principal_id, "learning:dataset:admit"
        )
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", dataset_id):
            raise HTTPException(status_code=422, detail="Invalid dataset identifier.")
        if idempotency_key is None or idempotency_key.strip() != idempotency_key:
            raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required.")
        history = load_learning_dataset_history(dataset_id, tenant_principal_id=tenant_principal_id)
        seed = f"{tenant_principal_id}:{dataset_id}:{idempotency_key}".encode()
        revision_id = f"ldr-{hashlib.sha256(seed).hexdigest()[:32]}"
        previous = next((item for item in history if item.get("revision_id") == revision_id), None)
        if previous is not None:
            if previous.get("source", {}).get("consent_id") != request.consent_id:
                raise HTTPException(status_code=409, detail="Idempotency key was used for another consent.")
            return {"revision": previous, "idempotent_replay": True}
        if history and history[0].get("schema_version") != "learning-dataset-revision.v2":
            raise HTTPException(
                status_code=409,
                detail="Policy-bound v2 consent requires a new v2 dataset revision chain.",
            )

        consent_history = load_learning_consent_history(
            request.consent_id, tenant_principal_id=tenant_principal_id
        )
        if learning_consent_history_state(consent_history) is not True:
            raise HTTPException(status_code=409, detail="Dataset admission requires active learning consent.")
        grant = consent_history[0]
        if grant.get("schema_version") != "learning-consent-event.v2":
            raise HTTPException(
                status_code=409,
                detail="New dataset revisions require a policy-bound v2 consent grant.",
            )
        _bundle, current_review_sha256 = approved_consent_lineage(
            str(grant["bundle_sha256"]), str(grant["claim_id"]),
            tenant_principal_id=tenant_principal_id,
            retention_days=int(grant["data_handling_policy"]["retention_days"]),
        )
        if current_review_sha256 != grant.get("review_receipt_sha256"):
            raise HTTPException(status_code=409, detail="Consent review lineage is no longer current.")
        manifest: dict[str, Any] = {
            "schema_version": "learning-dataset-revision.v2",
            "dataset_id": dataset_id,
            "revision": len(history) + 1,
            "revision_id": revision_id,
            "tenant_principal_id": tenant_principal_id,
            "admitted_by_principal_id": actor_principal_id,
            "use_scope": grant["use_scope"],
            "policy_revision": grant["policy_revision"],
            "example_count": 1,
            "source": {
                "consent_id": request.consent_id,
                "consent_event_sha256": grant["event_sha256"],
                "bundle_sha256": grant["bundle_sha256"],
                "claim_id": grant["claim_id"],
                "review_receipt_sha256": grant["review_receipt_sha256"],
                "data_policy_sha256": grant["data_handling_policy"]["policy_sha256"],
            },
            "parent_revision_sha256": history[-1]["manifest_sha256"] if history else None,
            "created_at": datetime.now(UTC).isoformat(),
            "manifest_sha256": "0" * 64,
        }
        manifest["manifest_sha256"] = learning_dataset_revision_sha256(manifest)
        try:
            stored, replayed = storage.append_learning_dataset_revision(
                manifest, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"revision": stored, "idempotent_replay": replayed}

    def active_learning_evaluation_runner_keys() -> dict[str, dict[str, Any]]:
        raw_keys = os.getenv("SIGHTLINE_LEARNING_EVALUATION_RUNNER_KEYS_JSON", "")
        if not raw_keys:
            return {}
        try:
            decoded = json.loads(raw_keys)
        except json.JSONDecodeError:
            return {}
        if not isinstance(decoded, dict):
            return {}
        keys: dict[str, dict[str, Any]] = {}
        for key_id, entry in decoded.items():
            allowed_suites = entry.get("allowed_suite_revisions") if isinstance(entry, dict) else None
            if (
                isinstance(key_id, str)
                and key_id
                and isinstance(entry, dict)
                and isinstance(entry.get("runner_id"), str)
                and entry.get("runner_id")
                and isinstance(entry.get("public_key_base64"), str)
                and isinstance(entry.get("runner_image_sha256"), str)
                and re.fullmatch(r"[a-f0-9]{64}", entry["runner_image_sha256"])
                and isinstance(allowed_suites, list)
                and 1 <= len(allowed_suites) <= 64
                and all(isinstance(suite, str) and suite for suite in allowed_suites)
                and len(set(allowed_suites)) == len(allowed_suites)
                and set(entry)
                == {
                    "runner_id",
                    "public_key_base64",
                    "runner_image_sha256",
                    "allowed_suite_revisions",
                }
            ):
                keys[key_id] = {
                    "runner_id": entry["runner_id"],
                    "public_key_base64": entry["public_key_base64"],
                    "runner_image_sha256": entry["runner_image_sha256"],
                    "allowed_suite_revisions": allowed_suites,
                }
        return keys

    def persist_learning_evaluation_result(
        result: dict[str, Any], *, tenant_principal_id: str
    ) -> dict[str, Any]:
        result["result_sha256"] = learning_evaluation_result_sha256(result)
        if not verify_learning_evaluation_result(result):
            raise HTTPException(status_code=422, detail="Evaluation receipt failed contract verification.")

        existing = storage.get_learning_evaluation_result(
            result["evaluation_id"], tenant_principal_id=tenant_principal_id
        )
        if existing is not None:
            if existing != result:
                raise HTTPException(status_code=409, detail="Evaluation ID was reused with different content.")
            return {"evaluation": existing, "idempotent_replay": True}

        history = load_learning_dataset_history(
            result["dataset_id"], tenant_principal_id=tenant_principal_id
        )
        if not any(item.get("manifest_sha256") == result["dataset_revision_sha256"] for item in history):
            raise HTTPException(status_code=409, detail="Evaluation dataset revision is not in the tenant's dataset history.")
        consent_histories: dict[str, list[dict[str, Any]]] = {}
        current_reviews: dict[str, str] = {}
        for manifest in history:
            source = manifest["source"]
            consent_id = str(source["consent_id"])
            if consent_id in consent_histories:
                continue
            consent_history = load_learning_consent_history(
                consent_id, tenant_principal_id=tenant_principal_id
            )
            if not consent_history:
                raise HTTPException(status_code=409, detail="Dataset source consent history is missing.")
            grant = consent_history[0]
            if (
                grant.get("schema_version") != "learning-consent-event.v2"
                or not isinstance(grant.get("data_handling_policy"), dict)
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Evaluation requires a policy-bound v2 consent for every dataset source.",
                )
            _bundle, current_review_sha256 = approved_consent_lineage(
                str(grant["bundle_sha256"]), str(grant["claim_id"]),
                tenant_principal_id=tenant_principal_id,
                retention_days=int(grant["data_handling_policy"]["retention_days"]),
            )
            consent_histories[consent_id] = consent_history
            current_reviews[consent_id] = current_review_sha256
        if not verify_learning_dataset_evaluation_eligibility(
            history,
            consent_histories,
            current_reviews,
            tenant_principal_id=tenant_principal_id,
        ):
            raise HTTPException(status_code=409, detail="Dataset is not eligible for evaluation under current consent and review state.")
        try:
            stored, replayed = storage.append_learning_evaluation_result(
                result, tenant_principal_id=tenant_principal_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"evaluation": stored, "idempotent_replay": replayed}

    @application.post("/v1/learning/evaluations")
    async def record_learning_evaluation(
        request: LearningEvaluationSubmission,
        http_request: Request,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        actor_principal_id = require_learning_controller(
            http_request, tenant_principal_id, "learning:evaluation:record"
        )
        result: dict[str, Any] = {
            "schema_version": "learning-evaluation-result.v1",
            **request.model_dump(mode="json"),
            "tenant_principal_id": tenant_principal_id,
            "recorded_by_principal_id": actor_principal_id,
            "result_sha256": "0" * 64,
        }
        return persist_learning_evaluation_result(
            result, tenant_principal_id=tenant_principal_id
        )

    @application.post("/v2/learning/evaluations")
    async def record_attested_learning_evaluation(
        request: LearningEvaluationSubmissionV2,
        http_request: Request,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        actor_principal_id = require_learning_controller(
            http_request, tenant_principal_id, "learning:evaluation:record"
        )
        trusted_keys = active_learning_evaluation_runner_keys()
        if not trusted_keys:
            raise HTTPException(
                status_code=503,
                detail="No learning evaluation runner trust keys are configured.",
            )
        submission = request.model_dump(mode="json")
        if not verify_trusted_learning_evaluation_runner(
            submission, trusted_keys, tenant_principal_id=tenant_principal_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Learning evaluation runner attestation is invalid or untrusted.",
            )
        result: dict[str, Any] = {
            "schema_version": "learning-evaluation-result.v2",
            **submission,
            "tenant_principal_id": tenant_principal_id,
            "recorded_by_principal_id": actor_principal_id,
            "result_sha256": "0" * 64,
        }
        return persist_learning_evaluation_result(
            result, tenant_principal_id=tenant_principal_id
        )

    @application.get("/v1/learning/evaluations/{evaluation_id}")
    @application.get("/v2/learning/evaluations/{evaluation_id}")
    async def get_learning_evaluation(
        evaluation_id: str,
        http_request: Request,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_learning_controller(http_request, tenant_principal_id, "learning:evaluation:read")
        result = storage.get_learning_evaluation_result(
            evaluation_id, tenant_principal_id=tenant_principal_id
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Learning evaluation was not found.")
        return {"evaluation": result}

    @application.get("/v1/learning/datasets/{dataset_id}/revisions")
    @application.get("/v2/learning/datasets/{dataset_id}/revisions")
    async def get_learning_dataset_revisions(
        dataset_id: str,
        http_request: Request,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_learning_controller(http_request, tenant_principal_id, "learning:dataset:read")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", dataset_id):
            raise HTTPException(status_code=422, detail="Invalid dataset identifier.")
        return {
            "dataset_id": dataset_id,
            "revisions": load_learning_dataset_history(
                dataset_id, tenant_principal_id=tenant_principal_id
            ),
        }

    @application.post("/v1/spatial/reconstruct")
    async def spatial_reconstruct(
        request: SpatialReconstructRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        require_calibration_evidence(
            request.spatial_contract,
            tenant_principal_id=tenant_principal_id,
        )
        result = spatial_pipeline.run(request)
        _persist_pipeline_result("spatial", result, tenant_principal_id=tenant_principal_id)
        return result

    @application.post("/v1/spatial/derive-pixel-grid")
    async def spatial_derive_pixel_grid(
        request: SpatialPixelGridDeriveRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        if route_principal_registry is None:
            if not configured_image_adapter_token:
                raise HTTPException(
                    status_code=503,
                    detail="Spatial image derivation is unavailable until service credentials are configured.",
                )
            auth_scheme, _, supplied_token = (authorization or "").partition(" ")
            credential_valid = False
            for configured_token in (configured_image_adapter_token, *image_adapter_previous_tokens):
                credential_valid = secrets.compare_digest(supplied_token, configured_token) or credential_valid
            if auth_scheme.lower() != "bearer" or not credential_valid:
                raise HTTPException(
                    status_code=401,
                    detail="Valid image-adapter service credentials are required.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        source_record = asset_store.get(
            request.source_asset_sha256,
            tenant_principal_id=tenant_principal_id,
        )
        if source_record is None:
            raise HTTPException(status_code=404, detail="Source image is not registered.")
        if source_record.media_type != "image" or not source_record.c2pa_verified:
            raise HTTPException(
                status_code=422,
                detail="Pixel-grid derivation requires a C2PA-verified registered image.",
            )
        try:
            source_bytes = cas_store.get_bytes(
                request.source_asset_sha256, tenant_principal_id=tenant_principal_id
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Source image storage is unavailable.") from exc
        if source_bytes is None:
            raise HTTPException(status_code=404, detail="Source image bytes are missing from CAS.")
        if sha256_bytes(source_bytes) != request.source_asset_sha256:
            raise HTTPException(status_code=503, detail="Source image CAS digest verification failed.")
        try:
            derived = derive_pixel_grid(
                source_bytes,
                crop_xyxy=request.crop_xyxy,
                resized_pixel_dimensions=request.resized_pixel_dimensions,
                clockwise_quarter_turns=request.clockwise_quarter_turns,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        derived_record = asset_store.upload_bytes(
            derived.image_bytes,
            tenant_principal_id=tenant_principal_id,
            media_type="image",
            filename=f"{request.source_asset_sha256[:12]}-grid.png",
            content_type="image/png",
            c2pa_verified=False,
        )
        transform_sha256 = hashlib.sha256(struct.pack("<9d", *derived.grid_to_capture_matrix)).hexdigest()
        provenance = PixelGridProvenance(
            grid_asset_sha256=derived_record.payload_sha256,
            grid_pixel_dimensions=list(derived.grid_pixel_dimensions),
            grid_to_capture_pixel=PixelGridTransformToCapture(
                encoding="3x3-row-major-f64-le",
                matrix=derived.grid_to_capture_matrix,
                sha256=transform_sha256,
                direction="grid_to_capture_pixel",
            ),
        )
        return {
            "source_asset_sha256": request.source_asset_sha256,
            "source_pixel_dimensions": list(derived.capture_pixel_dimensions),
            "derived_asset": derived_record.model_dump(mode="json"),
            "pixel_grid_provenance": provenance.model_dump(mode="json"),
            "operations": {
                "crop_xyxy": request.crop_xyxy,
                "resized_pixel_dimensions": request.resized_pixel_dimensions,
                "clockwise_quarter_turns": request.clockwise_quarter_turns,
                "resampling": "lanczos",
                "encoding": "png-rgb",
            },
        }

    @application.post("/v1/studio/generate")
    async def studio_generate(
        request: StudioGenerateRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        result = studio_pipeline.run(request)
        _persist_pipeline_result("studio", result, tenant_principal_id=tenant_principal_id)
        return result

    @application.post("/v1/verify/query")
    async def verify_query(
        request: VerifyQueryRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> StreamingResponse:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        require_calibration_evidence(
            request.spatial_contract,
            tenant_principal_id=tenant_principal_id,
        )
        result = verify_pipeline.run(request)
        _persist_pipeline_result(
            "verify",
            result,
            grounded_claims=result["grounded_claims"],
            tenant_principal_id=tenant_principal_id,
        )

        async def _event_stream() -> AsyncIterator[str]:
            for claim in result["grounded_claims"]:
                yield _format_sse("claim", claim)
            yield _format_sse("bundle", result["evidence_bundle"])

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @application.post("/v1/edge/tta-heartbeat")
    async def edge_tta_heartbeat(
        request: EdgeTtaHeartbeatRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        result = edge_pipeline.run(request)
        _persist_pipeline_result("edge", result, tenant_principal_id=tenant_principal_id)
        return result

    @application.post("/v1/shield/inspect")
    async def shield_inspect(
        request: ShieldInspectRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        result = shield_pipeline.run(request)
        _persist_pipeline_result("shield", result, tenant_principal_id=tenant_principal_id)
        return result

    @application.post("/v1/atlas/analyze")
    @application.post("/v1/atlas/analyze-change")
    async def atlas_analyze(
        request: AtlasAnalyzeRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.baseline_asset_sha256, tenant_principal_id=tenant_principal_id)
        require_tenant_owned_asset(request.target_asset_sha256, tenant_principal_id=tenant_principal_id)
        result = atlas_pipeline.run(request)
        _persist_pipeline_result("atlas", result, tenant_principal_id=tenant_principal_id)
        return result

    @application.post("/v1/flywheel/chain")
    async def flywheel_chain(
        request: FlywheelChainRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        require_calibration_evidence(
            request.spatial_contract,
            tenant_principal_id=tenant_principal_id,
        )
        return flywheel_orchestrator.run_chain(request, tenant_principal_id=tenant_principal_id)

    @application.post("/v1/flywheel/graphics-chain")
    async def graphics_flywheel_chain(
        request: FlywheelChainRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        """Run Spatial → Lumen geometry/physics/relighting → Reflex with verified lineage."""
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        require_calibration_evidence(
            request.spatial_contract,
            tenant_principal_id=tenant_principal_id,
        )
        with pipeline_stage_span("spatial"):
            spatial = spatial_pipeline.run(
                SpatialReconstructRequest(
                    asset_sha256=request.asset_sha256,
                    view_count=request.view_count,
                    enable_sam2_segments=True,
                    spatial_contract=request.spatial_contract,
                )
            )
            set_pipeline_gate_outcome(str(spatial["evidence_bundle"]["gate_status"]))
        spatial_bundle = spatial["evidence_bundle"]
        _persist_pipeline_result("spatial", spatial, tenant_principal_id=tenant_principal_id)
        if spatial_bundle["gate_status"] != "PASS":
            raise HTTPException(status_code=409, detail="Sightline Spatial gate blocked the graphics handoff.")
        if (
            request.spatial_contract is None
            or request.spatial_contract.contract_version != "fleet-spatial-v2"
        ):
            raise HTTPException(
                status_code=409,
                detail="fleet-spatial-v2 calibration and pixel-grid provenance is required for action-grade graphics handoff.",
            )

        if not lumen_interop_token:
            raise HTTPException(status_code=503, detail="Lumen interop token is not configured.")
        idempotency_key = "fleet-" + compute_params_hash(
            {
                "source_bundle_sha256": spatial_bundle["bundle_sha256"],
                "views": request.view_count,
                "shader_spp": 64,
            }
        )
        try:
            lumen_headers = {
                "Authorization": f"Bearer {lumen_interop_token}",
                "Idempotency-Key": idempotency_key,
            }
            with pipeline_stage_span("lumen"):
                # Inject while the handoff span is current so Lumen's server span is
                # causally parented to this cross-service stage.
                inject_current_trace_context(lumen_headers)
                async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                    lumen_response = await client.post(
                        f"{lumen_graphics_api_url}/v1/interop/sightline-graphics-chain",
                        json={"sightline_bundle": spatial_bundle, "views": request.view_count},
                        headers=lumen_headers,
                    )
                    lumen_response.raise_for_status()
                    lumen_chain = lumen_response.json()
                lumen_gate = str(lumen_chain.get("gate_status", "GATED_BLOCKED"))
                if lumen_gate != "PASS":
                    # Sightline fails closed on every Lumen gate breach; report the
                    # resulting operator-visible outcome on the handoff span.
                    lumen_gate = "SAFE_HOLD"
                set_pipeline_gate_outcome(lumen_gate)
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Lumen graphics handoff failed.") from exc

        lumen_steps = lumen_chain.get("steps", [])
        if len(lumen_steps) != 5 or lumen_chain.get("source_bundle_sha256") != spatial_bundle["bundle_sha256"]:
            raise HTTPException(status_code=502, detail="Lumen returned an incomplete or mismatched lineage.")
        for step in lumen_steps:
            bundle = step["evidence_bundle"]
            _persist_pipeline_result(
                str(step["product"]),
                {"evidence_bundle": bundle, **step},
                tenant_principal_id=tenant_principal_id,
                scope_run_identity=False,
            )

        last_lumen_bundle = lumen_steps[-1]["evidence_bundle"]
        controller = ReflexController(reflex_orchestrator, asset_sha256=request.asset_sha256)
        if request.inject_reflex_fault is not None:
            controller.inject_fault(request.inject_reflex_fault)
        lumen_blocked = any(step["gate_status"] != "PASS" for step in lumen_steps)
        if lumen_blocked:
            controller.trigger_safe_hold("upstream_lumen_gate_blocked")
        with pipeline_stage_span("reflex"):
            for _ in range(3):
                controller.next_frame()
            reflex_bundle = controller.build_session_evidence_bundle(
                parent_bundle_sha256=last_lumen_bundle["bundle_sha256"]
            )
            set_pipeline_gate_outcome(str(reflex_bundle["gate_status"]))
        _persist_pipeline_result("reflex", {"evidence_bundle": reflex_bundle}, tenant_principal_id=tenant_principal_id)

        with pipeline_stage_span("shield"):
            shield_result = shield_pipeline.run(
                ShieldInspectRequest(
                    asset_sha256=request.asset_sha256,
                    policy_profile=request.shield_policy,
                    check_c2pa=True,
                    perturbation_cosine_drift=request.shield_perturbation_cosine_drift,
                    hidden_prompt_detections=request.shield_hidden_prompt_detections,
                    c2pa_tamper_detected=request.shield_c2pa_tamper_detected,
                ),
                parent_bundle_sha256=reflex_bundle["bundle_sha256"],
            )
            set_pipeline_gate_outcome(str(shield_result["evidence_bundle"]["gate_status"]))
        shield_bundle = shield_result["evidence_bundle"]
        _persist_pipeline_result("shield", shield_result, tenant_principal_id=tenant_principal_id)
        with pipeline_stage_span("verify"):
            verify_result = verify_pipeline.run(
                VerifyQueryRequest(
                    asset_sha256=request.asset_sha256,
                    question=request.question,
                    spatial_contract=request.spatial_contract,
                ),
                parent_bundle_sha256=shield_bundle["bundle_sha256"],
                upstream_shield_blocked=shield_bundle["gate_status"] != "PASS",
            )
            set_pipeline_gate_outcome(str(verify_result["evidence_bundle"]["gate_status"]))
        reviewable_claims = [
            {**claim, "claims_allowed": False} for claim in verify_result["grounded_claims"]
        ]
        verify_result["grounded_claims"] = reviewable_claims
        verify_bundle = {
            **verify_result["evidence_bundle"],
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "grounded_claims": reviewable_claims,
        }
        verify_bundle["bundle_sha256"] = compute_bundle_sha256(verify_bundle)
        verify_result["evidence_bundle"] = verify_bundle
        _persist_pipeline_result("verify", verify_result, tenant_principal_id=tenant_principal_id, grounded_claims=verify_result["grounded_claims"])

        chain_bundles = [
            spatial_bundle,
            *(step["evidence_bundle"] for step in lumen_steps),
            reflex_bundle,
            shield_bundle,
            verify_bundle,
        ]
        parent_hashes = [None, *(bundle.get("parent_bundle_sha256") for bundle in chain_bundles[1:])]
        lineage_ok = (
            len(chain_bundles) == 9
            and all(verify_evidence_bundle(bundle)[0] for bundle in chain_bundles)
            and all(verify_canonical_evidence_bundle(bundle)[0] for bundle in chain_bundles)
            and parent_hashes[1] == spatial_bundle["bundle_sha256"]
            and all(parent_hashes[index] == chain_bundles[index - 1]["bundle_sha256"] for index in range(2, 9))
            and lumen_chain.get("lineage") == [bundle["bundle_sha256"] for bundle in chain_bundles[0:6]]
        )
        if not lineage_ok:
            raise HTTPException(status_code=502, detail="Evidence Bundle lineage verification failed.")
        statuses = [str(bundle["gate_status"]) for bundle in chain_bundles]
        overall_status = "PASS" if all(value == "PASS" for value in statuses) else next(
            value for value in ("SAFE_HOLD", "GATED_BLOCKED", "CALIBRATION_REQUIRED") if value in statuses
        )
        return {
            "chain_id": f"chn-graphics-{spatial_bundle['bundle_sha256'][:12]}",
            "lineage_verified": True,
            "bundle_sha256_chain": [bundle["bundle_sha256"] for bundle in chain_bundles],
            "steps": [
                {"product": str(bundle["product"]), "bundle_sha256": str(bundle["bundle_sha256"]),
                 "parent_bundle_sha256": bundle.get("parent_bundle_sha256"),
                 "gate_status": str(bundle["gate_status"]), "evidence_bundle": bundle}
                for bundle in chain_bundles
            ],
            "gate_status": overall_status,
        }

    @application.post("/v1/spatial/agentic-search")
    async def spatial_agentic_search(
        request: AgenticSpatialSearchRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        result = run_agentic_spatial_search(request)
        _persist_pipeline_result(
            "spatial", result, tenant_principal_id=tenant_principal_id
        )
        return result

    @application.post("/v1/spatial/stream-chunk")
    async def spatial_stream_chunk(
        request: OnlineStreamChunkRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        result = process_online_stream_chunk(request)
        _persist_pipeline_result(
            "spatial", result, tenant_principal_id=tenant_principal_id
        )
        return result

    @application.post("/v1/spatial/adaptive-route")
    async def spatial_adaptive_route(
        request: AdaptiveRouteRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        require_tenant_owned_asset(request.asset_sha256, tenant_principal_id=tenant_principal_id)
        result = adaptive_surgeon.route(request, tenant_principal_id=tenant_principal_id)
        _persist_pipeline_result(
            "spatial", result, tenant_principal_id=tenant_principal_id
        )
        return result

    @application.get("/v1/spatial/skill-bank")
    async def spatial_skill_bank(
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        return adaptive_surgeon.get_skill_bank(tenant_principal_id=tenant_principal_id)

    @application.post("/v1/reflex/distill-safehold")
    async def reflex_distill_safehold(
        request: SafeHoldDistillRequest,
        tenant_principal_id: str = Depends(get_authenticated_tenant),
    ) -> dict[str, Any]:
        result = distill_safehold_trace(request)
        _persist_pipeline_result(
            "reflex", result, tenant_principal_id=tenant_principal_id
        )
        return result

    @application.get("/v1/research/trace/{product}", response_model=ResearchTraceResponse)
    async def research_trace(product: ProductName) -> ResearchTraceResponse:
        try:
            return get_research_trace(product)
        except KeyError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    def _apply_reflex_command(controller: ReflexController, raw_msg: str) -> None:
        try:
            cmd = json.loads(raw_msg)
        except json.JSONDecodeError:
            return
        if not isinstance(cmd, dict):
            return
        action = cmd.get("action")
        if action == "trigger_safe_hold":
            reason = str(cmd.get("reason") or "operator_manual_safe_hold")
            controller.trigger_safe_hold(reason)
        elif action == "inject_fault":
            fault = cmd.get("fault")
            if fault in ("system1_latency", "system2_latency", "kinematic_bounds"):
                controller.inject_fault(str(fault))
        elif action == "reset":
            controller.reset()

    @application.websocket("/v1/reflex/stream")
    async def reflex_stream(websocket: WebSocket) -> None:
        await websocket.accept()
        controller = ReflexController(reflex_orchestrator)
        try:
            while True:
                # Drain any immediately-ready inbound control messages before emitting a frame
                for _ in range(32):
                    try:
                        queued_msg = await asyncio.wait_for(
                            websocket.receive_text(),
                            timeout=0.0,
                        )
                    except TimeoutError:
                        break
                    _apply_reflex_command(controller, queued_msg)

                loop = asyncio.get_running_loop()
                next_tick_deadline = loop.time() + REFLEX_TICK_SECONDS
                frame = controller.next_frame()
                await websocket.send_json(frame.model_dump(mode="json"))

                # Keep accepting commands during this tick, but spend only the
                # remaining tick budget waiting so computation time is included
                # in the 20 ms frame cadence instead of added to it.
                while (remaining := next_tick_deadline - loop.time()) > 0:
                    try:
                        raw_msg = await asyncio.wait_for(
                            websocket.receive_text(),
                            timeout=remaining,
                        )
                    except TimeoutError:
                        break
                    _apply_reflex_command(controller, raw_msg)
        except WebSocketDisconnect:
            return

    @application.websocket("/v1/spatial/stream")
    async def spatial_stream(websocket: WebSocket) -> None:
        await websocket.accept()
        state = websocket.scope.get("state")
        principal = (
            state.get("verified_service_principal")
            if isinstance(state, dict)
            else None
        )
        tenant_principal_id = DEFAULT_TENANT_PRINCIPAL_ID
        if isinstance(principal, dict):
            tenant = principal.get("tenant_principal_id")
            if isinstance(tenant, str) and tenant:
                tenant_principal_id = tenant

        last_bundle_sha256: str | None = None
        try:
            while True:
                raw_msg = await websocket.receive_text()
                try:
                    parsed: Any = json.loads(raw_msg)
                    chunk_req = OnlineStreamChunkRequest.model_validate(parsed)
                except (json.JSONDecodeError, ValidationError) as exc:
                    await websocket.send_json(
                        {"error": "invalid_chunk_request", "detail": str(exc)}
                    )
                    continue

                try:
                    require_tenant_owned_asset(
                        chunk_req.asset_sha256,
                        tenant_principal_id=tenant_principal_id,
                    )
                except HTTPException as exc:
                    await websocket.send_json(
                        {
                            "error": "asset_not_authorized",
                            "status_code": exc.status_code,
                            "detail": exc.detail,
                        }
                    )
                    continue

                if chunk_req.parent_bundle_sha256 is None and last_bundle_sha256 is not None:
                    chunk_req = chunk_req.model_copy(
                        update={"parent_bundle_sha256": last_bundle_sha256}
                    )

                result = process_online_stream_chunk(chunk_req)
                bundle_sha = result.get("evidence_bundle", {}).get("bundle_sha256")
                if isinstance(bundle_sha, str):
                    last_bundle_sha256 = bundle_sha
                await websocket.send_json(result)
        except WebSocketDisconnect:
            return

    shutdown_tracing = configure_request_tracing(application, "sightline-vision-os")
    if shutdown_tracing is not None:
        application.router.on_shutdown.append(shutdown_tracing)
    return application


app = create_app()
