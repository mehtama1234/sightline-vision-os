"""Cross-Product Flywheel Orchestrator (Spatial -> Reflex -> Shield -> Verify).

Cryptographically embeds `parent_bundle_sha256` into each downstream EvidenceBundle
before canonical SHA-256 signing (`B1 -> B2 -> B3 -> B4`), persists every step run
and `flywheel_links` row, and enforces fail-closed behavior if Shield blocks.
"""

from __future__ import annotations

import uuid
from typing import Any

from packages.core.crypto import scope_evidence_bundle_to_tenant, verify_evidence_bundle
from packages.core.models import (
    FlywheelChainRequest,
    ShieldInspectRequest,
    SpatialReconstructRequest,
    VerifyQueryRequest,
)
from packages.orchestrator.dag import DeterministicDagOrchestrator
from packages.products.reflex import ReflexController
from packages.products.shield import ShieldPipeline
from packages.products.spatial import SpatialPipeline
from packages.products.verify import VerifyPipeline
from packages.storage.repository import StorageRepository


class FlywheelOrchestrator:
    """Executes the 4-stage provenance-preserving Spatial -> Reflex -> Shield -> Verify chain."""

    def __init__(
        self,
        orchestrator: DeterministicDagOrchestrator,
        storage: StorageRepository,
        *,
        worker_mode: str,
        reflex_orchestrator: DeterministicDagOrchestrator | None = None,
        spatial_pipeline: SpatialPipeline | None = None,
        shield_pipeline: ShieldPipeline | None = None,
        verify_pipeline: VerifyPipeline | None = None,
    ) -> None:
        self._orchestrator = orchestrator
        self._reflex_orchestrator = reflex_orchestrator or orchestrator
        self._storage = storage
        self._worker_mode = worker_mode
        self._spatial = spatial_pipeline or SpatialPipeline(orchestrator)
        self._shield = shield_pipeline or ShieldPipeline(orchestrator)
        self._verify = verify_pipeline or VerifyPipeline(orchestrator)

    @property
    def reflex_worker_mode(self) -> str:
        """Return the backend used by the safety loop, independently of service mode."""
        return self._reflex_orchestrator.worker_mode

    def run_chain(
        self, request: FlywheelChainRequest, *, tenant_principal_id: str = "sightline-local-default"
    ) -> dict[str, Any]:
        chain_id = f"chn-{uuid.uuid4().hex[:12]}"
        steps: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []

        # Step 0: Spatial
        spatial_res = self._spatial.run(
            SpatialReconstructRequest(
                asset_sha256=request.asset_sha256,
                view_count=request.view_count,
                enable_sam2_segments=True,
                spatial_contract=request.spatial_contract,
            )
        )
        spatial_bundle = spatial_res["evidence_bundle"]
        scope_evidence_bundle_to_tenant(spatial_bundle, tenant_principal_id)
        spatial_run_id = str(spatial_bundle["run_id"])
        spatial_res["run_id"] = spatial_run_id
        b1_sha = str(spatial_bundle["bundle_sha256"])
        self._storage.save_run(
            run_id=spatial_run_id,
            product="spatial",
            worker_mode=self._worker_mode,
            bundle=spatial_bundle,
            response_payload=spatial_res,
            tenant_principal_id=tenant_principal_id,
        )
        steps.append(
            {
                "step_index": 0,
                "product": "spatial",
                "run_id": spatial_run_id,
                "gate_status": str(spatial_bundle["gate_status"]),
                "claims_allowed": bool(spatial_bundle["claims_allowed"]),
                "bundle_sha256": b1_sha,
                "parent_bundle_sha256": None,
                "evidence_bundle": spatial_bundle,
            }
        )

        # Step 1: Reflex (binds parent_bundle_sha256 = B1)
        controller = ReflexController(
            self._reflex_orchestrator,
            asset_sha256=request.asset_sha256,
        )
        if spatial_bundle["gate_status"] != "PASS":
            controller.trigger_safe_hold("upstream_spatial_coordinate_or_calibration_gate_blocked")
        if request.inject_reflex_fault is not None:
            controller.inject_fault(request.inject_reflex_fault)
        for _ in range(3):
            controller.next_frame()
        reflex_bundle = controller.build_session_evidence_bundle(parent_bundle_sha256=b1_sha)
        scope_evidence_bundle_to_tenant(reflex_bundle, tenant_principal_id)
        reflex_run_id = str(reflex_bundle["run_id"])
        b2_sha = str(reflex_bundle["bundle_sha256"])
        self._storage.save_run(
            run_id=reflex_run_id,
            product="reflex",
            worker_mode=self._worker_mode,
            bundle=reflex_bundle,
            response_payload={"run_id": reflex_run_id, "evidence_bundle": reflex_bundle},
            tenant_principal_id=tenant_principal_id,
        )
        links.append(
            self._storage.save_flywheel_link(
                chain_id=chain_id,
                step_index=1,
                source_product="spatial",
                target_product="reflex",
                parent_bundle_sha256=b1_sha,
                child_bundle_sha256=b2_sha,
                source_run_id=spatial_run_id,
                target_run_id=reflex_run_id,
                redaction_policy_version=request.redaction_policy_version,
                tenant_principal_id=tenant_principal_id,
            )
        )
        steps.append(
            {
                "step_index": 1,
                "product": "reflex",
                "run_id": reflex_run_id,
                "gate_status": str(reflex_bundle["gate_status"]),
                "claims_allowed": bool(reflex_bundle["claims_allowed"]),
                "bundle_sha256": b2_sha,
                "parent_bundle_sha256": b1_sha,
                "evidence_bundle": reflex_bundle,
            }
        )

        # Step 2: Shield (binds parent_bundle_sha256 = B2)
        shield_res = self._shield.run(
            ShieldInspectRequest(
                asset_sha256=request.asset_sha256,
                policy_profile=request.shield_policy,
                check_c2pa=True,
                perturbation_cosine_drift=request.shield_perturbation_cosine_drift,
                hidden_prompt_detections=request.shield_hidden_prompt_detections,
                c2pa_tamper_detected=request.shield_c2pa_tamper_detected,
            ),
            parent_bundle_sha256=b2_sha,
        )
        shield_bundle = shield_res["evidence_bundle"]
        scope_evidence_bundle_to_tenant(shield_bundle, tenant_principal_id)
        shield_run_id = str(shield_bundle["run_id"])
        shield_res["run_id"] = shield_run_id
        b3_sha = str(shield_bundle["bundle_sha256"])
        shield_blocked = str(shield_bundle["gate_status"]) != "PASS"
        self._storage.save_run(
            run_id=shield_run_id,
            product="shield",
            worker_mode=self._worker_mode,
            bundle=shield_bundle,
            response_payload=shield_res,
            tenant_principal_id=tenant_principal_id,
        )
        links.append(
            self._storage.save_flywheel_link(
                chain_id=chain_id,
                step_index=2,
                source_product="reflex",
                target_product="shield",
                parent_bundle_sha256=b2_sha,
                child_bundle_sha256=b3_sha,
                source_run_id=reflex_run_id,
                target_run_id=shield_run_id,
                redaction_policy_version=request.redaction_policy_version,
                tenant_principal_id=tenant_principal_id,
            )
        )
        steps.append(
            {
                "step_index": 2,
                "product": "shield",
                "run_id": shield_run_id,
                "gate_status": str(shield_bundle["gate_status"]),
                "claims_allowed": bool(shield_bundle["claims_allowed"]),
                "bundle_sha256": b3_sha,
                "parent_bundle_sha256": b2_sha,
                "evidence_bundle": shield_bundle,
            }
        )

        # Step 3: Verify (binds parent_bundle_sha256 = B3; fail-closed if Shield blocked)
        verify_res = self._verify.run(
            VerifyQueryRequest(
                asset_sha256=request.asset_sha256,
                question=request.question,
                spatial_contract=request.spatial_contract,
            ),
            parent_bundle_sha256=b3_sha,
            upstream_shield_blocked=shield_blocked,
            upstream_spatial_blocked=str(spatial_bundle["gate_status"]) != "PASS",
        )
        verify_bundle = verify_res["evidence_bundle"]
        scope_evidence_bundle_to_tenant(verify_bundle, tenant_principal_id)
        verify_run_id = str(verify_bundle["run_id"])
        verify_res["run_id"] = verify_run_id
        b4_sha = str(verify_bundle["bundle_sha256"])
        self._storage.save_run(
            run_id=verify_run_id,
            product="verify",
            worker_mode=self._worker_mode,
            bundle=verify_bundle,
            response_payload=verify_res,
            grounded_claims=verify_res["grounded_claims"],
            tenant_principal_id=tenant_principal_id,
        )
        links.append(
            self._storage.save_flywheel_link(
                chain_id=chain_id,
                step_index=3,
                source_product="shield",
                target_product="verify",
                parent_bundle_sha256=b3_sha,
                child_bundle_sha256=b4_sha,
                source_run_id=shield_run_id,
                target_run_id=verify_run_id,
                redaction_policy_version=request.redaction_policy_version,
                tenant_principal_id=tenant_principal_id,
            )
        )
        steps.append(
            {
                "step_index": 3,
                "product": "verify",
                "run_id": verify_run_id,
                "gate_status": str(verify_bundle["gate_status"]),
                "claims_allowed": bool(verify_bundle["claims_allowed"]),
                "bundle_sha256": b4_sha,
                "parent_bundle_sha256": b3_sha,
                "evidence_bundle": verify_bundle,
            }
        )

        # Independently verify every bundle's canonical SHA-256 and Merkle parent pointer
        lineage_ok = all(verify_evidence_bundle(s["evidence_bundle"])[0] for s in steps) and (
            steps[1]["evidence_bundle"].get("parent_bundle_sha256") == b1_sha
            and steps[2]["evidence_bundle"].get("parent_bundle_sha256") == b2_sha
            and steps[3]["evidence_bundle"].get("parent_bundle_sha256") == b3_sha
        )

        statuses = [s["gate_status"] for s in steps]
        if "GATED_BLOCKED" in statuses:
            overall_gate_status = "GATED_BLOCKED"
        elif "SAFE_HOLD" in statuses:
            overall_gate_status = "SAFE_HOLD"
        elif "CALIBRATION_REQUIRED" in statuses:
            overall_gate_status = "CALIBRATION_REQUIRED"
        else:
            overall_gate_status = "PASS"

        return {
            "chain_id": chain_id,
            "asset_sha256": request.asset_sha256,
            "lineage_verified": lineage_ok,
            "overall_gate_status": overall_gate_status,
            "steps": steps,
            "flywheel_links": links,
        }
