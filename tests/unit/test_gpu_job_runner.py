"""Offline tests for the provider-neutral GPU worker-process boundary."""

from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Event
from typing import Literal
from uuid import UUID

import httpx
import pytest

from packages.workers.gpu_job_runner import GpuJobRunner, HttpGpuQueueClient
from packages.workers.job_contract import GpuAdmissionDecision, GpuCostQuote, GpuJobSpec
from packages.workers.sqlite_job_ledger import GpuJobReservation

JOB_ID = UUID("45a65aa0-c52a-4f6d-b210-c891bbfc44b9")
LEASE_TOKEN = UUID("ba0b8956-6711-49c0-aea9-8385f6c6dd23")


def _reservation(
    status: Literal["queued", "rejected", "leased", "succeeded", "failed", "cancelled"] = "leased",
    *,
    lease_token: UUID | None = LEASE_TOKEN,
):
    job = GpuJobSpec(
        job_id=JOB_ID,
        idempotency_key="capture-" + "a" * 32,
        tenant_principal_id="tenant-a",
        pool="geometry",
        input_sha256="a" * 64,
        model_version="geometry-v3",
        params_sha256="b" * 64,
        max_attempts=2,
    )
    quote = GpuCostQuote(
        rate_card_version="gpu-rates-v1",
        rate_card_sha256="c" * 64,
        estimated_gpu_seconds=Decimal("12.5"),
        estimated_cost_usd=Decimal("0.24"),
    )
    decision = GpuAdmissionDecision(
        job_id=JOB_ID,
        accepted=True,
        reason="accepted",
        estimated_gpu_seconds=quote.estimated_gpu_seconds,
        estimated_cost_usd=quote.estimated_cost_usd,
        rate_card_version=quote.rate_card_version,
        rate_card_sha256=quote.rate_card_sha256,
        budget_policy_revision="tenant-budget-v1",
    )
    return GpuJobReservation(
        job=job,
        quote=quote,
        decision=decision,
        status=status,
        utc_day=date(2026, 12, 5),
        created_at=datetime(2026, 12, 5, tzinfo=UTC),
        attempt_count=1 if status == "leased" else 0,
        lease_owner="geometry-worker",
        lease_token=lease_token,
        lease_until=datetime(2026, 12, 5, 0, 1, tzinfo=UTC) if lease_token else None,
    )


class QueueStub:
    def __init__(self, reservation: GpuJobReservation | None) -> None:
        self.reservation = reservation
        self.finished: list[tuple[UUID, UUID, bool]] = []

    def claim(self, *, lease_seconds: int) -> GpuJobReservation | None:
        self.lease_seconds = lease_seconds
        return self.reservation

    def lease_is_active(self, *, job_id: UUID, lease_token: UUID) -> bool:
        return (
            self.reservation is not None
            and self.reservation.status == "leased"
            and not self.reservation.cancellation_requested
        )

    def finish(
        self, *, job_id: UUID, lease_token: UUID, succeeded: bool
    ) -> GpuJobReservation:
        self.finished.append((job_id, lease_token, succeeded))
        assert self.reservation is not None
        status = (
            "cancelled"
            if self.reservation.cancellation_requested
            else "succeeded"
            if succeeded
            else "queued"
        )
        return self.reservation.model_copy(
            update={"status": status}
        )


class ProviderStub:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[GpuJobSpec, int, Event]] = []

    def execute(
        self, job: GpuJobSpec, *, timeout_seconds: int, cancellation_event: Event
    ) -> None:
        self.calls.append((job, timeout_seconds, cancellation_event))
        if self.error is not None:
            raise self.error


def test_runner_claims_one_immutable_job_and_finishes_within_lease_budget() -> None:
    queue = QueueStub(_reservation())
    provider = ProviderStub()
    runner = GpuJobRunner(
        queue,
        provider,
        lease_seconds=30,
        lease_safety_margin_seconds=4,
    )

    completed = runner.run_once()

    assert completed is not None and completed.status == "succeeded"
    assert queue.lease_seconds == 30
    assert len(provider.calls) == 1
    assert provider.calls[0][:2] == (_reservation().job, 26)
    assert not provider.calls[0][2].is_set()
    assert queue.finished == [(JOB_ID, LEASE_TOKEN, True)]


def test_runner_records_provider_failure_without_leaking_exception_text() -> None:
    queue = QueueStub(_reservation())
    provider = ProviderStub(RuntimeError("secret endpoint and token must not be persisted"))
    runner = GpuJobRunner(queue, provider, lease_seconds=30)

    retry = runner.run_once()

    assert retry is not None and retry.status == "queued"
    assert queue.finished == [(JOB_ID, LEASE_TOKEN, False)]


