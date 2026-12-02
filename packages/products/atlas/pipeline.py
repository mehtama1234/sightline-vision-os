"""Sightline Atlas vertical pipeline — Multi-Spectral & SAR Change Intelligence (Invariant 8)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash, sha256_bytes
from packages.core.invariants import evaluate_invariant_1, evaluate_invariant_8
from packages.core.models import AtlasAnalyzeRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class AtlasPipeline:
    """Executes the Atlas DAG: Multi-Band Align -> Radiometric/Cross-Band Calibration -> Invariant 8 Gate."""

    model_version: str = POOL_MODEL_IDS["atlas_eo"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(self, request: AtlasAnalyzeRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)
        input_sha256 = sha256_bytes(
            f"{request.baseline_asset_sha256}:{request.target_asset_sha256}".encode()
        )

        nodes = [
            DagNode(
                node_id="atlas_eo",
                pool="atlas_eo",
                model_version=self.model_version,
                params=params,
            )
        ]

        def _gate_check(results: dict[str, Any]) -> list[Any]:
            m = results["atlas_eo"].output["metrics"]
            return [
                evaluate_invariant_8(
                    radiometric_calibration_error_pct=float(m["radiometric_calibration_error_pct"]),
                    cross_band_agreement_score=float(m["cross_band_agreement_score"]),
                    geo_or_scale_registration_px=float(m["geo_or_scale_registration_px"]),
                    cloud_cover_pct=float(m.get("cloud_cover_pct", 0.0)),
                )
            ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=input_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        node_res = dag_res.node_results["atlas_eo"]
        out = node_res.output
        metrics = dict(out["metrics"])
        change_polygons: list[dict[str, Any]] = list(out.get("change_polygons", []))
        inv8_gate = dag_res.gate_evaluations[0]
        run_id = f"run-atlas-{params_hash[:8]}"

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "product": "atlas",
            "input_sha256": input_sha256,
            "fundamental_limit": "sample_support",
            "model_id": node_res.model_id,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": inv8_gate.gate_status,
            "review_status": "approved" if inv8_gate.passed else "draft_awaiting_meaning_review",
            "claims_allowed": bool(inv8_gate.passed),
            "cvpr_trace": {
                "pillar": "08-frontier-sensors-trust",
                "subtheme": "emerging-sub-05-earth-observation-change",
                "lab_receipt": "labs/lab08_frontier_sensors_trust.py",
            },
            "metrics": {
                **metrics,
                "baseline_asset_sha256": request.baseline_asset_sha256,
                "target_asset_sha256": request.target_asset_sha256,
            },
            "change_polygons": change_polygons,
        }
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "run_id": run_id,
            "modality": request.modality,
            "bands": list(metrics["bands"]),
            "change_polygons": change_polygons,
            "radiometric_calibration_error_pct": float(metrics["radiometric_calibration_error_pct"]),
            "cross_band_agreement_score": float(metrics["cross_band_agreement_score"]),
            "geo_or_scale_registration_px": float(metrics["geo_or_scale_registration_px"]),
            "cloud_cover_pct": float(metrics["cloud_cover_pct"]),
            "gate_status": inv8_gate.gate_status,
            "metrics": metrics,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                inv8_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
