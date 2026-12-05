"""Sightline Spatial vertical pipeline — Feed-forward 3DGS + SAM 2 + Invariant 4 Gate."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import evaluate_invariant_1, evaluate_invariant_4
from packages.core.models import GateEvaluation, SpatialReconstructRequest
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
        metric_gate = dag_res.gate_evaluations[0]
        spatial_gate = metric_gate
        contract = request.spatial_contract
        contract_errors: list[str] = []
        if contract is None:
            contract_errors.append(
                "spatial_contract_missing: frame, units, transform, and calibration are required"
            )
        elif contract.calibration_valid_until_utc <= datetime.now(UTC):
            contract_errors.append(
                "calibration_expired: recalibration is required before metric certification"
            )
        elif contract.contract_version == "fleet-spatial-v2":
            if contract.pixel_grid_provenance is None:
                contract_errors.append("pixel_grid_provenance_missing")
            elif contract.pixel_grid_provenance.grid_asset_sha256 != request.asset_sha256:
                contract_errors.append("pixel_grid_asset_digest_mismatch")
        elif contract.source_asset_sha256 != request.asset_sha256:
            contract_errors.append("source_asset_digest_mismatch")
        gate_details = {
            **metric_gate.details,
            "coordinate_contract_present": contract is not None,
            "coordinate_contract_version": contract.contract_version if contract else None,
            "frame_id": contract.frame_id if contract else None,
            "task_frame_id": contract.task_frame_id if contract else None,
            "meters_per_unit": contract.meters_per_unit if contract else None,
            "calibration_id": contract.calibration_id if contract else None,
            "calibration_evidence_sha256": (
                contract.calibration_evidence_sha256 if contract else None
            ),
            "pixel_grid_transform_sha256": (
                contract.pixel_grid_provenance.grid_to_capture_pixel.sha256
                if contract and contract.pixel_grid_provenance
                else None
            ),
        }
        if contract_errors:
            spatial_gate = GateEvaluation(
                invariant_id=4,
                name="spatial_coordinate_and_calibration_contract",
                passed=False,
                gate_status=(
                    "GATED_BLOCKED"
                    if metric_gate.gate_status == "GATED_BLOCKED"
                    else "CALIBRATION_REQUIRED"
                ),
                reasons=[*metric_gate.reasons, *contract_errors],
                details=gate_details,
            )
        else:
            spatial_gate = GateEvaluation(
                invariant_id=4,
                name="spatial_coordinate_calibration_and_metric_gate",
                passed=metric_gate.passed,
                gate_status=metric_gate.gate_status,
                reasons=metric_gate.reasons,
                details=gate_details,
            )

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-spatial-{params_hash[:8]}",
            "product": "spatial",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "information",
            "model_id": self.model_version,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": spatial_gate.gate_status,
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
        if contract is not None:
            bundle_doc["spatial_contract"] = contract.model_dump(mode="json", exclude_none=True)
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "splat_uri": geo_out["splat_uri"],
            "segments": perc_out["segments"],
            "point_cloud_preview": geo_out["point_cloud_preview"],
            "metrics": geo_out["metrics"],
            "gate_status": spatial_gate.gate_status,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                spatial_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
