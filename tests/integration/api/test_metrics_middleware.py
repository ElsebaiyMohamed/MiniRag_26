from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI

from minirag.helpers import get_settings
from minirag.utils.metrics import setup_metrics


@pytest.mark.asyncio
async def test_metrics_use_route_templates_instead_of_concrete_paths(monkeypatch):
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    app = FastAPI()

    @app.get("/projects/{project_id}")
    async def get_project(project_id: int):
        return {"project_id": project_id}

    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    setup_metrics(app)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/projects/17")).status_code == 200
        assert (await client.get("/projects/18")).status_code == 200
        metrics = (await client.get("/metrics")).text

    assert 'endpoint="/projects/{project_id}"' in metrics
    assert 'endpoint="/projects/17"' not in metrics
    assert 'endpoint="/projects/18"' not in metrics


@pytest.mark.asyncio
async def test_metrics_middleware_passes_non_http_scopes_through_unchanged():
    from minirag.utils.metrics import PrometheusMiddleware

    received = {}

    async def app(scope, receive, send):
        received["scope"] = scope
        received["receive"] = receive
        received["send"] = send

    middleware = PrometheusMiddleware(app)
    scope = {"type": "websocket", "path": "/socket"}

    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        return None

    await middleware(scope, receive, send)

    assert received == {"scope": scope, "receive": receive, "send": send}


@pytest.mark.asyncio
async def test_metrics_middleware_records_response_status(monkeypatch):
    from minirag.utils import metrics

    observations = []
    increments = []

    class LabeledMetric:
        def __init__(self, labels, sink):
            self.labels = labels
            self.sink = sink

        def observe(self, value):
            self.sink.append((self.labels, value))

        def inc(self):
            self.sink.append(self.labels)

    class Metric:
        def __init__(self, sink):
            self.sink = sink

        def labels(self, **labels):
            return LabeledMetric(labels, self.sink)

    monkeypatch.setattr(metrics, "REQUEST_LATENCY", Metric(observations))
    monkeypatch.setattr(metrics, "REQUEST_COUNT", Metric(increments))

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 418, "headers": []})
        await send({"type": "http.response.body", "body": b"teapot"})

    middleware = metrics.PrometheusMiddleware(app)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/teapot",
        "raw_path": b"/teapot",
        "query_string": b"",
        "headers": [],
        "server": ("test", 80),
        "client": ("127.0.0.1", 1234),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        return None

    await middleware(scope, receive, send)

    assert increments == [
        {"method": "GET", "endpoint": "/teapot", "status": 418}
    ]
    assert len(observations) == 1
    assert observations[0][0] == {"method": "GET", "endpoint": "/teapot"}
    assert observations[0][1] >= 0


@pytest.mark.asyncio
async def test_metrics_middleware_records_server_error_when_application_raises(
    monkeypatch,
):
    from minirag.utils import metrics

    increments = []

    class LabeledCounter:
        def __init__(self, labels):
            self.labels = labels

        def inc(self):
            increments.append(self.labels)

    class Counter:
        def labels(self, **labels):
            return LabeledCounter(labels)

    class Histogram:
        def labels(self, **labels):
            return SimpleNamespace(observe=lambda duration: None)

    monkeypatch.setattr(metrics, "REQUEST_COUNT", Counter())
    monkeypatch.setattr(metrics, "REQUEST_LATENCY", Histogram())

    async def app(scope, receive, send):
        raise RuntimeError("application failed")

    middleware = metrics.PrometheusMiddleware(app)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/failure",
        "raw_path": b"/failure",
        "query_string": b"",
        "headers": [],
        "server": ("test", 80),
        "client": ("127.0.0.1", 1234),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        return None

    with pytest.raises(RuntimeError, match="application failed"):
        await middleware(scope, receive, send)

    assert increments == [
        {"method": "POST", "endpoint": "/failure", "status": 500}
    ]


@pytest.mark.asyncio
async def test_metrics_endpoint_uses_multiprocess_registry_when_configured(
    monkeypatch, tmp_path
):
    from minirag.utils import metrics

    registry = object()
    collector_registry = Mock(return_value=registry)
    multiprocess_collector = Mock()
    generate_latest = Mock(return_value=b"multiprocess metrics")
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    monkeypatch.setattr(metrics, "CollectorRegistry", collector_registry)
    monkeypatch.setattr(
        metrics.multiprocess, "MultiProcessCollector", multiprocess_collector
    )
    monkeypatch.setattr(metrics, "generate_latest", generate_latest)

    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    setup_metrics(app)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/metrics")

    assert response.status_code == 200
    assert response.content == b"multiprocess metrics"
    collector_registry.assert_called_once_with()
    multiprocess_collector.assert_called_once_with(registry)
    generate_latest.assert_called_once_with(registry)
