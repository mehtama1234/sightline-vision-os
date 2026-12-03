"""Sightline Verify vertical pipeline — Coordinate-Pinned VLM + Swap-Test Gate (Invariant 2)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import enforce_claim_gate, evaluate_invariant_1, evaluate_invariant_2
from packages.core.models import GateEvaluation, VerifyQueryRequest
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS


class VerifyPipeline:
    """Executes the Verify DAG: Ingest -> Dynamic-Res VLM -> Coordinate & Swap-Test Gate -> Evidence Bundle."""

    model_version: str = POOL_MODEL_IDS["vlm"]

    def __init__(self, orchestrator: DeterministicDagOrchestrator) -> None:
        self._orchestrator = orchestrator

    def run(
        self,
        request: VerifyQueryRequest,
        *,
        parent_bundle_sha256: str | None = None,
        upstream_shield_blocked: bool = False,
        upstream_spatial_blocked: bool = False,
    ) -> dict[str, Any]:
        params = request.model_dump(mode="json")
        if parent_bundle_sha256 is not None:
            params["parent_bundle_sha256"] = parent_bundle_sha256
        if upstream_shield_blocked:
            params["upstream_shield_blocked"] = True
        if upstream_spatial_blocked:
            params["upstream_spatial_blocked"] = True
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

        vlm_node = dag_res.node_results["vlm"]
        vlm_out = vlm_node.output
        enforced_claims = [
            enforce_claim_gate(c).model_dump(mode="json") for c in vlm_out["grounded_claims"]
        ]
        if upstream_shield_blocked or upstream_spatial_blocked:
            enforced_claims = [{**c, "claims_allowed": False} for c in enforced_claims]
        inv2_gate = dag_res.gate_evaluations[0]

        verified_claims = sum(1 for c in enforced_claims if c["claims_allowed"])
        blocked_claims = len(enforced_claims) - verified_claims
        any_claim_allowed = (
            verified_claims > 0
            and inv2_gate.passed
            and not upstream_shield_blocked
            and not upstream_spatial_blocked
        )
        effective_gate_status = (
            "GATED_BLOCKED"
            if upstream_shield_blocked
            else "CALIBRATION_REQUIRED"
            if upstream_spatial_blocked
            else inv2_gate.gate_status
        )

        metrics: dict[str, Any] = {
            **vlm_out["metrics"],
            "total_claims": len(enforced_claims),
            "verified_claims": verified_claims,
            "blocked_hallucinations": blocked_claims,
        }
        if upstream_shield_blocked:
            metrics["upstream_shield_blocked"] = True
        if upstream_spatial_blocked:
            metrics["upstream_spatial_blocked"] = True
        inherited_gate_evaluations = [inv2_gate]
        if upstream_spatial_blocked:
            inherited_gate_evaluations.append(
                GateEvaluation(
                    invariant_id=4,
                    name="upstream_spatial_coordinate_and_calibration_gate",
                    passed=False,
                    gate_status="CALIBRATION_REQUIRED",
                    reasons=["upstream_spatial_coordinate_or_calibration_gate_blocked"],
                    details={"claims_suppressed": True},
                )
            )

        run_id = f"run-verify-{params_hash[:8]}"
        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "product": "verify",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "incentive_or_proxy_gap",
            "model_id": vlm_node.model_id,
            "params_hash": params_hash,
            "c2pa_verified": not upstream_shield_blocked,
            "gate_status": effective_gate_status,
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
        if parent_bundle_sha256 is not None:
            bundle_doc["parent_bundle_sha256"] = parent_bundle_sha256

        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        return {
            "run_id": run_id,
            "question": request.question,
            "grounded_claims": enforced_claims,
            "metrics": metrics,
            "gate_status": effective_gate_status,
            "gate_evaluations": [
                gate.model_dump(mode="json") for gate in [inv1_gate, *inherited_gate_evaluations]
            ],
            "cache_hit": dag_res.cache_hit,
            "evidence_bundle": evidence_bundle.model_dump(mode="json", exclude_none=True),
        }
