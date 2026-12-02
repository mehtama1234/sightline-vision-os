"""Clean GPU worker seam activated via SIGHTLINE_WORKER_MODE=gpu (ADR-003)."""

from __future__ import annotations

from packages.core.models import WorkerMode
from packages.workers.base import VisionWorker, WorkerRequest, WorkerResult

GPU_BACKEND_MAP: dict[str, str] = {
    "perception": "DINOv2 / SAM 2 CUDA worker",
    "geometry": "VGGT / gsplat CUDA worker",
    "generation": "FLUX 4-Step Rectified Flow / Attention Surgery DiT CUDA worker",
    "vlm": "vLLM Qwen2.5-VL multimodal CUDA worker",
    "world_sim": "NVIDIA Cosmos / GR00T-N1 TensorRT worker",
    "edge_tta": "ONNX Runtime / TensorRT INT4 NPU worker",
}


class GpuVisionWorker(VisionWorker):
    """Production GPU adapter seam raising a clear error when no GPU backend is attached."""

    mode: WorkerMode = "gpu"

    def infer(self, request: WorkerRequest) -> WorkerResult:
        backend = GPU_BACKEND_MAP.get(request.pool, f"{request.pool} GPU worker")
        raise NotImplementedError(
            f"SIGHTLINE_WORKER_MODE=gpu requested {backend} for pool={request.pool!r}, "
            "but no GPU backend endpoint is attached in this environment. "
            "Set SIGHTLINE_WORKER_MODE=mock for deterministic zero-GPU offline execution."
        )
