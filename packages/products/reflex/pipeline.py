"""Sightline Reflex vertical pipeline — 50 Hz Dual-Speed Telemetry & Non-Compensatory SAFE_HOLD (Invariant 3)."""

from __future__ import annotations

from typing import Any

from packages.core.crypto import build_evidence_bundle, compute_params_hash, sha256_bytes
from packages.core.invariants import enforce_reflex_interlock, evaluate_invariant_3
from packages.core.models import ReflexTelemetryFrame
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.mock_worker import POOL_MODEL_IDS

DEFAULT_REFLEX_ASSET_SHA256 = sha256_bytes(b"sightline-reflex-50hz-session-stream-v1")


class ReflexController:
    """Stateful 50 Hz dual-speed controller enforcing Invariant 3 SAFE_HOLD interlocks."""

    model_version: str = POOL_MODEL_IDS["world_sim"]

    def __init__(
        self,
        orchestrator: DeterministicDagOrchestrator,
        *,
        asset_sha256: str = DEFAULT_REFLEX_ASSET_SHA256,
    ) -> None:
        if orchestrator.worker_mode == "gpu":
            raise ValueError("Reflex requires a local CPU or deterministic mock worker.")
        self._orchestrator = orchestrator
        self._asset_sha256 = asset_sha256
        self._frame_seq: int = 0
        self._active_fault: str | None = None
        self._manual_safe_hold_reason: str | None = None
        self._history: list[ReflexTelemetryFrame] = []

    @property
    def frame_seq(self) -> int:
        return self._frame_seq

    @property
    def active_fault(self) -> str | None:
        return self._active_fault

    @property
    def manual_safe_hold_reason(self) -> str | None:
        return self._manual_safe_hold_reason

    def trigger_safe_hold(self, reason: str = "operator_manual_safe_hold") -> None:
        cleaned = reason.strip() if reason else "operator_manual_safe_hold"
        self._manual_safe_hold_reason = cleaned or "operator_manual_safe_hold"

    def inject_fault(self, fault: str) -> None:
        valid = {"system1_latency", "system2_latency", "kinematic_bounds"}
        if fault not in valid:
            raise ValueError(f"Unknown reflex fault {fault!r}. Expected one of {sorted(valid)}.")
        self._active_fault = fault

    def reset(self) -> None:
        self._active_fault = None
        self._manual_safe_hold_reason = None

    def next_frame(self) -> ReflexTelemetryFrame:
        """Advance the 50 Hz loop by one 20 ms tick and enforce Invariant 3."""
        params: dict[str, Any] = {
            "frame_seq": self._frame_seq,
            "fault": self._active_fault,
            "manual_safe_hold_reason": self._manual_safe_hold_reason,
        }
        nodes = [
            DagNode(
                node_id="world_sim",
                pool="world_sim",
                model_version=self.model_version,
                params=params,
            )
        ]

        dag_res = self._orchestrator.run_dag(
            input_sha256=self._asset_sha256,
            model_version=self.model_version,
            params=params,
            nodes=nodes,
            gate_check=lambda res: [evaluate_invariant_3(res["world_sim"].output["frame"])],
            use_cache=False,
        )

        raw_frame = dag_res.node_results["world_sim"].output["frame"]
        frame = enforce_reflex_interlock(
            raw_frame,
            manual_safe_hold_reason=self._manual_safe_hold_reason,
        )
        self._frame_seq += 1
        self._history.append(frame)
        if len(self._history) > 250:
            self._history = self._history[-250:]
        return frame

    def build_session_evidence_bundle(
        self,
        *,
        parent_bundle_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Emit a canonical Evidence Bundle summarizing recent Reflex frames."""
        samples = [f.model_dump(mode="json") for f in self._history[-10:]]
        if not samples:
            samples = [self.next_frame().model_dump(mode="json")]

        safe_hold_triggered = any(s["safety_state"] == "SAFE_HOLD" for s in samples)
        hash_payload: dict[str, Any] = {
            "frame_count": len(samples),
            "last_seq": samples[-1]["frame_seq"],
            "safe_hold_triggered": safe_hold_triggered,
        }
        if parent_bundle_sha256 is not None:
            hash_payload["parent_bundle_sha256"] = parent_bundle_sha256
        params_hash = compute_params_hash(hash_payload)

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": f"run-reflex-{params_hash[:8]}",
            "product": "reflex",
            "input_sha256": self._asset_sha256,
            "fundamental_limit": "feedback_or_delay",
            "model_id": self.model_version,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": "SAFE_HOLD" if safe_hold_triggered else "PASS",
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "06-embodied-vision-action",
                "subtheme": "dual-system-vla-control",
                "lab_receipt": "labs/lab06_embodied_vision_action.py",
            },
            "metrics": {
                "target_loop_hz": 50.0,
                "telemetry_timing": "deterministic_model_steps",
                "budget_system1_ms": 20.0,
                "budget_system2_ms": 200.0,
                "safe_hold_triggered": safe_hold_triggered,
            },
            "telemetry_samples": samples,
        }
        if parent_bundle_sha256 is not None:
            bundle_doc["parent_bundle_sha256"] = parent_bundle_sha256

        bundle = build_evidence_bundle(bundle_doc)
        return bundle.model_dump(mode="json", exclude_none=True)
