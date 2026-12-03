"""Sightline Vision OS FastAPI Gateway (v2).

Implements every v1 endpoint plus v2 Persistence/CAS (`/v1/assets/upload`, `/v1/runs`,
`/v1/runs/{run_id}`), Local CPU Inference Lane (`SIGHTLINE_WORKER_MODE=local`),
Product 6 Shield (`/v1/shield/inspect`), Product 7 Atlas (`/v1/atlas/analyze` and
`/v1/atlas/analyze-change`), and Cross-Product Flywheel (`/v1/flywheel/chain`).
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from apps.api.store import ContentAddressedAssetStore
from packages.core.crypto import compute_bundle_sha256, compute_params_hash, verify_evidence_bundle
from packages.core.invariants import evaluate_invariant_6
from packages.core.models import (
    AssetCreateRequest,
    AssetRecord,
    AtlasAnalyzeRequest,
    EdgeTtaHeartbeatRequest,
    FlywheelChainRequest,
    HealthResponse,
    MediaType,
    ProductName,
    ResearchTraceResponse,
    ShieldInspectRequest,
    SpatialReconstructRequest,
    StudioGenerateRequest,
    VerifyQueryRequest,
)
from packages.orchestrator.dag import DeterministicDagOrchestrator
from packages.products.atlas import AtlasPipeline
from packages.products.edge import EdgePipeline
from packages.products.flywheel import FlywheelOrchestrator
from packages.products.reflex import ReflexController
from packages.products.research_trace import get_research_trace
from packages.products.shield import ShieldPipeline
from packages.products.spatial import SpatialPipeline
from packages.products.studio import StudioPipeline
from packages.products.verify import VerifyPipeline
from packages.storage.cas import CasBlobStore
from packages.storage.repository import create_storage_repository
from packages.workers.factory import create_worker, get_worker_mode

API_VERSION = "2.0.0"
REFLEX_TICK_SECONDS = 0.02  # 50 Hz


def _format_sse(event_name: str, payload: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


def create_app(
    worker_mode: str | None = None,
    database_url: str | None = None,
    cas_dir: str | Path | None = None,
) -> FastAPI:
    """Construct a configured Sightline Vision OS v2 FastAPI application."""
    resolved_mode = get_worker_mode(worker_mode)
    storage = create_storage_repository(database_url)
    cas_store = CasBlobStore(cas_dir)
    worker = create_worker(resolved_mode, cas_store=cas_store)
    orchestrator = DeterministicDagOrchestrator(worker)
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
        spatial_pipeline=spatial_pipeline,
        shield_pipeline=shield_pipeline,
        verify_pipeline=verify_pipeline,
    )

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
    application.state.asset_store = asset_store

    def _persist_pipeline_result(
        product: str,
        result: dict[str, Any],
        *,
        grounded_claims: list[dict[str, Any]] | None = None,
    ) -> None:
        bundle = result["evidence_bundle"]
        run_id = str(bundle["run_id"])
        storage.save_run(
            run_id=run_id,
            product=product,
            worker_mode=resolved_mode,
            bundle=bundle,
            response_payload=result,
            grounded_claims=grounded_claims,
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
        )

    @application.post(
        "/v1/assets",
        response_model=AssetRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def register_asset(request: AssetCreateRequest) -> AssetRecord:
        return asset_store.register(request)

    @application.post(
        "/v1/assets/upload",
        response_model=AssetRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def upload_asset(
        file: Annotated[UploadFile, File()],
        media_type: Annotated[MediaType, Form()] = "image",
        c2pa_verified: Annotated[bool, Form()] = True,
    ) -> AssetRecord:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        return asset_store.upload_bytes(
            raw_bytes,
            media_type=media_type,
            filename=file.filename,
            content_type=file.content_type,
            c2pa_verified=c2pa_verified,
        )

    @application.get("/v1/runs")
    async def list_runs(
        product: Annotated[ProductName | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        runs, total = storage.list_runs(product=product, limit=limit, offset=offset)
        return {"runs": runs, "total": total}

    @application.get("/v1/runs/{run_id}")
    async def get_run_detail(run_id: str) -> dict[str, Any]:
        record = storage.get_run(run_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Run {run_id!r} not found.",
            )
        return record

    @application.post("/v1/spatial/reconstruct")
    async def spatial_reconstruct(request: SpatialReconstructRequest) -> dict[str, Any]:
        result = spatial_pipeline.run(request)
        _persist_pipeline_result("spatial", result)
        return result

    @application.post("/v1/studio/generate")
    async def studio_generate(request: StudioGenerateRequest) -> dict[str, Any]:
        result = studio_pipeline.run(request)
        _persist_pipeline_result("studio", result)
        return result

    @application.post("/v1/verify/query")
    async def verify_query(request: VerifyQueryRequest) -> StreamingResponse:
        result = verify_pipeline.run(request)
        _persist_pipeline_result(
            "verify",
            result,
            grounded_claims=result["grounded_claims"],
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
    async def edge_tta_heartbeat(request: EdgeTtaHeartbeatRequest) -> dict[str, Any]:
        result = edge_pipeline.run(request)
        _persist_pipeline_result("edge", result)
        return result

    @application.post("/v1/shield/inspect")
    async def shield_inspect(request: ShieldInspectRequest) -> dict[str, Any]:
        result = shield_pipeline.run(request)
        _persist_pipeline_result("shield", result)
        return result

    @application.post("/v1/atlas/analyze")
    @application.post("/v1/atlas/analyze-change")
    async def atlas_analyze(request: AtlasAnalyzeRequest) -> dict[str, Any]:
        result = atlas_pipeline.run(request)
        _persist_pipeline_result("atlas", result)
        return result

    @application.post("/v1/flywheel/chain")
    async def flywheel_chain(request: FlywheelChainRequest) -> dict[str, Any]:
        return flywheel_orchestrator.run_chain(request)

    @application.post("/v1/flywheel/graphics-chain")
    async def graphics_flywheel_chain(request: FlywheelChainRequest) -> dict[str, Any]:
        """Run Spatial → Lumen geometry/physics/relighting → Reflex with verified lineage."""
        spatial = spatial_pipeline.run(
            SpatialReconstructRequest(
                asset_sha256=request.asset_sha256,
                view_count=request.view_count,
                enable_sam2_segments=True,
                spatial_contract=request.spatial_contract,
            )
        )
        spatial_bundle = spatial["evidence_bundle"]
        _persist_pipeline_result("spatial", spatial)
        if spatial_bundle["gate_status"] != "PASS":
            raise HTTPException(status_code=409, detail="Sightline Spatial gate blocked the graphics handoff.")

        lumen_url = os.getenv("LUMEN_GRAPHICS_API_URL", "http://lumen-api:8000").rstrip("/")
        interop_token = os.getenv("LUMEN_INTEROP_TOKEN")
        if not interop_token:
            raise HTTPException(status_code=503, detail="Lumen interop token is not configured.")
        idempotency_key = "fleet-" + compute_params_hash(
            {
                "source_bundle_sha256": spatial_bundle["bundle_sha256"],
                "views": request.view_count,
                "shader_spp": 64,
            }
        )
        try:
            async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                lumen_response = await client.post(
                    f"{lumen_url}/v1/interop/sightline-graphics-chain",
                    json={"sightline_bundle": spatial_bundle, "views": request.view_count},
                    headers={
                        "Authorization": f"Bearer {interop_token}",
                        "Idempotency-Key": idempotency_key,
                    },
                )
                lumen_response.raise_for_status()
                lumen_chain = lumen_response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Lumen graphics handoff failed: {exc}") from exc

        lumen_steps = lumen_chain.get("steps", [])
        if len(lumen_steps) != 5 or lumen_chain.get("source_bundle_sha256") != spatial_bundle["bundle_sha256"]:
            raise HTTPException(status_code=502, detail="Lumen returned an incomplete or mismatched lineage.")
        for step in lumen_steps:
            bundle = step["evidence_bundle"]
            _persist_pipeline_result(str(step["product"]), {"evidence_bundle": bundle, **step})

        last_lumen_bundle = lumen_steps[-1]["evidence_bundle"]
        controller = ReflexController(orchestrator, asset_sha256=request.asset_sha256)
        if request.inject_reflex_fault is not None:
            controller.inject_fault(request.inject_reflex_fault)
        lumen_blocked = any(step["gate_status"] != "PASS" for step in lumen_steps)
        if lumen_blocked:
            controller.trigger_safe_hold("upstream_lumen_gate_blocked")
        for _ in range(3):
            controller.next_frame()
        reflex_bundle = controller.build_session_evidence_bundle(
            parent_bundle_sha256=last_lumen_bundle["bundle_sha256"]
        )
        _persist_pipeline_result("reflex", {"evidence_bundle": reflex_bundle})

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
        shield_bundle = shield_result["evidence_bundle"]
        _persist_pipeline_result("shield", shield_result)
        verify_result = verify_pipeline.run(
            VerifyQueryRequest(asset_sha256=request.asset_sha256, question=request.question),
            parent_bundle_sha256=shield_bundle["bundle_sha256"],
            upstream_shield_blocked=shield_bundle["gate_status"] != "PASS",
        )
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
        _persist_pipeline_result("verify", verify_result, grounded_claims=verify_result["grounded_claims"])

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
