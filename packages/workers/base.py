"""Uniform VisionWorker interface shared across all 6 Sightline Vision OS worker pools."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from packages.core.models import SHA256Str, WorkerMode, WorkerPool


class WorkerRequest(BaseModel):
    """Standardized input passed to any VisionWorker pool."""

    pool: WorkerPool
    input_sha256: SHA256Str
    model_version: str = Field(min_length=2)
    params: dict[str, Any] = Field(default_factory=dict)


class WorkerResult(BaseModel):
    """Standardized deterministic output returned by any VisionWorker pool."""

    pool: WorkerPool
    worker_mode: WorkerMode
    model_id: str
    latency_ms: float = Field(ge=0.0)
    output: dict[str, Any] = Field(default_factory=dict)
    fixture_source: str | None = None


class VisionWorker(ABC):
    """Abstract interface implemented by MockVisionWorker and GPU backend adapters."""

    mode: WorkerMode

    @abstractmethod
    def infer(self, request: WorkerRequest) -> WorkerResult:
        """Execute inference for the requested worker pool."""
