"""Deterministic DAG Orchestrator cached by (input_sha256, model_version, params_hash)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from packages.core.crypto import compute_params_hash, is_valid_sha256
from packages.core.models import GateEvaluation, WorkerPool
from packages.workers.base import VisionWorker, WorkerRequest, WorkerResult

CacheKey = tuple[str, str, str]


@dataclass(frozen=True)
class DagNode:
    """Single stage in a deterministic product DAG."""

    node_id: str
    pool: WorkerPool
    model_version: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class DagExecutionResult:
    """Structured result of running a product DAG with cache and gate telemetry."""

    cache_key: CacheKey
    cache_hit: bool
    node_results: dict[str, WorkerResult]
    gate_evaluations: list[GateEvaluation]
    all_gates_passed: bool


class DeterministicDagOrchestrator:
    """Runs product DAGs with content-addressed caching and non-compensatory gate enforcement."""

    def __init__(self, worker: VisionWorker) -> None:
        self._worker = worker
        self._cache: dict[CacheKey, dict[str, WorkerResult]] = {}
        self.cache_hits: int = 0
        self.cache_misses: int = 0

    @property
    def worker_mode(self) -> str:
        """Expose the configured backend mode for safety-boundary validation."""
        return self._worker.mode

    @property
    def worker(self) -> VisionWorker:
        return self._worker

    def clear_cache(self) -> None:
        self._cache.clear()
        self.cache_hits = 0
        self.cache_misses = 0

    def run_dag(
        self,
        *,
        input_sha256: str,
        model_version: str,
        params: dict[str, Any],
        nodes: list[DagNode],
        gate_check: Callable[[dict[str, WorkerResult]], list[GateEvaluation]] | None = None,
        use_cache: bool = True,
    ) -> DagExecutionResult:
        """Execute a DAG, caching worker outputs by (input_sha256, model_version, params_hash)."""
        if not is_valid_sha256(input_sha256):
            raise ValueError(f"Invariant 1 violation: unpinned input_sha256={input_sha256!r}")

        params_hash = compute_params_hash(params)
        cache_key: CacheKey = (input_sha256, model_version, params_hash)

        if use_cache and cache_key in self._cache:
            self.cache_hits += 1
            node_results = self._cache[cache_key]
            cache_hit = True
        else:
            self.cache_misses += 1
            node_results = {}
            for node in nodes:
                req = WorkerRequest(
                    pool=node.pool,
                    input_sha256=input_sha256,
                    model_version=node.model_version,
                    params=node.params,
                )
                node_results[node.node_id] = self._worker.infer(req)
            if use_cache:
                self._cache[cache_key] = node_results
            cache_hit = False

        # Non-compensatory Trust/Safety Gates ALWAYS execute (never bypassed by cache hits)
        gate_evaluations = gate_check(node_results) if gate_check is not None else []
        all_gates_passed = all(g.passed for g in gate_evaluations)

        return DagExecutionResult(
            cache_key=cache_key,
            cache_hit=cache_hit,
            node_results=node_results,
            gate_evaluations=gate_evaluations,
            all_gates_passed=all_gates_passed,
        )
