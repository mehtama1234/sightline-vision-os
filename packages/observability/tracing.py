"""Optional OTLP tracing with a deliberately small, payload-free attribute set."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, cast

_active_tracer: ContextVar[Any | None] = ContextVar("fleet_active_tracer", default=None)
_SAFE_GATE_OUTCOMES = {
    "PASS",
    "GATED_BLOCKED",
    "CALIBRATION_REQUIRED",
    "SAFE_HOLD",
}
_SAFE_PIPELINE_STAGES = {
    "spatial",
    "lumen",
    "reflex",
    "shield",
    "verify",
    "surface",
    "contact",
    "shader",
    "motion",
    "twin",
}


@contextmanager
def pipeline_stage_span(stage: str) -> Iterator[None]:
    """Create a payload-free child span for one named pipeline stage when enabled."""
    tracer = _active_tracer.get()
    if tracer is None or stage not in _SAFE_PIPELINE_STAGES:
        yield
        return
    with tracer.start_as_current_span("pipeline.stage") as span:
        span.set_attribute("fleet.stage", stage)
        try:
            yield
        except Exception:
            span.set_attribute("fleet.outcome", "error")
            raise
        else:
            span.set_attribute("fleet.outcome", "completed")


def set_pipeline_gate_outcome(gate_status: str) -> None:
    """Attach a bounded gate decision to the currently active stage span."""
    if gate_status not in _SAFE_GATE_OUTCOMES:
        return
    tracer = _active_tracer.get()
    if tracer is None:
        return
    from opentelemetry import trace

    span = trace.get_current_span()
    if span.is_recording():
        span.set_attribute("fleet.gate.status", gate_status)


def inject_current_trace_context(headers: dict[str, str]) -> None:
    """Add W3C traceparent/tracestate to an outbound call when tracing is installed."""
    try:
        from opentelemetry import propagate
    except ImportError:
        return
    propagate.inject(headers)


class SafeRequestTracingMiddleware:
    """Trace HTTP request shape only; never record URL values, headers, or bodies."""

    def __init__(self, app: Any, tracer_provider: Any) -> None:
        self.app = app
        self.tracer = tracer_provider.get_tracer("fleet.http")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        from opentelemetry import propagate
        from opentelemetry.trace import SpanKind, Status, StatusCode

        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        carrier = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
            if key.lower() in (b"traceparent", b"tracestate")
        }
        parent_context = propagate.extract(carrier)
        method = str(scope.get("method", "UNKNOWN"))
        state = {"status_code": 500}

        async def traced_send(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                state["status_code"] = int(message.get("status", 500))
            await send(message)

        with self.tracer.start_as_current_span(
            "HTTP request",
            context=parent_context,
            kind=SpanKind.SERVER,
            attributes={"http.request.method": method},
        ) as span:
            token = _active_tracer.set(self.tracer)
            try:
                await self.app(scope, receive, traced_send)
            except Exception:
                span.set_attribute("http.response.status_code", 500)
                span.set_status(Status(StatusCode.ERROR, "unhandled request error"))
                raise
            finally:
                _active_tracer.reset(token)
            status_code = state["status_code"]
            span.set_attribute("http.response.status_code", status_code)
            route = scope.get("route")
            route_template = getattr(route, "path", None)
            if isinstance(route_template, str):
                span.set_attribute("http.route", route_template)
                span.update_name(f"{method} {route_template}")
            if status_code >= 500:
                span.set_status(Status(StatusCode.ERROR, f"HTTP {status_code}"))


def configure_request_tracing(
    app: Any,
    service_name: str,
    *,
    exporter: Any | None = None,
) -> Callable[[], None] | None:
    """Install request traces when an OTLP endpoint or test exporter is supplied.

    Production export uses standard OTLP HTTP environment configuration. Tests can
    inject an in-memory exporter; no global provider or SDK state is mutated.
    """
    if exporter is None:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
        if not endpoint:
            return None
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        traces_endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
        if not traces_endpoint:
            traces_endpoint = (
                endpoint
                if endpoint.endswith("/v1/traces")
                else f"{endpoint.rstrip('/')}/v1/traces"
            )
        exporter = OTLPSpanExporter(endpoint=traces_endpoint)
        provider: Any = SDKTracerProvider(
            resource=Resource.create(
                {"service.name": os.getenv("OTEL_SERVICE_NAME", service_name)}
            )
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))  # type: ignore[attr-defined]
    else:
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor

        provider = SDKTracerProvider(resource=Resource.create({"service.name": service_name}))
        provider.add_span_processor(SimpleSpanProcessor(exporter))  # type: ignore[attr-defined]

    app.add_middleware(SafeRequestTracingMiddleware, tracer_provider=provider)
    shutdown = getattr(provider, "shutdown", None)
    return cast(Callable[[], None] | None, shutdown if callable(shutdown) else None)
