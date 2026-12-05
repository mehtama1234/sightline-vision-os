"""Startup and adapter-registry tests for the separate GPU worker process."""

import signal
import tomllib
from pathlib import Path
from threading import Event

from packages.workers import gpu_worker_process
from packages.workers.gpu_worker_process import (
    GPU_ADAPTER_ENTRYPOINT_GROUP,
    GpuWorkerProcessConfig,
    load_provider_adapter,
)
from packages.workers.job_contract import GpuJobSpec


def _environment() -> dict[str, str]:
    return {
        "SIGHTLINE_GPU_QUEUE_URL": "https://queue.example.test",
        "SIGHTLINE_GPU_WORKER_TOKEN": "worker-secret",
        "SIGHTLINE_GPU_PROVIDER_ADAPTER": "test-adapter",
    }


def test_worker_config_requires_scoped_credentials_and_bounds_loop_settings() -> None:
    config = GpuWorkerProcessConfig.from_environment(_environment())
    assert config.queue_url == "https://queue.example.test"
    assert config.adapter_name == "test-adapter"
    assert config.lease_seconds == 60
    assert config.idle_poll_seconds == 0.5
    assert "worker-secret" not in repr(config)

    missing_token = _environment()
    missing_token.pop("SIGHTLINE_GPU_WORKER_TOKEN")
    try:
        GpuWorkerProcessConfig.from_environment(missing_token)
    except ValueError as exc:
        assert "SIGHTLINE_GPU_WORKER_TOKEN" in str(exc)
        assert "worker-secret" not in str(exc)
    else:
        raise AssertionError("Worker startup must require a scoped credential.")

    invalid_lease = {**_environment(), "SIGHTLINE_GPU_WORKER_LEASE_SECONDS": "5"}
    try:
        GpuWorkerProcessConfig.from_environment(invalid_lease)
    except ValueError as exc:
        assert "between 6 and 3600" in str(exc)
    else:
        raise AssertionError("Worker lease configuration must be bounded.")


def test_provider_adapter_loads_from_one_installed_entry_point(monkeypatch) -> None:
    class Adapter:
        def execute(
            self,
            job: GpuJobSpec,
            *,
            timeout_seconds: int,
            cancellation_event: Event,
        ) -> None:
            return None

    class EntryPoint:
        name = "test-adapter"

        def load(self):
            return Adapter

    observed_group: list[str] = []

    def installed(*, group: str):
        observed_group.append(group)
        return [EntryPoint()]

    monkeypatch.setattr(gpu_worker_process, "entry_points", installed)
    adapter = load_provider_adapter("test-adapter")
    assert callable(adapter.execute)
    assert observed_group == [GPU_ADAPTER_ENTRYPOINT_GROUP]


def test_provider_adapter_registry_fails_closed_on_missing_or_duplicate_entries(monkeypatch) -> None:
    class EntryPoint:
        name = "test-adapter"

        def load(self):
            return lambda: object()

    monkeypatch.setattr(gpu_worker_process, "entry_points", lambda **_kwargs: [])
    try:
        load_provider_adapter("test-adapter")
    except RuntimeError as exc:
        assert "not registered exactly once" in str(exc)
    else:
        raise AssertionError("Missing provider must fail worker startup.")

    monkeypatch.setattr(
        gpu_worker_process,
        "entry_points",
        lambda **_kwargs: [EntryPoint(), EntryPoint()],
    )
    try:
        load_provider_adapter("test-adapter")
    except RuntimeError as exc:
        assert "not registered exactly once" in str(exc)
    else:
        raise AssertionError("Duplicate provider names must fail worker startup.")

    monkeypatch.setattr(gpu_worker_process, "entry_points", lambda **_kwargs: [EntryPoint()])
    try:
        load_provider_adapter("test-adapter")
    except RuntimeError as exc:
        assert "incompatible implementation" in str(exc)
    else:
        raise AssertionError("Incompatible provider objects must fail worker startup.")


def test_worker_process_is_installed_as_its_own_console_command() -> None:
    pyproject = Path(__file__).parents[2] / "pyproject.toml"
    configuration = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    assert configuration["project"]["scripts"]["sightline-gpu-worker"] == (
        "packages.workers.gpu_worker_process:main"
    )


def test_worker_main_wires_credentials_adapter_graceful_signal_and_cleanup(monkeypatch) -> None:
    for key, value in _environment().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SIGHTLINE_GPU_WORKER_LEASE_SECONDS", "30")
    monkeypatch.setenv("SIGHTLINE_GPU_WORKER_IDLE_POLL_SECONDS", "0.2")

    class Queue:
        closed = False

        def close(self) -> None:
            self.closed = True

    class Runner:
        def __init__(self, queue, adapter, *, lease_seconds: int) -> None:
            assert queue is queue_client
            assert adapter is adapter_instance
            assert lease_seconds == 30

        def run_forever(self, stop_signal, *, idle_poll_seconds: float) -> int:
            assert idle_poll_seconds == 0.2
            assert not stop_signal.is_set()
            return 1

    queue_client = Queue()
    adapter_instance = object()
    monkeypatch.setattr(
        gpu_worker_process,
        "load_provider_adapter",
        lambda _name: adapter_instance,
    )
    monkeypatch.setattr(
        gpu_worker_process,
        "HttpGpuQueueClient",
        lambda _url, _token: queue_client,
    )
    monkeypatch.setattr(gpu_worker_process, "GpuJobRunner", Runner)
    original_sigint = signal.getsignal(signal.SIGINT)
    original_sigterm = signal.getsignal(signal.SIGTERM)

    gpu_worker_process.main()
    assert queue_client.closed
    assert signal.getsignal(signal.SIGINT) == original_sigint
    assert signal.getsignal(signal.SIGTERM) == original_sigterm
