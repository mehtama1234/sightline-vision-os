"""Separate process entrypoint for an installed GPU provider adapter.

The worker is a different process and package entrypoint from the API/Reflex
runtime. It fails closed unless a trusted installed adapter and scoped worker
credential are configured.
"""

from __future__ import annotations

import os
import signal
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from threading import Event
from types import FrameType
from typing import Any, cast

from packages.workers.gpu_job_runner import (
    GpuJobRunner,
    GpuProviderAdapter,
    HttpGpuQueueClient,
)

GPU_ADAPTER_ENTRYPOINT_GROUP = "sightline.gpu_provider_adapters"


@dataclass(frozen=True)
class GpuWorkerProcessConfig:
    queue_url: str
    worker_token: str = field(repr=False)
    adapter_name: str
    lease_seconds: int
    idle_poll_seconds: float

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> GpuWorkerProcessConfig:
        values = os.environ if environ is None else environ

        def required(name: str) -> str:
            value = values.get(name, "")
            if not value or value.strip() != value:
                raise ValueError(f"{name} must be configured as a non-empty exact value.")
            return value

        try:
            lease_seconds = int(values.get("SIGHTLINE_GPU_WORKER_LEASE_SECONDS", "60"))
            idle_poll_seconds = float(values.get("SIGHTLINE_GPU_WORKER_IDLE_POLL_SECONDS", "0.5"))
        except ValueError as exc:
            raise ValueError("GPU worker timing configuration must be numeric.") from exc
        if not 6 <= lease_seconds <= 3600:
            raise ValueError("Independent GPU workers require a lease between 6 and 3600 seconds.")
        if not 0.05 <= idle_poll_seconds <= 60.0:
            raise ValueError("GPU worker idle polling must be between 0.05 and 60 seconds.")
        return cls(
            queue_url=required("SIGHTLINE_GPU_QUEUE_URL"),
            worker_token=required("SIGHTLINE_GPU_WORKER_TOKEN"),
            adapter_name=required("SIGHTLINE_GPU_PROVIDER_ADAPTER"),
            lease_seconds=lease_seconds,
            idle_poll_seconds=idle_poll_seconds,
        )


def load_provider_adapter(name: str) -> GpuProviderAdapter:
    """Load exactly one adapter factory installed by a trusted Python package."""
    if not name or name.strip() != name:
        raise ValueError("GPU provider adapter name must be a non-empty exact value.")
    matches = [
        candidate
        for candidate in entry_points(group=GPU_ADAPTER_ENTRYPOINT_GROUP)
        if candidate.name == name
    ]
    if len(matches) != 1:
        raise RuntimeError("Configured GPU provider adapter is not registered exactly once.")
    factory = matches[0].load()
    if not callable(factory):
        raise RuntimeError("GPU provider adapter entry point must expose a zero-argument factory.")
    adapter = factory()
    if not callable(getattr(adapter, "execute", None)):
        raise RuntimeError("GPU provider adapter factory returned an incompatible implementation.")
    return cast(GpuProviderAdapter, adapter)


def main() -> None:
    """Run the worker until SIGINT/SIGTERM, without logging credentials or provider errors."""
    try:
        config = GpuWorkerProcessConfig.from_environment()
        adapter = load_provider_adapter(config.adapter_name)
        queue = HttpGpuQueueClient(config.queue_url, config.worker_token)
        runner = GpuJobRunner(
            queue,
            adapter,
            lease_seconds=config.lease_seconds,
        )
    except Exception as exc:
        raise SystemExit(f"GPU worker startup failed ({type(exc).__name__}).") from None

    stop_signal = Event()
    previous_handlers: dict[
        signal.Signals,
        Callable[[int, FrameType | None], Any] | int | None,
    ] = {}

    def request_stop(_signum: int, _frame: object) -> None:
        stop_signal.set()

    for signum in (signal.Signals.SIGINT, signal.Signals.SIGTERM):
        previous_handlers[signum] = signal.signal(signum, request_stop)
    try:
        runner.run_forever(
            stop_signal,
            idle_poll_seconds=config.idle_poll_seconds,
        )
    except Exception as exc:
        # Avoid an unhandled exception traceback that might include a provider URL or secret.
        raise SystemExit(f"GPU worker stopped after an operation failure ({type(exc).__name__}).") from None
    finally:
        queue.close()
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    main()
