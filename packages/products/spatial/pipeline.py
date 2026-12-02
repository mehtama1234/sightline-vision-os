"""Sightline Spatial vertical pipeline — Feed-forward 3DGS + SAM 2 + Invariant 4 Gate."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import evaluate_invariant_1, evaluate_invariant_4
from packages.core.models import SpatialReconstructRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class SpatialPipeline:
    """Executes the Spatial DAG: Ingest -> VGGT/gsplat -> SAM 2 -> Metric Scale Gate -> Evidence Bundle."""

    model_version: str = POOL_MODEL_IDS["geometry"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(self, request: SpatialReconstructRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)

        nodes = [
            DagNode(
                node_id="geometry",
                pool="geometry",
                model_version=self.model_version,
                params=params,
            ),
            DagNode(
                node_id="perception",
                pool="perception",
                model_version=POOL_MODEL_IDS["perception"],
                params={"enable_sam2_segments": request.enable_sam2_segments},
            ),
        ]

        def _gate_check(results: dict[str, Any]) -> list[Any]:
            metrics = results["geometry"].output["metrics"]
            return [
                evaluate_invariant_4(
                    reprojection_error_px=metrics["reprojection_error_px"],
                    metric_scale_variance_pct=metrics["metric_scale_variance_pct"],
                    viewport_fps=metrics["viewport_fps"],
                )
            ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=request.asset_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        geo_out = dag_res.node_results["geometry"].output
        perc_out = dag_res.node_results["perception"].output
        inv4_gate = dag_res.gate_evaluations[0]

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-spatial-{params_hash[:8]}",
            "product": "spatial",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "information",
            "model_id": self.model_version,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": inv4_gate.gate_status,
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "02-threed-geometry-splatting",
                "subtheme": "feed-forward-3dgs",
                "lab_receipt": "labs/lab02_threed_geometry_splatting.py",
            },
            "metrics": geo_out["metrics"],
            "segments": perc_out["segments"],
        }
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "splat_uri": geo_out["splat_uri"],
            "segments": perc_out["segments"],
            "point_cloud_preview": geo_out["point_cloud_preview"],
            "metrics": geo_out["metrics"],
            "gate_status": inv4_gate.gate_status,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                inv4_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
