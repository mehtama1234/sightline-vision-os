"""Sightline Shield vertical pipeline — Pre-Inference Adversarial & Prompt-Injection Firewall (Invariant 7)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash, is_valid_sha256
from packages.core.invariants import evaluate_invariant_1, evaluate_invariant_7
from packages.core.models import ShieldInspectRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class ShieldPipeline:
    """Executes the Shield DAG: Ingest -> JPEG/Hidden-Text/C2PA Guard -> Invariant 7 Gate -> Evidence Bundle."""

    model_version: str = POOL_MODEL_IDS["shield_guard"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(
        self,
        request: ShieldInspectRequest,
        *,
        parent_bundle_sha256: str | None = None,
    ) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        if parent_bundle_sha256 is not None:
            if not is_valid_sha256(parent_bundle_sha256):
                raise ValueError(f"Invalid parent_bundle_sha256: {parent_bundle_sha256!r}")
            params["parent_bundle_sha256"] = parent_bundle_sha256
        params_hash = compute_params_hash(params)

        nodes = [
            DagNode(
                node_id="shield_guard",
                pool="shield_guard",
                model_version=self.model_version,
                params=params,
            )
        ]

        def _gate_check(results: dict[str, Any]) -> list[Any]:
            out = results["shield_guard"].output
            m = out["metrics"]
            return [
                evaluate_invariant_7(
                    perturbation_cosine_drift=float(m["perturbation_cosine_drift"]),
                    hidden_prompt_detections=int(m["hidden_prompt_detections"]),
                    c2pa_tamper_detected=bool(m["c2pa_tamper_detected"]),
                    quarantine_bboxes=list(out.get("quarantine_bboxes", [])),
                )
            ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=request.asset_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        node_res = dag_res.node_results["shield_guard"]
        out = node_res.output
        metrics = dict(out["metrics"])
        quarantine_bboxes: list[list[float]] = [
            [float(c) for c in box] for box in out.get("quarantine_bboxes", [])
        ]
        inv7_gate = dag_res.gate_evaluations[0]

        verdict = "CLEAN" if inv7_gate.passed else "QUARANTINED"
        c2pa_tamper = bool(metrics["c2pa_tamper_detected"])
        effective_c2pa_verified = bool(request.check_c2pa and not c2pa_tamper)
        run_id = f"run-shield-{params_hash[:8]}"

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "product": "shield",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "boundary_constraint",
            "model_id": node_res.model_id,
            "params_hash": params_hash,
            "c2pa_verified": effective_c2pa_verified,
            "gate_status": inv7_gate.gate_status,
            "review_status": "approved" if inv7_gate.passed else "draft_awaiting_meaning_review",
            "claims_allowed": bool(inv7_gate.passed),
            "cvpr_trace": {
                "pillar": "08-frontier-sensors-trust",
                "subtheme": "learning-sub-04-adversarial-prompt-firewall",
                "lab_receipt": "labs/lab08_frontier_sensors_trust.py",
            },
            "metrics": metrics,
            "quarantine_bboxes": quarantine_bboxes,
        }
        if parent_bundle_sha256 is not None:
            bundle_doc["parent_bundle_sha256"] = parent_bundle_sha256

        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "run_id": run_id,
            "verdict": verdict,
            "gate_status": inv7_gate.gate_status,
            "perturbation_cosine_drift": float(metrics["perturbation_cosine_drift"]),
            "hidden_prompt_detections": int(metrics["hidden_prompt_detections"]),
            "c2pa_tamper_detected": c2pa_tamper,
            "quarantine_bboxes": quarantine_bboxes,
            "metrics": metrics,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                inv7_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
