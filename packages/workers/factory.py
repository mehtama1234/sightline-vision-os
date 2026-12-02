"""Worker factory switching between MockVisionWorker and GpuVisionWorker via SIGHTLINE_WORKER_MODE."""

from __future__ import annotations

import os
from typing import cast

from packages.core.models import WorkerMode
from packages.workers.base import VisionWorker
from packages.workers.gpu_worker import GpuVisionWorker
from packages.workers.mock_worker import MockVisionWorker


def get_worker_mode(explicit_mode: str | None = None) -> WorkerMode:
    """Resolve and validate SIGHTLINE_WORKER_MODE (default: 'mock')."""
    raw = (explicit_mode if explicit_mode is not None else os.environ.get("SIGHTLINE_WORKER_MODE", "mock")).strip().lower()
    if raw not in ("mock", "gpu"):
        raise ValueError(
            f"Invalid SIGHTLINE_WORKER_MODE={raw!r}. Expected 'mock' or 'gpu'."
        )
    return cast(WorkerMode, raw)


def create_worker(mode: str | None = None) -> VisionWorker:
    """Instantiate the configured VisionWorker backend."""
    resolved = get_worker_mode(mode)
    if resolved == "mock":
        return MockVisionWorker()
    return GpuVisionWorker()
