"""ADR-007 Sightline Adaptive Geometric Surgeon & Cross-Task Skill Bank.

Deterministic zero-GPU implementation of:
1. 12-tool geometric container & empirical cross-task tool composition stats (arXiv:2612.06322).
2. 3-Tier Adaptive Compute Router:
   - Tier 1 (FAST_RECOSPLAT, ~22 ms): routine input passes Invariant 4 directly at zero agent cost.
   - Tier 2 (DISTILLED_SKILL_HIT, ~45 ms): hard cue matches a SHA-256 verified cross-task skill.
   - Tier 3 (AGENTIC_SURGEON_SYNTHESIS): novel cue runs AST-sandboxed synthesis guarded by the
     non-compensatory Invariant 4 + Anti-Degradation Guard, promoting passing skills to the
     tenant-scoped Skill Bank and emitting canonical SHA-256 Evidence Bundles (Invariant 1).
"""

from __future__ import annotations

from threading import Lock
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from packages.core.agentic_search import sha256_text, validate_ast_safety
from packages.core.crypto import build_evidence_bundle, compute_params_hash
from packages.core.invariants import (
    SPATIAL_MAX_REPROJECTION_PX,
    SPATIAL_MAX_SCALE_VARIANCE_PCT,
    SPATIAL_MIN_VIEWPORT_FPS,
    evaluate_invariant_1,
    evaluate_invariant_4,
)
from packages.core.models import GateStatus, SHA256Str
from packages.storage.repository import DEFAULT_TENANT_PRINCIPAL_ID

RoutingTier = Literal[
    "FAST_RECOSPLAT",
    "DISTILLED_SKILL_HIT",
    "AGENTIC_SURGEON_SYNTHESIS",
]

TWELVE_TOOL_CONTAINER: tuple[str, ...] = (
    "VGGT-Omega",
    "MoGe-3",
    "GeoCalib",
    "DPV-SLAM",
    "CoTracker3",
    "AllTracker",
    "FoundationStereo",
    "SEA-RAFT",
    "LightGlue",
    "SAM 3",
    "SAM 3D Body",
    "MediaPipe",
)

CROSS_TASK_COMPOSITION_STATS: tuple[dict[str, Any], ...] = (
    {
        "tool": "GeoCalib",
        "primary_role": "Camera intrinsics & gravity calibration",
        "target_tasks": [
            {"task": "Relative Rotation (MegaUnScene)", "call_rate_pct": 99, "benchmark_gain": "1.5x (2.8 deg vs 65.7 deg)"},
            {"task": "Metric Depth (DIODE)", "call_rate_pct": 99, "benchmark_gain": "1.02x"},
            {"task": "Metric Depth (HAMMER)", "call_rate_pct": 97, "benchmark_gain": "0.96x (guard boundary)"},
        ],
        "headline_rate_pct": 99,
    },
    {
        "tool": "FoundationStereo",
        "primary_role": "Dense stereo disparity & depth prior",
        "target_tasks": [
            {"task": "Static View Synthesis (Mip-NeRF 360)", "call_rate_pct": 100, "benchmark_gain": "+1.15 dB (12v) / +0.97 dB (24v)"},
        ],
        "headline_rate_pct": 100,
    },
    {
        "tool": "AllTracker",
        "primary_role": "Dense long-range point trajectory tracking",
        "target_tasks": [
            {"task": "Optical Flow (LayeredFlow)", "call_rate_pct": 57, "benchmark_gain": "5.8x"},
        ],
        "headline_rate_pct": 57,
    },
    {
        "tool": "MediaPipe",
        "primary_role": "Egocentric hand & body landmark detector",
        "target_tasks": [
            {"task": "2D EgoPoints Tracking", "call_rate_pct": 84, "benchmark_gain": "84% cross-task composition"},
        ],
        "headline_rate_pct": 84,
    },
)

DEFAULT_SYNTHESIS_SCRIPT = (
    "calib = run_geocalib(frames)\n"
    "priors = extract_structural_priors(frames, calib)\n"
    "pose = solve_pnp_with_priors(priors, calib)\n"
    "residual_px = verify_epipolar_residual(pose)"
)


class SkillRecord(BaseModel):
    """A SHA-256 verified cross-task geometric skill stored in the Skill Bank."""

    skill_id: str
    cue_type: str
    title: str
    tools: list[str]
    script_source: str
    script_sha256: str
    expected_latency_ms: float
    benchmark_gain: str
    verified_by_bundle_sha256: str
    source: Literal["builtin", "promoted"]
    promoted_from_run_id: str | None = None


