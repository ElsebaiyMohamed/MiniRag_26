from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from minirag.api.deps import (
    get_answer_question_use_case,
    get_index_project_use_case,
    get_ingest_file_use_case,
    get_process_project_use_case,
    get_search_project_use_case,
)
from minirag.api.handlers import install_exception_handlers
from minirag.application.ports import (
    EmbeddingTelemetry,
    GenerationTelemetry,
    RetrievedChunk,
)
from minirag.application.use_cases.answer_question import AnswerQuestionResult
from minirag.application.use_cases.index_project import (
    IndexProjectCommand,
    IndexProjectResult,
)
from minirag.application.use_cases.ingest_file import (
    IngestFileCommand,
    IngestFileResult,
)
from minirag.application.use_cases.process_project import (
    ProcessedFile,
    ProcessProjectCommand,
    ProcessProjectResult,
)
from minirag.application.use_cases.search_project import (
    SearchProjectCommand,
    SearchProjectResult,
)
from minirag.helpers import get_settings
from minirag.models.enums import ResponseSignal
from minirag.routes import data, nlp


class FakeUseCase:
    def __init__(self, result):
        self.result = result
        self.commands = []

    async def execute(self, command):
        self.commands.append(command)
        return self.result


def embedding_telemetry():
    return EmbeddingTelemetry(
        content=[],
        provider="test-provider",
        model="test-model",
        operation="embedding",
        latency_ms=1.0,
        success=True,
    )


def build_app(*, ingest=None, process=None, index=None, search=None, answer=None):
    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    def override_for(use_case):
        def provide_use_case():
            return use_case

        return provide_use_case

    for dependency, use_case in (
        (get_ingest_file_use_case, ingest),
        (get_process_project_use_case, process),
        (get_index_project_use_case, index),
        (get_search_project_use_case, search),
        (get_answer_question_use_case, answer),
    ):
        if use_case is not None:
            app.dependency_overrides[dependency] = override_for(use_case)
    app.include_router(data.data_router)
    app.include_router(nlp.nlp_router)
    return app


@pytest.mark.asyncio
async def test_upload_route_builds_ingest_command():
    use_case = FakeUseCase(IngestFileResult(file_id="stored.txt"))
    app = build_app(ingest=use_case)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/data/upload/31",
            files={"file": ("source.txt", b"document body", "text/plain")},
        )

    assert response.status_code == 200
    assert response.json() == {
        "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
        "file_id": "stored.txt",
    }
    assert len(use_case.commands) == 1
    command = use_case.commands[0]
    assert isinstance(command, IngestFileCommand)
    assert command.project_id == 31
    assert command.file.filename == "source.txt"
    assert command.file.content_type == "text/plain"


@pytest.mark.asyncio
async def test_process_route_builds_command_and_records_per_file_metrics(monkeypatch):
    use_case = FakeUseCase(
        ProcessProjectResult(
            outcome="processed",
            total_no_files=2,
            no_files_proceeds=2,
            no_files_success=1,
            no_records_added=3,
            file_results=[
                ProcessedFile("one.txt", "txt", "success", 0.15),
                ProcessedFile("two.pdf", "pdf", "failed", 0.35, "decode error"),
            ],
        )
    )
    metric_observations = []

    class Metric:
        def __init__(self, labels):
            self.labels = labels

        def observe(self, duration):
            metric_observations.append((self.labels, duration))

    class Histogram:
        def labels(self, **labels):
            return Metric(labels)

    monkeypatch.setattr(data, "DOCUMENT_PROCESSING_DURATION", Histogram())
    app = build_app(process=use_case)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/data/process/32",
            json={
                "chunker": "recursive",
                "chunk_size": 512,
                "overlap_size": 64,
                "do_reset": 1,
            },
        )

    assert response.status_code == 200
    command = use_case.commands[0]
    assert command == ProcessProjectCommand(
        project_id=32,
        chunker="recursive",
        chunk_size=512,
        overlap_size=64,
        do_reset=True,
    )
    assert metric_observations == [
        ({"file_type": "txt", "outcome": "success"}, 0.15),
        ({"file_type": "pdf", "outcome": "failed"}, 0.35),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("body,expected", [({}, None), ({"chunker": None}, None), ({"chunker": "default"}, "default")])
async def test_process_route_preserves_configured_strategy_selection(body, expected):
    use_case = FakeUseCase(ProcessProjectResult(
        outcome="processed", total_no_files=1, no_files_proceeds=1,
        no_files_success=1, no_records_added=1, file_results=[],
    ))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=build_app(process=use_case)), base_url="http://test") as client:
        response = await client.post("/api/v1/data/process/32", json=body)
    assert response.status_code == 200
    assert use_case.commands[0].chunker == expected


