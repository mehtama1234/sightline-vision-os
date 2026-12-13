"""Deterministic Zero-GPU MockVisionWorker implementing all 8 distinct worker pools (6 from ADR-003, plus shield_guard and atlas_eo)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from packages.core.c2pa import sign_c2pa_manifest
from packages.core.invariants import (
    EDGE_MAX_TTA_DRIFT_SCORE,
    SHIELD_MAX_PERTURBATION_DRIFT,
    enforce_claim_gate,
    enforce_reflex_interlock,
    is_valid_normalized_bbox,
)
from packages.core.models import WorkerMode
from packages.workers.base import VisionWorker, WorkerRequest, WorkerResult

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "specs" / "fixtures"

POOL_MODEL_IDS: dict[str, str] = {
    "perception": "dinov2-large+sam2.1-hiera",
    "geometry": "vggt-1.0+gsplat-1.4+sam2.1",
    "generation": "flux-rectified-4step+attention-surgery-r2",
    "vlm": "qwen2.5-vl-72b+grpo-swap-verifier",
    "world_sim": "groot-n1-sys2+onnx-int4-reflex-50hz",
    "edge_tta": "prithvi-eo-int4+bounded-tta-v1",
    "shield_guard": "dino-jpeg-smooth+ocr-guard-v2",
    "atlas_eo": "prithvi-2.0+sar-optical-align-v2",
}


def _load_fixture(filename: str) -> dict[str, Any]:
    path = FIXTURES_DIR / filename
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


class MockVisionWorker(VisionWorker):
    """Offline zero-GPU worker backed by golden fixtures and live parameter-responsive logic."""

    mode: WorkerMode = "mock"

    def __init__(self, fixtures_dir: Path | None = None) -> None:
        self._fixtures_dir = fixtures_dir or FIXTURES_DIR

    def _fixture(self, filename: str) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads((self._fixtures_dir / filename).read_text(encoding="utf-8"))
        return loaded

    def infer(self, request: WorkerRequest) -> WorkerResult:
        dispatch = {
            "perception": self._infer_perception,
            "geometry": self._infer_geometry,
            "generation": self._infer_generation,
            "vlm": self._infer_vlm,
            "world_sim": self._infer_world_sim,
            "edge_tta": self._infer_edge_tta,
            "shield_guard": self._infer_shield_guard,
            "atlas_eo": self._infer_atlas_eo,
        }
        handler = dispatch[request.pool]
        return handler(request)

    def _infer_perception(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("spatial_warehouse_splat.json")
        enable_sam2 = bool(request.params.get("enable_sam2_segments", True))
        segments = list(fixture.get("segments", [])) if enable_sam2 else []
        return WorkerResult(
            pool="perception",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["perception"],
            latency_ms=42.0 if enable_sam2 else 12.0,
            fixture_source="spatial_warehouse_splat.json",
            output={
                "segments": segments,
                "sam2_enabled": enable_sam2,
                "encoder": "dinov2-large",
            },
        )

    def _infer_geometry(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("spatial_warehouse_splat.json")
        base_metrics = dict(fixture["metrics"])
        raw_view_count = request.params.get("view_count")
        view_count = int(raw_view_count if raw_view_count is not None else base_metrics["view_count"])

        # Genuine parameter-responsive geometry metrics: fewer views increase reprojection/scale error
        if request.params.get("reprojection_error_px") is not None:
            reproj_px = float(request.params["reprojection_error_px"])
        elif view_count >= 12:
            reproj_px = round(max(0.55, 0.94 * (24.0 / max(view_count, 12)) ** 0.35), 3)
        elif view_count >= 4:
            reproj_px = round(1.45 + (12 - view_count) * 0.12, 3)
        else:
            # Sparse 2-3 view reconstruction triggers Invariant 4 calibration warning
            reproj_px = round(2.85 + (4 - view_count) * 0.35, 3)

        if request.params.get("metric_scale_variance_pct") is not None:
            scale_var_pct = float(request.params["metric_scale_variance_pct"])
        elif view_count >= 8:
            scale_var_pct = round(max(0.9, 1.8 * (24.0 / max(view_count, 8)) ** 0.4), 3)
        elif view_count >= 4:
            scale_var_pct = round(3.2 + (8 - view_count) * 0.4, 3)
        else:
            scale_var_pct = round(5.8 + (4 - view_count) * 0.8, 3)

        if request.params.get("viewport_fps") is not None:
            viewport_fps = float(request.params["viewport_fps"])
        else:
            viewport_fps = float(base_metrics["viewport_fps"])

        splat_count = int(min(320_000, max(24_000, view_count * 6_166)))
        feedforward_ms = round(420.0 + view_count * 29.17, 1)
        splat_refine_s = round(3.8 + view_count * 0.317, 2)

        # Deterministic 3D point cloud preview derived from input_sha256 seed
        seed_int = int(request.input_sha256[:8], 16)
        point_cloud_preview: list[dict[str, Any]] = []
        palette = ["--sd-accent-1", "--sd-accent-2", "--sd-ink-muted"]
        for i in range(48):
            angle = ((seed_int + i * 37) % 360) * (math.pi / 180.0)
            radius = 0.6 + ((seed_int >> (i % 16)) & 0xF) * 0.14
            height = round(((i % 7) - 3) * 0.28, 3)
            point_cloud_preview.append(
                {
                    "x": round(math.cos(angle) * radius, 3),
                    "y": height,
                    "z": round(math.sin(angle) * radius + 2.2, 3),
                    "colorToken": palette[i % len(palette)],
                }
            )

        metrics = {
            "view_count": view_count,
            "feedforward_preview_ms": feedforward_ms,
            "splat_refine_s": splat_refine_s,
            "reprojection_error_px": reproj_px,
            "metric_scale_variance_pct": scale_var_pct,
            "viewport_fps": viewport_fps,
            "splat_count": splat_count,
        }
        return WorkerResult(
            pool="geometry",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["geometry"],
            latency_ms=feedforward_ms,
            fixture_source="spatial_warehouse_splat.json",
            output={
                "splat_uri": f"sightline://spatial/{request.input_sha256[:16]}/scene.splat",
                "metrics": metrics,
                "point_cloud_preview": point_cloud_preview,
            },
        )

    def _infer_generation(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("studio_product_shot_graph.json")
        steps = int(request.params.get("steps", 4))
        attention_mode = str(request.params.get("attention_mode", "attention_surgery_hybrid"))
        prompt = str(request.params.get("prompt", "Studio product shot"))
        baseline_steps = 50
        step_reduction_x = round(baseline_steps / max(steps, 1), 2)

        # Genuine latency calculation reflecting 4-step vs 50-step & attention surgery savings
        per_step_ms = 120.0 if attention_mode == "attention_surgery_hybrid" else 285.0
        inference_latency_ms = round(steps * per_step_ms, 1)
        video_compute_cut_x = 15.47 if attention_mode == "attention_surgery_hybrid" else 1.0

        generated_uri = f"sightline://studio/{request.input_sha256[:16]}/{steps}step-{attention_mode}.png"
        c2pa_manifest = sign_c2pa_manifest(
            asset_sha256=request.input_sha256,
            claim_generator=POOL_MODEL_IDS["generation"],
            actions=["c2pa.created", "sightline.rectified_flow_generate"],
            metadata={
                "steps_used": steps,
                "attention_mode": attention_mode,
                "prompt_len": len(prompt),
                "generated_uri": generated_uri,
            },
        )

        metrics = {
            "steps_used": steps,
            "baseline_steps": baseline_steps,
            "step_reduction_x": step_reduction_x,
            "inference_latency_ms": inference_latency_ms,
            "attention_mode": attention_mode,
            "video_compute_cut_x": video_compute_cut_x,
        }
        return WorkerResult(
            pool="generation",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["generation"],
            latency_ms=inference_latency_ms,
            fixture_source="studio_product_shot_graph.json",
            output={
                "generated_uri": generated_uri,
                "metrics": metrics,
                "guides": list(fixture.get("guides", [])),
                "c2pa_manifest": c2pa_manifest.model_dump(mode="json"),
                "c2pa_verified": True,
            },
        )

    def _infer_vlm(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("verify_medical_claim_bundle.json")
        raw_claims = list(fixture.get("grounded_claims", []))
        gated_claims = [
            enforce_claim_gate({**c, "claims_allowed": False}).model_dump(mode="json") for c in raw_claims
        ]
        grounded_count = sum(
            1
            for c in gated_claims
            if c["swap_test_pass"] and is_valid_normalized_bbox(c["bbox_norm"])
        )
        blocked_count = len(gated_claims) - grounded_count

        metrics = {
            "ttft_ms": float(fixture["metrics"]["ttft_ms"]),
            "total_claims": len(gated_claims),
            "grounded_candidates": grounded_count,
            "blocked_hallucinations": blocked_count,
        }
        return WorkerResult(
            pool="vlm",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["vlm"],
            latency_ms=float(fixture["metrics"]["ttft_ms"]),
            fixture_source="verify_medical_claim_bundle.json",
            output={
                "question": str(request.params.get("question", "")),
                "grounded_claims": gated_claims,
                "metrics": metrics,
            },
        )

    def _infer_world_sim(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("reflex_dual_speed_50hz_trace.json")
        frame_seq = int(request.params.get("frame_seq", 0))
        fault = request.params.get("fault")
        manual_reason = request.params.get("manual_safe_hold_reason")

        # Deterministic 50 Hz oscillation within nominal envelope unless a fault is injected
        sys1_ms = round(14.0 + (frame_seq % 5) * 0.65, 2)
        sys2_ms = round(118.0 + (frame_seq % 7) * 6.5, 2)
        tracking_error_mm = round(0.8 + (frame_seq % 4) * 0.15, 2)
        kinematic_ok = True

        if fault == "system1_latency":
            sys1_ms = 26.4
        elif fault == "system2_latency":
            sys2_ms = 245.0
        elif fault == "kinematic_bounds":
            kinematic_ok = False
            tracking_error_mm = 18.7

        frame = enforce_reflex_interlock(
            {
                "frame_seq": frame_seq,
                "timestamp_ms": round(frame_seq * 20.0, 2),
                "system1_latency_ms": sys1_ms,
                "system2_latency_ms": sys2_ms,
                "tracking_error_mm": tracking_error_mm,
                "safety_state": "NOMINAL",
                "kinematic_bounds_ok": kinematic_ok,
                "interlock_reason": None,
            },
            manual_safe_hold_reason=str(manual_reason) if manual_reason else None,
        )
        return WorkerResult(
            pool="world_sim",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["world_sim"],
            latency_ms=frame.system1_latency_ms,
            fixture_source="reflex_dual_speed_50hz_trace.json",
            output={
                "frame": frame.model_dump(mode="json"),
                "baseline_samples": list(fixture.get("telemetry_samples", [])),
            },
        )

    def _infer_edge_tta(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("edge_sar_event_tta_drift.json")
        modality = str(request.params.get("modality", fixture["metrics"]["modality"]))
        tta_drift_score = float(request.params.get("tta_drift_score", fixture["metrics"]["tta_drift_score"]))
        precision = str(request.params.get("quantization_precision", fixture["metrics"]["quantization_precision"]))
        accuracy_delta_pct = float(
            request.params.get("accuracy_delta_pct", fixture["metrics"]["accuracy_delta_pct"])
        )

        # Bounded online TTA: trigger automatic rollback if drift exceeds safe bound
        tta_rollback_triggered = tta_drift_score > EDGE_MAX_TTA_DRIFT_SCORE

        compression_map = {"FP32": 1.0, "FP16": 2.0, "FP8": 4.0, "INT4": 8.0, "FP4": 8.0}
        latency_map = {"FP32": 96.0, "FP16": 51.2, "FP8": 31.5, "INT4": 22.4, "FP4": 20.8}
        channel_map: dict[str, list[str]] = {
            "event_camera": ["positive_polarity_events", "negative_polarity_events", "microsecond_timestamps"],
            "sar_backscatter": ["VV_backscatter_db", "VH_backscatter_db", "coherence_phase"],
            "multispectral_earth": ["B02_blue", "B03_green", "B04_red", "B08_nir", "B11_swir1", "B12_swir2"],
            "pathology_wsi": ["hematoxylin_stain", "eosin_stain", "nuclei_density_tile"],
        }

        npu_latency_ms = float(latency_map.get(precision, 22.4))
        metrics: dict[str, Any] = {
            "modality": modality,
            "tta_drift_score": round(tta_drift_score, 4),
            "tta_rollback_triggered": tta_rollback_triggered,
            "quantization_precision": precision,
            "accuracy_delta_pct": round(accuracy_delta_pct, 4),
            "npu_latency_ms": npu_latency_ms,
            "weight_compression_x": compression_map.get(precision, 1.0),
        }
        return WorkerResult(
            pool="edge_tta",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["edge_tta"],
            latency_ms=npu_latency_ms,
            fixture_source="edge_sar_event_tta_drift.json",
            output={
                "metrics": metrics,
                "channels": channel_map.get(modality, ["raw_sensor_channel"]),
            },
        )

    def _infer_shield_guard(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("v2/shield_prompt_injection_quarantine.json")
        is_quarantine_fixture = request.input_sha256 == fixture["input_sha256"]

        override_drift = request.params.get("perturbation_cosine_drift")
        override_hidden = request.params.get("hidden_prompt_detections")
        override_c2pa = request.params.get("c2pa_tamper_detected")

        if override_drift is not None:
            drift = float(override_drift)
        elif is_quarantine_fixture:
            drift = float(fixture["metrics"]["perturbation_cosine_drift"])
        else:
            drift = 0.031

        if override_hidden is not None:
            hidden = int(override_hidden)
        elif is_quarantine_fixture:
            hidden = int(fixture["metrics"]["hidden_prompt_detections"])
        else:
            hidden = 0

        if override_c2pa is not None:
            c2pa_tamper = bool(override_c2pa)
        elif is_quarantine_fixture:
            c2pa_tamper = bool(fixture["metrics"]["c2pa_tamper_detected"])
        else:
            c2pa_tamper = False

        triggered = (
            drift > SHIELD_MAX_PERTURBATION_DRIFT or hidden > 0 or c2pa_tamper
        )
        quarantine_bboxes: list[list[float]] = (
            list(fixture.get("quarantine_bboxes", [[0.02, 0.01, 0.98, 0.11]]))
            if triggered
            else []
        )

        metrics: dict[str, Any] = {
            "perturbation_cosine_drift": round(drift, 5),
            "hidden_prompt_detections": hidden,
            "c2pa_tamper_detected": c2pa_tamper,
            "policy_profile": str(request.params.get("policy_profile", "strict")),
            "inspection_latency_ms": 18.4,
        }
        return WorkerResult(
            pool="shield_guard",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["shield_guard"],
            latency_ms=18.4,
            fixture_source="v2/shield_prompt_injection_quarantine.json",
            output={
                "metrics": metrics,
                "quarantine_bboxes": quarantine_bboxes,
            },
        )

    def _infer_atlas_eo(self, request: WorkerRequest) -> WorkerResult:
        fixture = self._fixture("v2/atlas_earth_obs_change.json")
        base_metrics = dict(fixture["metrics"])
        modality = str(request.params.get("modality", base_metrics["modality"]))
        bands = list(request.params.get("bands") or base_metrics["bands"])

        rad_err = float(
            request.params["radiometric_calibration_error_pct"]
            if request.params.get("radiometric_calibration_error_pct") is not None
            else base_metrics["radiometric_calibration_error_pct"]
        )
        cross_band = float(
            request.params["cross_band_agreement_score"]
            if request.params.get("cross_band_agreement_score") is not None
            else base_metrics["cross_band_agreement_score"]
        )
        reg_px = float(
            request.params["geo_or_scale_registration_px"]
            if request.params.get("geo_or_scale_registration_px") is not None
            else base_metrics["geo_or_scale_registration_px"]
        )
        cloud_pct = float(
            request.params["cloud_cover_pct"]
            if request.params.get("cloud_cover_pct") is not None
            else base_metrics.get("cloud_cover_pct", 8.4)
        )

        metrics: dict[str, Any] = {
            "modality": modality,
            "bands": bands,
            "radiometric_calibration_error_pct": round(rad_err, 4),
            "cross_band_agreement_score": round(cross_band, 4),
            "geo_or_scale_registration_px": round(reg_px, 4),
            "cloud_cover_pct": round(cloud_pct, 2),
            "change_area_km2": float(base_metrics.get("change_area_km2", 14.82)),
        }
        return WorkerResult(
            pool="atlas_eo",
            worker_mode="mock",
            model_id=POOL_MODEL_IDS["atlas_eo"],
            latency_ms=64.2,
            fixture_source="v2/atlas_earth_obs_change.json",
            output={
                "metrics": metrics,
                "change_polygons": list(fixture.get("change_polygons", [])),
            },
        )