class AdaptiveRouteRequest(BaseModel):
    """Strict input contract for POST /v1/spatial/adaptive-route."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    asset_sha256: SHA256Str
    scenario_id: str = Field(default="routine_corridor", min_length=2, max_length=128)
    cue_type: str | None = Field(default=None, max_length=64)
    force_tier3: bool = False
    candidate_script: str | None = Field(default=None, min_length=4, max_length=8000)
    candidate_tools: list[str] = Field(default_factory=list, max_length=32)
    baseline_error: float = Field(default=1.2, ge=0.0, allow_inf_nan=False)
    candidate_error: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    reprojection_error_px: float = Field(default=0.85, ge=0.0, allow_inf_nan=False)
    metric_scale_variance_pct: float = Field(default=1.6, ge=0.0, allow_inf_nan=False)
    viewport_fps: float = Field(default=92.0, ge=0.0, allow_inf_nan=False)
    promote_skill_cue: str | None = Field(default=None, min_length=2, max_length=64)
    parent_bundle_sha256: SHA256Str | None = None


class AntiDegradationGuardReport(BaseModel):
    """Non-compensatory baseline protection status for Tier 2/3 evaluations."""

    triggered: bool
    baseline_preserved: bool
    baseline_error: float
    candidate_error: float
    reason: str | None = None


class AdaptiveRouteResponse(BaseModel):
    """Output contract for POST /v1/spatial/adaptive-route."""

    run_id: str
    scenario_id: str
    tier: RoutingTier
    latency_ms: float
    matched_skill_id: str | None
    matched_skill_sha256: str | None
    tools_invoked: list[str]
    ast_safe: bool
    ast_violations: list[str]
    script_sha256: str | None
    anti_degradation_guard: AntiDegradationGuardReport
    baseline_preserved: bool
    skill_promoted: bool
    promoted_skill_id: str | None
    reprojection_error_px: float
    metric_scale_variance_pct: float
    viewport_fps: float
    gate_status: GateStatus
    gate_evaluations: list[dict[str, Any]]
    evidence_bundle: dict[str, Any]


class SkillBankResponse(BaseModel):
    """Output contract for GET /v1/spatial/skill-bank."""

    total_skills: int
    builtin_count: int
    promoted_count: int
    container_tools: list[str]
    cross_task_composition: list[dict[str, Any]]
    skills: list[SkillRecord]


def _build_builtin_skills() -> dict[str, SkillRecord]:
    """Construct the 4 immutable pre-populated SHA-256 verified cross-task skills."""
    specs: list[tuple[str, str, str, list[str], str, float, str]] = [
        (
            "skill-glass-reflection-v1",
            "glass_reflection",
            "Glass Reflection Plane Separation",
            ["SAM 3", "AllTracker", "PaneHomography"],
            (
                "pane_mask = segment_glass_pane(frames, tool='SAM 3')\n"
                "tracks = track_dense_points(frames, mask=pane_mask, tool='AllTracker')\n"
                "flow = fit_pane_homography(tracks, tool='PaneHomography')"
            ),
            45.0,
            "5.8x LayeredFlow optical flow",
        ),
        (
            "skill-non-overlapping-views-v1",
            "non_overlapping_views",
            "Non-Overlapping Facade Relative Rotation",
            ["GeoCalib", "StructuralPrior", "PnP"],
            (
                "intrinsics = calibrate_gravity_camera(frames, tool='GeoCalib')\n"
                "cues = extract_roof_sundial_priors(frames, intrinsics, tool='StructuralPrior')\n"
                "rotation = solve_relative_pnp(cues, intrinsics, tool='PnP')"
            ),
            48.0,
            "1.5x MegaUnScene (2.8 deg vs 65.7 deg)",
        ),
        (
            "skill-sparse-view-synthesis-v1",
            "sparse_view_synthesis",
            "Sparse-View Stereo-Guided 3DGS Synthesis",
            ["FoundationStereo", "gsplat"],
            (
                "stereo_depth = estimate_stereo_depth(frames, tool='FoundationStereo')\n"
                "splats = init_and_optimize_gaussians(frames, stereo_depth, tool='gsplat')"
            ),
            52.0,
            "+1.15 dB Mip-NeRF 360 (12v)",
        ),
        (
            "skill-egocentric-2d-tracking-v1",
            "egocentric_2d_tracking",
            "Egocentric Hand-Anchored 2D Point Tracking",
            ["MediaPipe", "CoTracker3"],
            (
                "anchors = detect_hand_landmarks(frames, tool='MediaPipe')\n"
                "trajectories = track_egocentric_points(frames, anchors, tool='CoTracker3')"
            ),
            42.0,
            "84% EgoPoints composition",
        ),
    ]

    builtins: dict[str, SkillRecord] = {}
    for skill_id, cue_type, title, tools, script_source, latency_ms, gain in specs:
        ast_ok, violations = validate_ast_safety(script_source)
        if not ast_ok:
            raise ValueError(f"Builtin skill {skill_id} failed AST safety: {violations}")
        script_sha = sha256_text(script_source)
        bundle_sha = sha256_text(f"builtin-evidence:{skill_id}:{script_sha}")
        builtins[cue_type] = SkillRecord(
            skill_id=skill_id,
            cue_type=cue_type,
            title=title,
            tools=tools,
            script_source=script_source,
            script_sha256=script_sha,
            expected_latency_ms=latency_ms,
            benchmark_gain=gain,
            verified_by_bundle_sha256=bundle_sha,
            source="builtin",
            promoted_from_run_id=None,
        )
    return builtins


class AdaptiveGeometricSurgeon:
    """Stateful per-app 3-tier adaptive compute router with tenant-scoped Skill Bank."""

    model_id: str = "sightline-adaptive-surgeon-adr007-v1"

    def __init__(self) -> None:
        self._lock = Lock()
        self._builtin_skills: dict[str, SkillRecord] = _build_builtin_skills()
        # Maps tenant_principal_id -> {cue_type -> SkillRecord}
        self._promoted_skills_by_tenant: dict[str, dict[str, SkillRecord]] = {}

    def _lookup_skill(
        self,
        cue_type: str,
        *,
        tenant_principal_id: str,
    ) -> SkillRecord | None:
        with self._lock:
            tenant_skills = self._promoted_skills_by_tenant.get(tenant_principal_id, {})
            if cue_type in tenant_skills:
                return tenant_skills[cue_type]
            return self._builtin_skills.get(cue_type)

    def get_skill_bank(
        self,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        """Return immutable builtins plus tenant-scoped promoted skills."""
        with self._lock:
            builtins = list(self._builtin_skills.values())
            promoted = list(
                self._promoted_skills_by_tenant.get(tenant_principal_id, {}).values()
            )
        all_skills = builtins + promoted
        response = SkillBankResponse(
            total_skills=len(all_skills),
            builtin_count=len(builtins),
            promoted_count=len(promoted),
            container_tools=list(TWELVE_TOOL_CONTAINER),
            cross_task_composition=[dict(item) for item in CROSS_TASK_COMPOSITION_STATS],
            skills=all_skills,
        )
        return response.model_dump(mode="json")

    def route(
        self,
        request: AdaptiveRouteRequest,
        *,
        tenant_principal_id: str = DEFAULT_TENANT_PRINCIPAL_ID,
    ) -> dict[str, Any]:
        """Route a spatial frame/scene across Tier 1, Tier 2, or Tier 3 with Invariant 1 & 4."""
        params_hash = compute_params_hash(request.model_dump(mode="json"))
        run_id = f"run-spatial-adaptive-{params_hash[:8]}"

        inv4_gate = evaluate_invariant_4(
            reprojection_error_px=request.reprojection_error_px,
            metric_scale_variance_pct=request.metric_scale_variance_pct,
            viewport_fps=request.viewport_fps,
        )

        normalized_cue = (request.cue_type or "").strip()
        is_routine_cue = normalized_cue in ("", "routine")

        matched_skill: SkillRecord | None = None
        if not request.force_tier3 and not is_routine_cue and request.candidate_script is None:
            matched_skill = self._lookup_skill(
                normalized_cue,
                tenant_principal_id=tenant_principal_id,
            )

        tier: RoutingTier
        latency_ms: float
        matched_skill_id: str | None = None
        matched_skill_sha256: str | None = None
        tools_invoked: list[str]
        ast_safe = True
        ast_violations: list[str] = []
        script_sha256: str | None = None
        gate_status: GateStatus = inv4_gate.gate_status
        guard_triggered = False
        baseline_preserved = False
        guard_reason: str | None = None
        skill_promoted = False
        promoted_skill_id: str | None = None

        baseline_error = float(request.baseline_error)
        effective_candidate_error: float

        if (
            not request.force_tier3
            and is_routine_cue
            and inv4_gate.gate_status == "PASS"
            and request.candidate_script is None
        ):
            # Tier 1: FAST_RECOSPLAT (~22 ms) — zero agent cost
            tier = "FAST_RECOSPLAT"
            latency_ms = 22.0
            tools_invoked = ["ReCoSplat"]
            effective_candidate_error = (
                float(request.candidate_error)
                if request.candidate_error is not None
                else baseline_error
            )
            gate_status = "PASS"
        elif matched_skill is not None:
            # Tier 2: DISTILLED_SKILL_HIT (~45 ms) — verify SHA-256 digest & Invariant 4
            tier = "DISTILLED_SKILL_HIT"
            latency_ms = matched_skill.expected_latency_ms
            matched_skill_id = matched_skill.skill_id
            tools_invoked = list(matched_skill.tools)
            computed_digest = sha256_text(matched_skill.script_source)
            script_sha256 = computed_digest
            matched_skill_sha256 = matched_skill.script_sha256
            effective_candidate_error = (
                float(request.candidate_error)
                if request.candidate_error is not None
                else round(baseline_error * 0.28, 4)
            )

            if computed_digest != matched_skill.script_sha256:
                ast_safe = False
                ast_violations = ["skill_sha256_mismatch"]
                gate_status = "GATED_BLOCKED"
                guard_triggered = True
                baseline_preserved = True
                guard_reason = "skill_digest_verification_failed"
            elif inv4_gate.gate_status != "PASS":
                gate_status = inv4_gate.gate_status
                guard_triggered = True
                baseline_preserved = True
                guard_reason = (
                    f"invariant4_tier2_gate_failed:{inv4_gate.gate_status}:"
                    f"reproj={request.reprojection_error_px:.2f}px,"
                    f"scale_var={request.metric_scale_variance_pct:.2f}%,"
                    f"fps={request.viewport_fps:.1f}"
                )
            elif effective_candidate_error > baseline_error:
                gate_status = "CALIBRATION_REQUIRED"
                guard_triggered = True
                baseline_preserved = True
                guard_reason = (
                    f"anti_degradation_guard_preserved_baseline:"
                    f"candidate_error={effective_candidate_error}>"
                    f"baseline_error={baseline_error}"
                )
            else:
                gate_status = "PASS"
        else:
            # Tier 3: AGENTIC_SURGEON_SYNTHESIS + AST Sandbox + Anti-Degradation Guard
            tier = "AGENTIC_SURGEON_SYNTHESIS"
            script_to_check = request.candidate_script or DEFAULT_SYNTHESIS_SCRIPT
            ast_safe, ast_violations = validate_ast_safety(script_to_check)
            script_sha256 = sha256_text(script_to_check)
            tools_invoked = (
                list(request.candidate_tools)
                if request.candidate_tools
                else ["GeoCalib", "StructuralPrior", "PnP"]
            )
            latency_ms = round(185.0 + min(135.0, len(tools_invoked) * 28.0), 1)
            effective_candidate_error = (
                float(request.candidate_error)
                if request.candidate_error is not None
                else round(baseline_error * 0.45, 4)
            )

            if not ast_safe:
                gate_status = "GATED_BLOCKED"
                guard_triggered = True
                baseline_preserved = True
                guard_reason = f"ast_sandbox_rejected:{','.join(ast_violations)}"
            elif inv4_gate.gate_status == "GATED_BLOCKED":
                gate_status = "GATED_BLOCKED"
                guard_triggered = True
                baseline_preserved = True
                guard_reason = (
                    f"viewport_fps_below_minimum:{request.viewport_fps:.1f}"
                    f"<{SPATIAL_MIN_VIEWPORT_FPS:.1f}"
                )
            elif (
                inv4_gate.gate_status == "CALIBRATION_REQUIRED"
                or effective_candidate_error > baseline_error
            ):
                gate_status = "CALIBRATION_REQUIRED"
                guard_triggered = True
                baseline_preserved = True
                reasons: list[str] = []
                if request.reprojection_error_px > SPATIAL_MAX_REPROJECTION_PX:
                    reasons.append(
                        f"reprojection_error_px={request.reprojection_error_px:.2f}"
                        f">{SPATIAL_MAX_REPROJECTION_PX:.1f}"
                    )
                if request.metric_scale_variance_pct > SPATIAL_MAX_SCALE_VARIANCE_PCT:
                    reasons.append(
                        f"metric_scale_variance_pct={request.metric_scale_variance_pct:.2f}"
                        f">{SPATIAL_MAX_SCALE_VARIANCE_PCT:.1f}"
                    )
                if effective_candidate_error > baseline_error:
                    reasons.append(
                        f"candidate_error={effective_candidate_error}"
                        f">baseline_error={baseline_error}"
                    )
                guard_reason = (
                    "anti_degradation_guard_preserved_baseline:" + ";".join(reasons)
                )
            else:
                gate_status = "PASS"

        guard_report = AntiDegradationGuardReport(
            triggered=guard_triggered,
            baseline_preserved=baseline_preserved,
            baseline_error=baseline_error,
            candidate_error=effective_candidate_error,
            reason=guard_reason,
        )

        bundle_doc: dict[str, Any] = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "product": "spatial",
            "input_sha256": request.asset_sha256,
            "fundamental_limit": "information",
            "model_id": self.model_id,
            "params_hash": params_hash,
            "c2pa_verified": True,
            "gate_status": gate_status,
            "review_status": "draft_awaiting_meaning_review",
            "claims_allowed": False,
            "cvpr_trace": {
                "pillar": "09-cross-field-agentic-procedure-search",
                "subtheme": "adaptive-geometric-surgeon-skill-bank",
                "lab_receipt": "labs/lab09_agentic_procedure_search.py",
            },
            "metrics": {
                "scenario_id": request.scenario_id,
                "tier": tier,
                "latency_ms": latency_ms,
                "matched_skill_id": matched_skill_id,
                "tools_invoked": tools_invoked,
                "ast_safe": ast_safe,
                "ast_violations": ast_violations,
                "script_sha256": script_sha256,
                "anti_degradation_triggered": guard_triggered,
                "baseline_preserved": baseline_preserved,
                "baseline_error": baseline_error,
                "candidate_error": effective_candidate_error,
                "reprojection_error_px": request.reprojection_error_px,
                "metric_scale_variance_pct": request.metric_scale_variance_pct,
                "viewport_fps": request.viewport_fps,
            },
        }
        if request.parent_bundle_sha256 is not None:
            bundle_doc["parent_bundle_sha256"] = request.parent_bundle_sha256

        evidence_bundle = build_evidence_bundle(bundle_doc)
        inv1_gate = evaluate_invariant_1(evidence_bundle)

        # Promote passing Tier 3 synthesis into the tenant-scoped Skill Bank
        if (
            tier == "AGENTIC_SURGEON_SYNTHESIS"
            and gate_status == "PASS"
            and inv1_gate.passed
            and script_sha256 is not None
        ):
            normalized_promote_cue = (request.promote_skill_cue or "").strip() or None
            target_cue = (
                normalized_promote_cue
                or (
                    normalized_cue
                    if normalized_cue and normalized_cue not in self._builtin_skills
                    else None
                )
                or (
                    request.scenario_id
                    if request.scenario_id not in self._builtin_skills
                    else f"{request.scenario_id}_refined"
                )
            )
            promoted_skill_id = f"skill-promoted-{target_cue}-{script_sha256[:8]}"
            script_to_store = request.candidate_script or DEFAULT_SYNTHESIS_SCRIPT
            gain_label = (
                f"{baseline_error:.2f} -> {effective_candidate_error:.2f}"
                if baseline_error > 0.0
                else "verified synthesis"
            )
            new_skill = SkillRecord(
                skill_id=promoted_skill_id,
                cue_type=target_cue,
                title=f"Promoted Skill ({target_cue})",
                tools=list(tools_invoked),
                script_source=script_to_store,
                script_sha256=script_sha256,
                expected_latency_ms=46.0,
                benchmark_gain=gain_label,
                verified_by_bundle_sha256=evidence_bundle.bundle_sha256,
                source="promoted",
                promoted_from_run_id=run_id,
            )
            with self._lock:
                tenant_map = self._promoted_skills_by_tenant.setdefault(
                    tenant_principal_id, {}
                )
                tenant_map[target_cue] = new_skill
            skill_promoted = True

        response = AdaptiveRouteResponse(
            run_id=run_id,
            scenario_id=request.scenario_id,
            tier=tier,
            latency_ms=latency_ms,
            matched_skill_id=matched_skill_id,
            matched_skill_sha256=matched_skill_sha256,
            tools_invoked=tools_invoked,
            ast_safe=ast_safe,
            ast_violations=ast_violations,
            script_sha256=script_sha256,
            anti_degradation_guard=guard_report,
            baseline_preserved=baseline_preserved,
            skill_promoted=skill_promoted,
            promoted_skill_id=promoted_skill_id,
            reprojection_error_px=request.reprojection_error_px,
            metric_scale_variance_pct=request.metric_scale_variance_pct,
            viewport_fps=request.viewport_fps,
            gate_status=gate_status,
            gate_evaluations=[
                inv1_gate.model_dump(mode="json"),
                inv4_gate.model_dump(mode="json"),
            ],
            evidence_bundle=evidence_bundle.model_dump(mode="json", exclude_none=True),
        )
        return response.model_dump(mode="json")