def test_runner_does_not_call_provider_when_queue_is_empty_or_lease_is_invalid() -> None:
    empty_provider = ProviderStub()
    assert GpuJobRunner(QueueStub(None), empty_provider).run_once() is None
    assert empty_provider.calls == []

    invalid_provider = ProviderStub()
    runner = GpuJobRunner(QueueStub(_reservation("queued", lease_token=None)), invalid_provider)
    with pytest.raises(RuntimeError, match="without an active lease"):
        runner.run_once()
    assert invalid_provider.calls == []


def test_runner_rejects_unbounded_or_expired_lease_budget() -> None:
    queue = QueueStub(None)
    provider = ProviderStub()
    with pytest.raises(ValueError, match="between 1 and 3600"):
        GpuJobRunner(queue, provider, lease_seconds=3601)
    with pytest.raises(ValueError, match="shorter than its lease"):
        GpuJobRunner(queue, provider, lease_seconds=5, lease_safety_margin_seconds=5)


class StopAfterWait:
    def __init__(self) -> None:
        self.stopped = False
        self.waits: list[float | None] = []

    def is_set(self) -> bool:
        return self.stopped

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        self.stopped = True
        return True


def test_worker_loop_waits_when_idle_and_finishes_active_lease_on_shutdown() -> None:
    idle_signal = StopAfterWait()
    assert GpuJobRunner(QueueStub(None), ProviderStub()).run_forever(
        idle_signal, idle_poll_seconds=0.2
    ) == 0
    assert idle_signal.waits == [0.2]

    active_signal = StopAfterWait()
    queue = QueueStub(_reservation())

    class StopDuringExecutionAdapter:
        def execute(
            self,
            job: GpuJobSpec,
            *,
            timeout_seconds: int,
            cancellation_event: Event,
        ) -> None:
            active_signal.stopped = True

    processed = GpuJobRunner(queue, StopDuringExecutionAdapter()).run_forever(active_signal)
    assert processed == 1
    assert queue.finished == [(JOB_ID, LEASE_TOKEN, True)]


def test_runner_signals_cooperative_adapter_after_lease_cancellation() -> None:
    queue = QueueStub(_reservation())

    class CancelDuringExecutionAdapter:
        observed_cancel = False

        def execute(
            self,
            job: GpuJobSpec,
            *,
            timeout_seconds: int,
            cancellation_event: Event,
        ) -> None:
            queue.reservation = _reservation().model_copy(
                update={"cancellation_requested": True}
            )
            assert cancellation_event.wait(2.0)
            self.observed_cancel = True

    adapter = CancelDuringExecutionAdapter()
    result = GpuJobRunner(queue, adapter).run_once()
    assert result is not None and result.status == "cancelled"
    assert adapter.observed_cancel
    assert queue.finished == [(JOB_ID, LEASE_TOKEN, False)]


def test_worker_loop_rejects_busy_polling_and_unbounded_idle_waits() -> None:
    runner = GpuJobRunner(QueueStub(None), ProviderStub())
    with pytest.raises(ValueError, match="between 0.05 and 60"):
        runner.run_forever(StopAfterWait(), idle_poll_seconds=0.0)
    with pytest.raises(ValueError, match="between 0.05 and 60"):
        runner.run_forever(StopAfterWait(), idle_poll_seconds=60.1)


def test_http_queue_client_uses_worker_bearer_only_on_https_or_loopback() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = b'{"active":true}' if request.url.path.endswith("/lease/check") else b"null"
        return httpx.Response(200, content=payload, headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        client = HttpGpuQueueClient(
            "https://queue.example.test",
            "worker-secret",
            client=transport,
        )
        assert client.claim(lease_seconds=60) is None
        assert client.lease_is_active(job_id=JOB_ID, lease_token=LEASE_TOKEN)
        client.close()

    assert requests[0].url.path == "/v1/internal/gpu/jobs/claim"
    assert requests[0].headers["authorization"] == "Bearer worker-secret"
    assert requests[0].read().decode() == '{"lease_seconds":60}'
    assert requests[1].url.path == f"/v1/internal/gpu/jobs/{JOB_ID}/lease/check"
    assert requests[1].headers["authorization"] == "Bearer worker-secret"
    assert requests[1].read().decode() == f'{{"lease_token":"{LEASE_TOKEN}"}}'
    with pytest.raises(ValueError, match="require HTTPS"):
        HttpGpuQueueClient("http://queue.example.test", "worker-secret")
    with pytest.raises(ValueError, match="embedded credentials"):
        HttpGpuQueueClient("https://worker-secret@queue.example.test", "other-secret")