@pytest.mark.asyncio
async def test_index_route_builds_command_with_boolean_reset_and_default_page_size():
    use_case = FakeUseCase(
        IndexProjectResult(
            outcome="success",
            project_status_before_run={"total_files": 1},
            call_status={"file_success": 1},
        )
    )
    app = build_app(index=use_case)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/nlp/index/push/33",
            json={"do_reset": 1},
        )

    assert response.status_code == 200
    assert use_case.commands == [
        IndexProjectCommand(project_id=33, do_reset=True, page_size=None)
    ]


@pytest.mark.asyncio
async def test_search_route_builds_command_from_request():
    use_case = FakeUseCase(
        SearchProjectResult(
            outcome="success",
            documents=[RetrievedChunk("retrieved", 0.8)],
            telemetry=embedding_telemetry(),
        )
    )
    app = build_app(search=use_case)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/nlp/index/search/34",
            json={"text": "find this", "limit": 7},
        )

    assert response.status_code == 200
    assert use_case.commands == [
        SearchProjectCommand(project_id=34, text="find this", limit=7)
    ]


@pytest.mark.asyncio
async def test_answer_route_passes_search_command_and_debug_setting():
    use_case = FakeUseCase(
        AnswerQuestionResult(
            outcome="success",
            answer="grounded response",
            embedding_telemetry=embedding_telemetry(),
            generation_telemetry=GenerationTelemetry(
                provider="test-provider",
                model="test-model",
                operation="generation",
                latency_ms=2.0,
                success=True,
            ),
            full_prompt="debug prompt",
            chat_history=[],
        )
    )
    app = build_app(answer=use_case)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/nlp/index/answer/35",
            json={"text": "answer this", "limit": 4, "debug": True},
        )

    assert response.status_code == 200
    assert response.json()["full_prompt"] == "debug prompt"
    command = use_case.commands[0]
    assert command.project_id == 35
    assert command.text == "answer this"
    assert command.limit == 4


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("post", "/api/v1/data/upload/not-an-int", {}),
        ("post", "/api/v1/data/upload/1", {}),
        ("post", "/api/v1/data/process/1", {"json": {"chunk_size": "invalid"}}),
        ("post", "/api/v1/nlp/index/push/1", {"json": {"do_reset": "invalid"}}),
        ("post", "/api/v1/nlp/index/search/1", {"json": {"limit": "invalid"}}),
        ("post", "/api/v1/nlp/index/search/1", {"json": {"limit": 3}}),
        (
            "post",
            "/api/v1/nlp/index/answer/1",
            {"json": {"text": "q", "debug": "invalid"}},
        ),
    ],
)
async def test_invalid_route_requests_return_validation_errors(method, path, kwargs):
    use_cases = [
        FakeUseCase(None)
        for _ in range(5)
    ]
    app = build_app(
        ingest=use_cases[0],
        process=use_cases[1],
        index=use_cases[2],
        search=use_cases[3],
        answer=use_cases[4],
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.request(method, path, **kwargs)

    assert response.status_code == 422
    assert all(not use_case.commands for use_case in use_cases)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("chunk_size", "overlap_size"),
    [(0, 0), (10, -1), (10, 10), (10, 11), (None, 0), (10, None)],
)
async def test_process_rejects_invalid_chunk_parameters(
    chunk_size,
    overlap_size,
):
    import asyncio

    from minirag.application.use_cases.process_project import ProcessProject

    class Unused:
        def __getattr__(self, name):
            raise AssertionError(f"Unexpected dependency access: {name}")

    process = ProcessProject(
        project_repository=Unused(),
        asset_repository=Unused(),
        chunk_repository=Unused(),
        process_asset=Unused(),
        loader_registry=Unused(),
        processing_semaphore=asyncio.Semaphore(1),
    )
    app = build_app(process=process)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/data/process/1",
            json={"chunk_size": chunk_size, "overlap_size": overlap_size},
        )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json() == {
        "type": "urn:minirag:error:invalid-chunk-params",
        "title": "Invalid chunk parameters",
        "status": 400,
        "detail": (
            "Chunk size must be positive and overlap size must be between 0 and chunk size."
        ),
        "instance": "/api/v1/data/process/1",
        "code": "INVALID_CHUNK_PARAMS",
    }
