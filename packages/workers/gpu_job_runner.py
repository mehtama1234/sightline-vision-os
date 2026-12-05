"""Isolated worker-process seam for provider-neutral durable GPU jobs.

This module is intentionally separate from ``VisionWorker`` and Reflex. It only
accepts leased, hash-pinned jobs from the authenticated queue API and delegates
execution to an injected provider adapter.
"""

from __future__ import annotations

from threading import Event, Thread
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from packages.workers.job_contract import GpuJobSpec
from packages.workers.sqlite_job_ledger import GpuJobReservation


class GpuQueueClient(Protocol):
    """Authenticated queue operations needed by a worker process."""

    def claim(self, *, lease_seconds: int) -> GpuJobReservation | None: ...

    def finish(
        self, *, job_id: UUID, lease_token: UUID, succeeded: bool
    ) -> GpuJobReservation: ...

    def lease_is_active(self, *, job_id: UUID, lease_token: UUID) -> bool: ...


class GpuProviderAdapter(Protocol):
    """Provider implementation contract; timeout must bound remote execution."""

    def execute(
        self,
        job: GpuJobSpec,
        *,
        timeout_seconds: int,
        cancellation_event: Event,
    ) -> None: ...


class WorkerStopSignal(Protocol):
    """Event-like signal used by a separate worker process for graceful shutdown."""

    def is_set(self) -> bool: ...

    def wait(self, timeout: float | None = None) -> bool: ...


class HttpGpuQueueClient:
    """Bearer-authenticated client for the existing GPU claim/finish endpoints."""

    def __init__(
        self,
        base_url: str,
        bearer_token: str,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("GPU queue URL must be an HTTP(S) origin without embedded credentials or query data.")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("GPU queue credentials require HTTPS outside loopback development.")
        if not bearer_token or bearer_token.strip() != bearer_token:
            raise ValueError("GPU worker bearer credential must be a non-empty exact string.")
        self._base_url = base_url.rstrip("/")
        self._authorization = f"Bearer {bearer_token}"
        self._client = client or httpx.Client(timeout=httpx.Timeout(15.0, connect=3.0))
        self._owns_client = client is None

    def claim(self, *, lease_seconds: int) -> GpuJobReservation | None:
        response = self._client.post(
            f"{self._base_url}/v1/internal/gpu/jobs/claim",
            headers={"Authorization": self._authorization},
            json={"lease_seconds": lease_seconds},
        )
        response.raise_for_status()
        payload = response.json()
        return GpuJobReservation.model_validate(payload) if payload is not None else None

    def finish(
        self, *, job_id: UUID, lease_token: UUID, succeeded: bool
    ) -> GpuJobReservation:
        response = self._client.post(
            f"{self._base_url}/v1/internal/gpu/jobs/{job_id}/finish",
            headers={"Authorization": self._authorization},
            json={"lease_token": str(lease_token), "succeeded": succeeded},
        )
        response.raise_for_status()
        return GpuJobReservation.model_validate(response.json())

    def lease_is_active(self, *, job_id: UUID, lease_token: UUID) -> bool:
        response = self._client.post(
            f"{self._base_url}/v1/internal/gpu/jobs/{job_id}/lease/check",
            headers={"Authorization": self._authorization},
            json={"lease_token": str(lease_token)},
            timeout=3.0,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("active"), bool):
            raise RuntimeError("GPU queue returned an invalid lease status.")
        return bool(payload["active"])

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


class GpuJobRunner:
    """Claim and execute at most one leased job without entering the API/Reflex loop."""

    def __init__(
        self,
        queue: GpuQueueClient,
        adapter: GpuProviderAdapter,
        *,
        lease_seconds: int = 60,
        lease_safety_margin_seconds: int = 5,
    ) -> None:
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("GPU worker lease must be between 1 and 3600 seconds.")
        if not 0 <= lease_safety_margin_seconds < lease_seconds:
            raise ValueError("GPU worker lease safety margin must be shorter than its lease.")
        self._queue = queue
        self._adapter = adapter
        self._lease_seconds = lease_seconds
        self._execution_timeout_seconds = lease_seconds - lease_safety_margin_seconds

    def run_once(self) -> GpuJobReservation | None:
        """Claim one job, execute it within the lease budget, and record its outcome."""
        reservation = self._queue.claim(lease_seconds=self._lease_seconds)
        if reservation is None:
            return None
        if reservation.status != "leased" or reservation.lease_token is None:
            raise RuntimeError("GPU queue returned a reservation without an active lease.")
        lease_token = reservation.lease_token
        try:
            lease_is_active = self._queue.lease_is_active(
                job_id=reservation.job.job_id,
                lease_token=lease_token,
            )
        except Exception:
            return None
        if not lease_is_active:
            try:
                return self._queue.finish(
                    job_id=reservation.job.job_id,
                    lease_token=lease_token,
                    succeeded=False,
                )
            except Exception:
                return None

        cancellation_event = Event()
        execution_finished = Event()

        def watch_lease() -> None:
            while not execution_finished.is_set():
                try:
                    if not self._queue.lease_is_active(
                        job_id=reservation.job.job_id,
                        lease_token=lease_token,
                    ):
                        cancellation_event.set()
                        return
                except Exception:
                    # Loss of lease visibility must stop cooperative provider work.
                    cancellation_event.set()
                    return
                if execution_finished.wait(1.0):
                    return

        watcher = Thread(target=watch_lease, name="gpu-lease-watch", daemon=True)
        watcher.start()
        try:
            self._adapter.execute(
                reservation.job,
                timeout_seconds=self._execution_timeout_seconds,
                cancellation_event=cancellation_event,
            )
        except Exception:
            # The ledger owns retry bounds, lease cleanup, and terminal failure.
            # Provider exception text is deliberately not copied into job records.
            execution_finished.set()
            if cancellation_event.is_set():
                return self._queue.finish(
                    job_id=reservation.job.job_id,
                    lease_token=lease_token,
                    succeeded=False,
                )
            return self._queue.finish(
                job_id=reservation.job.job_id,
                lease_token=lease_token,
                succeeded=False,
            )
        finally:
            execution_finished.set()
            watcher.join(timeout=3.1)
        if cancellation_event.is_set():
            return self._queue.finish(
                job_id=reservation.job.job_id,
                lease_token=lease_token,
                succeeded=False,
            )
        return self._queue.finish(
            job_id=reservation.job.job_id,
            lease_token=lease_token,
            succeeded=True,
        )

    def run_forever(
        self,
        stop_signal: WorkerStopSignal,
        *,
        idle_poll_seconds: float = 0.5,
    ) -> int:
        """Poll as a standalone worker loop; finish an active lease before stopping.

        A process supervisor should restart the worker if queue I/O raises. The
        adapter must enforce its supplied timeout; this loop cannot kill a stuck
        provider call in-process.
        """
        if not 0.05 <= idle_poll_seconds <= 60.0:
            raise ValueError("GPU worker idle polling must be between 0.05 and 60 seconds.")
        completed_attempts = 0
        while not stop_signal.is_set():
            result = self.run_once()
            if result is None:
                stop_signal.wait(idle_poll_seconds)
            else:
                completed_attempts += 1
        return completed_attempts
