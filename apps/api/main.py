"""Sightline Vision OS FastAPI Gateway (Wave 2).

Implements every endpoint in specs/contracts/openapi.yaml plus WS /v1/reflex/stream
strictly matching specs/contracts/ws-telemetry.schema.json and
specs/contracts/evidence-bundle.schema.json.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from apps.api.store import ContentAddressedAssetStore
from packages.core.invariants import evaluate_invariant_6
from packages.core.models import (
    AssetCreateRequest,
    AssetRecord,
    EdgeTtaHeartbeatRequest,
    HealthResponse,
    ProductName,
    ResearchTraceResponse,
    SpatialReconstructRequest,
    StudioGenerateRequest,
    VerifyQueryRequest,
)
from packages.orchestrator.dag import DeterministicDagOrchestrator
from packages.products.edge import EdgePipeline
from packages.products.reflex import ReflexController
from packages.products.research_trace import get_research_trace
from packages.products.spatial import SpatialPipeline
from packages.products.studio import StudioPipeline
from packages.products.verify import VerifyPipeline
from packages.workers.factory import create_worker, get_worker_mode

API_VERSION = "1.0.0"
REFLEX_TICK_SECONDS = 0.02  # 50 Hz


def _format_sse(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


def create_app(worker_mode: str | None = None) -> FastAPI:
    """Construct a configured Sightline Vision OS FastAPI application."""
    resolved_mode = get_worker_mode(worker_mode)
    worker = create_worker(resolved_mode)
    orchestrator = DeterministicDagOrchestrator(worker)
    asset_store = ContentAddressedAssetStore()

    spatial_pipeline = SpatialPipeline(orchestrator)
    studio_pipeline = StudioPipeline(orchestrator)
    verify_pipeline = VerifyPipeline(orchestrator)
    edge_pipeline = EdgePipeline(orchestrator)

    application = FastAPI(
        title="Sightline Vision OS API",
        version=API_VERSION,
        description=(
            "Composable Visual Intelligence Platform API powering Sightline Spatial, "
            "Studio, Verify, Reflex, and Edge with SHA-256 provenance, deterministic "
            "Evidence Bundles, and non-compensatory safety/grounding gates."
        ),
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
    application.state.orchestrator = orchestrator
    application.state.asset_store = asset_store

    @application.get("/v1/health", response_model=HealthResponse)
    async def get_health() -> HealthResponse:
        inv6 = evaluate_invariant_6(worker_mode=resolved_mode, offline_ready=(resolved_mode == "mock"))
        return HealthResponse(
            status="ok" if inv6.passed else "degraded",
            worker_mode=resolved_mode,
            version=API_VERSION,
        )

    @application.post(
        "/v1/assets",
        response_model=AssetRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def register_asset(request: AssetCreateRequest) -> AssetRecord:
        return asset_store.register(request)

    @application.post("/v1/spatial/reconstruct")
    async def spatial_reconstruct(request: SpatialReconstructRequest) -> dict[str, Any]:
        return spatial_pipeline.run(request)

    @application.post("/v1/studio/generate")
    async def studio_generate(request: StudioGenerateRequest) -> dict[str, Any]:
        return studio_pipeline.run(request)

    @application.post("/v1/verify/query")
    async def verify_query(request: VerifyQueryRequest) -> StreamingResponse:
        result = verify_pipeline.run(request)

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
    async def edge_tta_heartbeat(request: EdgeTtaHeartbeatRequest) -> dict[str, Any]:
        return edge_pipeline.run(request)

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
        controller = ReflexController(orchestrator)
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

                frame = controller.next_frame()
                await websocket.send_json(frame.model_dump(mode="json"))

                try:
                    raw_msg = await asyncio.wait_for(
                        websocket.receive_text(),
                        timeout=REFLEX_TICK_SECONDS,
                    )
                except TimeoutError:
                    continue

                _apply_reflex_command(controller, raw_msg)
        except WebSocketDisconnect:
            return

    return application


app = create_app()
