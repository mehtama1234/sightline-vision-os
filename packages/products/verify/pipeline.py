"""Sightline Verify vertical pipeline — Coordinate-Pinned VLM + Swap-Test Gate (Invariant 2)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import enforce_claim_gate, evaluate_invariant_1, evaluate_invariant_2
from packages.core.models import VerifyQueryRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class VerifyPipeline:
    """Executes the Verify DAG: Ingest -> Dynamic-Res VLM -> Coordinate & Swap-Test Gate -> Evidence Bundle."""

    model_version: str = POOL_MODEL_IDS["vlm"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(self, request: VerifyQueryRequest) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        params_hash = compute_params_hash(params)

        nodes = [
            DagNode(
                node_id="vlm",
                pool="vlm",
                model_version=self.model_version,
                params=params,
            )
        ]

        def _gate_check(results: dict[str, Any]) -> list[Any]:
            raw_claims = results["vlm"].output["grounded_claims"]
            enforced = [enforce_claim_gate(c) for c in raw_claims]
            return [evaluate_invariant_2(enforced)]

        dag_res = self._orchestrator.run_dag(
            input_sha256=request.asset_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=_gate_check,
        )

        vlm_out = dag_res.node_results["vlm"].output
        enforced_claims = [enforce_claim_gate(c).model_dump(mode="json") for c in vlm_out["grounded_claims"]]
        inv2_gate = dag_res.gate_evaluations[0]

        verified_claims = sum(1 for c in enforced_claims if c["claims_allowed"])
        blocked_claims = len(enforced_claims) - verified_claims
        any_claim_allowed = verified_claims > 0 and inv2_gate.passed

        metrics = {
            **vlm_out["metrics"],
            "total_claims": len(enforced_claims),
            "verified_claims": verified_claims,
            "blocked_hallucinations": blocked_claims,
        }

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-verify-{params_hash[:8]}",
            "product": "verify",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "incentive_or_proxy_gap",
            "model_id": self.model_version,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": inv2_gate.gate_status,
            "review_status": "approved" if any_claim_allowed else "draft_awaiting_meaning_review",
            "claims_allowed": any_claim_allowed,
            "cvpr_trace": {
                "pillar": "04-vlm-grounded-reasoning",
                "subtheme": "coordinate-grounded-vlm",
                "lab_receipt": "labs/lab04_vlm_grounded_reasoning.py",
            },
            "metrics": metrics,
            "grounded_claims": enforced_claims,
        }
        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "question": request.question,
            "grounded_claims": enforced_claims,
            "metrics": metrics,
            "gate_status": inv2_gate.gate_status,
            "gate_evaluations": [
                inv1_gate.model_dump(mode="json"),
                inv2_gate.model_dump(mode="json"),
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
