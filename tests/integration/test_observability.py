from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from apps.api.main import create_app
from packages.observability.tracing import (
    configure_request_tracing,
    inject_current_trace_context,
)


def test_request_tracing_is_disabled_without_otlp_endpoint(monkeypatch) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    app = create_app("mock", database_url="sqlite:///:memory:")
    assert configure_request_tracing(app, "test-service") is None


def test_exported_request_span_has_only_safe_route_metadata(tmp_path) -> None:
    exporter = InMemorySpanExporter()
    app = create_app("mock", database_url="sqlite:///:memory:", cas_dir=tmp_path / "cas")
    shutdown = configure_request_tracing(app, "sightline-test", exporter=exporter)
    assert shutdown is not None
    try:
        with TestClient(app) as client:
            response = client.post(
                "/v1/verify/query?private_query=DO_NOT_EXPORT_QUERY",
                json={"question": "DO_NOT_EXPORT_PROMPT"},
                headers={"Authorization": "Bearer DO_NOT_EXPORT_TOKEN"},
            )
        assert response.status_code == 422
        spans = exporter.get_finished_spans()
        assert len(spans) == 1
        span = spans[0]
        attributes = dict(span.attributes or {})
        assert attributes["http.request.method"] == "POST"
        assert attributes["http.route"] == "/v1/verify/query"
        assert attributes["http.response.status_code"] == 422
        serialized = repr((span.name, attributes, span.resource.attributes))
        assert "DO_NOT_EXPORT" not in serialized
        assert "private_query" not in serialized
        assert "Authorization" not in attributes
        assert "url.query" not in attributes
        assert span.resource.attributes["service.name"] == "sightline-test"
    finally:
        shutdown()


def test_current_trace_context_is_injected_for_lumen_handoff() -> None:
    from opentelemetry.sdk.trace import TracerProvider

    parent_provider = TracerProvider()
    exporter = InMemorySpanExporter()
    app = create_app("mock", database_url="sqlite:///:memory:")
    shutdown = configure_request_tracing(app, "sightline-handoff-test", exporter=exporter)
    assert shutdown is not None
    try:
        with TestClient(app) as client:
            with parent_provider.get_tracer("handoff-test").start_as_current_span(
                "graphics-handoff"
            ) as parent:
                headers: dict[str, str] = {}
                inject_current_trace_context(headers)
                assert "traceparent" in headers
                assert len(headers["traceparent"].split("-")) == 4
                response = client.get("/v1/health", headers=headers)
                assert response.status_code == 200
                parent_context = parent.get_span_context()

        [request_span] = exporter.get_finished_spans()
        assert request_span.context.trace_id == parent_context.trace_id
        assert request_span.parent is not None
        assert request_span.parent.span_id == parent_context.span_id
    finally:
        shutdown()
        parent_provider.shutdown()


def test_configured_otlp_http_exporter_delivers_a_trace(monkeypatch) -> None:
    received = Event()
    requests: list[tuple[str, str, bytes]] = []

    class CollectorHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            requests.append((self.path, self.headers.get("Content-Type", ""), body))
            self.send_response(200)
            self.end_headers()
            received.set()

        def log_message(self, _format: str, *_args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), CollectorHandler)
    server_thread = Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    monkeypatch.setenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        f"http://127.0.0.1:{server.server_port}",
    )
    monkeypatch.setenv("OTEL_SERVICE_NAME", "sightline-otlp-test")
    app = create_app("mock", database_url="sqlite:///:memory:")
    try:
        with TestClient(app) as client:
            assert client.get("/v1/health").status_code == 200
        assert received.wait(3.0)
        assert len(requests) == 1
        path, content_type, body = requests[0]
        assert path.endswith("/v1/traces")
        assert content_type.startswith("application/x-protobuf")
        assert body
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2.0)
