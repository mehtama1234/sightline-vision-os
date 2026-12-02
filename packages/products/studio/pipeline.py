"""Sightline Studio vertical pipeline — 4-Step Rectified Flow + Attention Surgery + C2PA Signer."""

from __future__ import annotations

from typing import Any

from packages.core.c2pa import verify_c2pa_manifest
from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import evaluate_invariant_1
from packages.core.models import GateEvaluation, StudioGenerateRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class StudioPipeline:
    """Executes the Studio DAG: Ingest -> Control Parse -> 4-Step Flow / Attention Surgery -> C2PA Sign."""

    model_version: str = POOL_MODEL_IDS["generation"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(self, request: StudioGenerateRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)

        nodes = [
            DagNode(
                node_id="generation",
                pool="generation",
                model_version=self.model_version,
                params=params,
            )
        ]

        def _gate_check(results: dict[str, Any]) -> list[GateEvaluation]:
            gen_out = results["generation"].output
            c2pa_ok = verify_c2pa_manifest(
                gen_out["c2pa_manifest"],
                expected_asset_sha256=request.asset_sha256,
            )
            return [
                GateEvaluation(
                    invariant_id=1,
                    name="studio_c2pa_provenance_lock",
                    passed=c2pa_ok,
                    gate_status="PASS" if c2pa_ok else "GATED_BLOCKED",
                    reasons=[] if c2pa_ok else ["c2pa_manifest_verification_failed"],
                    details={"c2pa_verified": c2pa_ok},
                )
            ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=request.asset_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        gen_out = dag_res.node_results["generation"].output
        c2pa_gate = dag_res.gate_evaluations[0]
        c2pa_verified = c2pa_gate.passed
        metrics = gen_out["metrics"]

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-studio-{params_hash[:8]}",
            "product": "studio",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "waiting_or_movement",
            "model_id": self.model_version,
            "params_hash": params_hash,
            "c2pa_verified": c2pa_verified,
            "gate_status": c2pa_gate.gate_status,
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "05-generation-controllable-pixels",
                "subtheme": "rectified-flow-few-step",
                "lab_receipt": "labs/lab05_generation_controllable_pixels.py",
            },
            "metrics": metrics,
            "guides": gen_out["guides"],
        }
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "generated_uri": gen_out["generated_uri"],
            "steps_used": metrics["steps_used"],
            "baseline_steps": metrics["baseline_steps"],
            "step_reduction_x": metrics["step_reduction_x"],
            "inference_latency_ms": metrics["inference_latency_ms"],
            "attention_mode": metrics["attention_mode"],
            "video_compute_cut_x": metrics["video_compute_cut_x"],
            "guides": gen_out["guides"],
            "c2pa_verified": c2pa_verified,
            "c2pa_manifest": gen_out["c2pa_manifest"],
            "gate_status": inv1_gate.gate_status if c2pa_verified else "GATED_BLOCKED",
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                c2pa_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
