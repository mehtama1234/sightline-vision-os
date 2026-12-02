"""Sightline Edge vertical pipeline — Bounded Online TTA & INT4/FP4 Quantization Guard (Invariant 5)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash, sha256_bytes
from packages.core.invariants import evaluate_invariant_1, evaluate_invariant_5
from packages.core.models import EdgeTtaHeartbeatRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class EdgePipeline:
    """Executes the Edge DAG: Sensor Decode -> Online TTA Drift Check -> INT4 NPU -> Invariant 5 Gate."""

    model_version: str = POOL_MODEL_IDS["edge_tta"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(self, request: EdgeTtaHeartbeatRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)
        input_sha256 = sha256_bytes(
            f"{request.device_id}:{request.modality}:{request.quantization_precision}".encode()
        )

        nodes = [
            DagNode(
                node_id="edge_tta",
                pool="edge_tta",
                model_version=self.model_version,
                params=params,
            )
        ]

        def _gate_check(results: dict[str, Any]) -> list[Any]:
            m = results["edge_tta"].output["metrics"]
            return [
                evaluate_invariant_5(
                    accuracy_delta_pct=m["accuracy_delta_pct"],
                    tta_drift_score=m["tta_drift_score"],
                    tta_rollback_triggered=m["tta_rollback_triggered"],
                    c2pa_verified=request.c2pa_verified,
                )
            ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=input_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        edge_node = dag_res.node_results["edge_tta"]
        edge_out = edge_node.output
        metrics = edge_out["metrics"]
        inv5_gate = dag_res.gate_evaluations[0]

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-edge-{params_hash[:8]}",
            "product": "edge",
            "input_sha256": input_sha256,
            "fundamental_limit": "sample_support",
            "model_id": edge_node.model_id,
            "params_hash": params_hash,
            "c2pa_verified": request.c2pa_verified,
            "gate_status": inv5_gate.gate_status,
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "08-frontier-sensors-trust",
                "subtheme": "earth-observation-non-rgb",
                "lab_receipt": "labs/lab08_frontier_sensors_trust.py",
            },
            "metrics": metrics,
        }
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        deployable = inv5_gate.passed and inv1_gate.passed
        return {
            "device_id": request.device_id,
            "modality": request.modality,
            "gate_status": inv5_gate.gate_status,
            "verdict": "deployable" if deployable else "rollback_required",
            "deployable": deployable,
            "tta_rollback_triggered": metrics["tta_rollback_triggered"],
            "quantization": {
                "precision": metrics["quantization_precision"],
                "accuracy_delta_pct": metrics["accuracy_delta_pct"],
                "weight_compression_x": metrics["weight_compression_x"],
                "npu_latency_ms": metrics["npu_latency_ms"],
            },
            "channels": edge_out["channels"],
            "metrics": metrics,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                inv5_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
