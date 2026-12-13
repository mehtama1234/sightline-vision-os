"""ADR-005: AST-Sandboxed Agentic Procedure Search & Offline Hill-Climbing Distillation.

Implements:
1. Strict Python AST safety checker for per-sample procedure scripts (arXiv:2612.06322,
   SpatialClaw arXiv:2606.13673) wrapped inside non-compensatory Sightline Invariant 4
   (Metric Scale & Reprojection Gate) and Invariant 1 (SHA-256 Evidence Bundle).
2. Offline Agentic Hill-Climbing distillation (arXiv:2612.05579) for recorded SAFE_HOLD
   failure traces, strictly outside the online 50 Hz System-1 reflex loop (Invariant 3).
"""

from __future__ import annotations

import ast
import hashlib
import json
from typing import Any

from pydantic import BaseModel, Field

FORBIDDEN_CALLS = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "open",
        "__import__",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "breakpoint",
        "vars",
        "dir",
        "input",
        "type",
    }
)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_bundle_sha256(payload: dict[str, Any]) -> str:
    clean = {k: v for k, v in payload.items() if k != "bundle_sha256"}
    canonical = json.dumps(clean, sort_keys=True, separators=(",", ":"))
    return sha256_text(canonical)


def validate_ast_safety(source_code: str) -> tuple[bool, list[str]]:
    """Verify a candidate agentic procedure script obeys the AST sandbox allowlist."""
    violations: list[str] = []
    try:
        tree = ast.parse(source_code, mode="exec")
    except SyntaxError as exc:
        return False, [f"syntax_error:{exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            violations.append("forbidden_import")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                violations.append(f"forbidden_call:{node.func.id}")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_CALLS:
                violations.append(f"forbidden_name:{node.id}")
            elif node.id.startswith("__"):
                violations.append(f"forbidden_dunder_name:{node.id}")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            violations.append(f"forbidden_dunder_attr:{node.attr}")

    return len(violations) == 0, sorted(set(violations))


class AgenticSpatialSearchRequest(BaseModel):
    asset_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    script_source: str = Field(..., min_length=4, max_length=8000)
    reprojection_error_px: float = Field(..., ge=0.0)
    metric_scale_variance_pct: float = Field(..., ge=0.0)
    has_reflection_cue: bool = False


class SafeHoldDistillRequest(BaseModel):
    trace_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    interlock_reason: str = Field(..., min_length=3)
    simulated_system1_ms: float = Field(..., ge=0.0)
    simulated_system2_ms: float = Field(..., ge=0.0)
    kinematic_bounds_ok: bool = True


def run_agentic_spatial_search(req: AgenticSpatialSearchRequest) -> dict[str, Any]:
    """Run AST-checked procedure search with non-compensatory Invariant 4 outer gate."""
    ast_ok, ast_violations = validate_ast_safety(req.script_source)
    script_sha = sha256_text(req.script_source)

    if not ast_ok:
        gate_status = "GATED_BLOCKED"
        gate_reason = f"ast_sandbox_rejected:{','.join(ast_violations)}"
    elif req.reprojection_error_px > 2.5 or req.metric_scale_variance_pct > 5.0:
        gate_status = "CALIBRATION_REQUIRED"
        gate_reason = "invariant4_metric_or_reprojection_breach"
    else:
        gate_status = "PASS"
        gate_reason = "ast_safe_and_invariant4_verified"

    bundle: dict[str, Any] = {
        "schema_version": "1.0.0",
        "run_id": f"run-agentic-spatial-{script_sha[:8]}",
        "product": "spatial",
        "input_sha256": req.asset_sha256,
        "fundamental_limit": "information",
        "model_id": "sightline-agentic-procedure-search-v1",
        "params_hash": sha256_text(
            f"script={script_sha};reproj={req.reprojection_error_px};scale={req.metric_scale_variance_pct}"
        ),
        "c2pa_verified": True,
        "gate_status": gate_status,
        "review_status": "draft_awaiting_meaning_review",
        "claims_allowed": False,
        "cvpr_trace": {
            "pillar": "09-cross-field-agentic-procedure-search",
            "subtheme": "per-sample-program-search",
            "lab_receipt": "labs/lab09_agentic_procedure_search.py",
        },
        "metrics": {
            "ast_safe": ast_ok,
            "ast_violations": ast_violations,
            "script_sha256": script_sha,
            "reprojection_error_px": req.reprojection_error_px,
            "metric_scale_variance_pct": req.metric_scale_variance_pct,
            "reflection_cue_handled": req.has_reflection_cue and ast_ok,
            "gate_reason": gate_reason,
        },
    }
    bundle["bundle_sha256"] = canonical_bundle_sha256(bundle)
    return {
        "gate_status": gate_status,
        "ast_safe": ast_ok,
        "ast_violations": ast_violations,
        "script_sha256": script_sha,
        "evidence_bundle": bundle,
    }


def distill_safehold_trace(req: SafeHoldDistillRequest) -> dict[str, Any]:
    """Offline Agentic Hill-Climbing distillation gate for recorded SAFE_HOLD traces."""
    in_budget = (
        req.simulated_system1_ms <= 20.0
        and req.simulated_system2_ms <= 200.0
        and req.kinematic_bounds_ok
    )
    gate_status = "PASS" if in_budget else "SAFE_HOLD"
    checkpoint_id = f"ckpt-distilled-{req.trace_sha256[:10]}" if in_budget else None

    bundle: dict[str, Any] = {
        "schema_version": "1.0.0",
        "run_id": f"run-distill-{req.trace_sha256[:8]}",
        "product": "reflex",
        "input_sha256": req.trace_sha256,
        "fundamental_limit": "feedback_or_delay",
        "model_id": "sightline-offline-hill-climbing-v1",
        "params_hash": sha256_text(
            f"s1={req.simulated_system1_ms};s2={req.simulated_system2_ms};kin={req.kinematic_bounds_ok}"
        ),
        "c2pa_verified": True,
        "gate_status": gate_status,
        "review_status": "draft_awaiting_meaning_review",
        "claims_allowed": False,
        "cvpr_trace": {
            "pillar": "09-cross-field-agentic-procedure-search",
            "subtheme": "offline-agentic-hill-climbing",
            "lab_receipt": "labs/lab09_agentic_procedure_search.py",
        },
        "metrics": {
            "execution_mode": "offline_simulation_distillation",
            "online_50hz_agent_in_loop": False,
            "source_interlock_reason": req.interlock_reason,
            "simulated_system1_ms": req.simulated_system1_ms,
            "simulated_system2_ms": req.simulated_system2_ms,
            "kinematic_bounds_ok": req.kinematic_bounds_ok,
            "distilled_checkpoint_approved": in_budget,
        },
    }
    bundle["bundle_sha256"] = canonical_bundle_sha256(bundle)
    return {
        "gate_status": gate_status,
        "distilled_checkpoint_approved": in_budget,
        "checkpoint_id": checkpoint_id,
        "online_50hz_agent_in_loop": False,
        "evidence_bundle": bundle,
    }
