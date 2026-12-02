"""Unit tests for Wave 1 DeterministicDagOrchestrator and 6-pool MockVisionWorker + GPU seam."""

from __future__ import annotations

import pytest

from packages.core.crypto import sha256_bytes
from packages.core.invariants import evaluate_invariant_4
from packages.core.models import WorkerPool
from packages.orchestrator.dag import DagNode, DeterministicDagOrchestrator
from packages.workers.base import WorkerRequest
from packages.workers.factory import create_worker, get_worker_mode
from packages.workers.gpu_worker import GpuVisionWorker
from packages.workers.mock_worker import POOL_MODEL_IDS, MockVisionWorker


def test_mock_worker_covers_all_six_pools() -> None:
    worker = MockVisionWorker()
    input_sha = sha256_bytes(b"multi-pool-test-asset")
    pools: list[WorkerPool] = [
        "perception",
        "geometry",
        "generation",
        "vlm",
        "world_sim",
        "edge_tta",
    ]
    for pool in pools:
        res = worker.infer(
            WorkerRequest(
                pool=pool,
                input_sha256=input_sha,
                model_version=POOL_MODEL_IDS[pool],
                params={},
            )
        )
        assert res.pool == pool
        assert res.worker_mode == "mock"
        assert res.model_id == POOL_MODEL_IDS[pool]
        assert res.latency_ms >= 0.0
        assert isinstance(res.output, dict) and len(res.output) > 0


def test_gpu_worker_seam_raises_clear_error() -> None:
    worker = create_worker("gpu")
    assert isinstance(worker, GpuVisionWorker)
    req = WorkerRequest(
        pool="geometry",
        input_sha256=sha256_bytes(b"gpu-seam-test"),
        model_version="vggt-1.0",
        params={},
    )
    with pytest.raises(NotImplementedError, match="SIGHTLINE_WORKER_MODE=gpu"):
        worker.infer(req)

    with pytest.raises(ValueError, match="Invalid SIGHTLINE_WORKER_MODE"):
        get_worker_mode("tpu")


def test_dag_orchestrator_caches_by_input_model_and_params_and_always_runs_gates() -> None:
    worker = MockVisionWorker()
    orchestrator = DeterministicDagOrchestrator(worker)
    input_sha = sha256_bytes(b"dag-cache-test")
    gate_calls = 0

    def _gate(results: dict) -> list:
        nonlocal gate_calls
        gate_calls += 1
        m = results["geo"].output["metrics"]
        return [
            evaluate_invariant_4(
                reprojection_error_px=m["reprojection_error_px"],
                metric_scale_variance_pct=m["metric_scale_variance_pct"],
                viewport_fps=m["viewport_fps"],
            )
        ]

    nodes = [
        DagNode(
            node_id="geo",
            pool="geometry",
            model_version="vggt-1.0",
            params={"view_count": 24},
        )
    ]

    r1 = orchestrator.run_dag(
        input_sha256=input_sha,
        model_version="vggt-1.0",
        params={"view_count": 24},
        nodes=nodes,
        gate_check=_gate,
    )
    assert r1.cache_hit is False
    assert orchestrator.cache_misses == 1
    assert orchestrator.cache_hits == 0
    assert r1.all_gates_passed is True
    assert gate_calls == 1

    # Identical (input_sha256, model_version, params_hash) -> cache HIT, gate STILL runs
    r2 = orchestrator.run_dag(
        input_sha256=input_sha,
        model_version="vggt-1.0",
        params={"view_count": 24},
        nodes=nodes,
        gate_check=_gate,
    )
    assert r2.cache_hit is True
    assert r2.cache_key == r1.cache_key
    assert orchestrator.cache_hits == 1
    assert gate_calls == 2

    # Changed params -> cache MISS
    r3 = orchestrator.run_dag(
        input_sha256=input_sha,
        model_version="vggt-1.0",
        params={"view_count": 16},
        nodes=[DagNode(node_id="geo", pool="geometry", model_version="vggt-1.0", params={"view_count": 16})],
        gate_check=_gate,
    )
    assert r3.cache_hit is False
    assert orchestrator.cache_misses == 2

    # Unpinned input_sha256 -> Invariant 1 ValueError
    with pytest.raises(ValueError, match="Invariant 1 violation"):
        orchestrator.run_dag(
            input_sha256="not-a-sha",
            model_version="vggt-1.0",
            params={},
            nodes=nodes,
        )
