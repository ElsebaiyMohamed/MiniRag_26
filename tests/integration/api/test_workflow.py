from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from minirag.api.deps import (
    get_answer_question_use_case,
    get_available_formats_use_case,
    get_index_project_use_case,
    get_ingest_file_use_case,
    get_process_project_use_case,
    get_search_project_use_case,
)
from minirag.api.handlers import (
    ERROR_CODE_RESPONSES,
    PROBLEM_MEDIA_TYPE,
    install_exception_handlers,
)
from minirag.application.errors import ApplicationError, ErrorCode
from minirag.application.ports import (
    EmbeddingTelemetry,
    GenerationTelemetry,
    RetrievedChunk,
)
from minirag.application.use_cases.answer_question import AnswerQuestionResult
from minirag.application.use_cases.get_available_formats import (
    AvailableFormatsResult,
    DisabledFormat,
)
from minirag.application.use_cases.index_project import IndexProjectResult
from minirag.application.use_cases.ingest_file import IngestFileResult
from minirag.application.use_cases.process_project import (
    ProcessedFile,
    ProcessProjectResult,
)
from minirag.application.use_cases.search_project import SearchProjectResult
from minirag.helpers import get_settings
from minirag.models.enums import ResponseSignal
from minirag.routes import base
from minirag.routes.data import data_router
from minirag.routes.nlp import nlp_router


class FakeUseCase:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.commands = []

    async def execute(self, command):
        self.commands.append(command)
        if self.error:
            raise self.error
        return self.result


def telemetry(*, success=True, content=None, error_message=None):
    return EmbeddingTelemetry(
        content=content,
        provider="test-provider",
        model="test-model",
        operation="embedding",
        latency_ms=1.5,
        success=success,
        error_message=error_message,
    )


def build_app():
    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(base.base_router)
    app.include_router(data_router)
    app.include_router(nlp_router)
    return app


@pytest.mark.asyncio
async def test_routers_use_dependency_overrides_and_preserve_success_contracts():
    app = build_app()
    ingest = FakeUseCase(IngestFileResult(file_id="x_document.txt"))
    process = FakeUseCase(
        ProcessProjectResult(
            outcome="processed",
            total_no_files=1,
            no_files_proceeds=1,
            no_files_success=1,
            no_records_added=2,
            file_results=[ProcessedFile("x_document.txt", "txt", "success", 0.01)],
        )
    )
    index = FakeUseCase(
        IndexProjectResult(
            outcome="success",
            project_status_before_run={"total_files": 1},
            call_status={"file_success": 1, "chunk_success": 2},
        )
    )
    search = FakeUseCase(
        SearchProjectResult(
            outcome="success",
            documents=[RetrievedChunk("retrieved text", 0.91)],
            telemetry=telemetry(content=[]),
        )
    )
    answer = FakeUseCase(
        AnswerQuestionResult(
            outcome="success",
            answer="grounded answer",
            embedding_telemetry=telemetry(content=[]),
            generation_telemetry=GenerationTelemetry(
                provider="test-provider",
                model="test-model",
                operation="generation",
                latency_ms=2.0,
                success=True,
            ),
            full_prompt="prompt",
            chat_history=[],
        )
    )
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest
    app.dependency_overrides[get_process_project_use_case] = lambda: process
    app.dependency_overrides[get_index_project_use_case] = lambda: index
    app.dependency_overrides[get_search_project_use_case] = lambda: search
    app.dependency_overrides[get_answer_question_use_case] = lambda: answer

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            "/api/v1/data/upload/12",
            files={"file": ("document.txt", b"text", "text/plain")},
        )
        process_response = await client.post(
            "/api/v1/data/process/12",
            json={"chunk_size": 50, "overlap_size": 5},
        )
        index_response = await client.post(
            "/api/v1/nlp/index/push/12",
            json={"do_reset": 1},
        )
        search_response = await client.post(
            "/api/v1/nlp/index/search/12",
            json={"text": "query", "limit": 3},
        )
        answer_response = await client.post(
            "/api/v1/nlp/index/answer/12",
            json={"text": "question", "debug": True},
        )

    assert upload.status_code == 200
    assert upload.json() == {
        "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
        "file_id": "x_document.txt",
    }
    assert process_response.status_code == 200
    assert process_response.json() == {
        "signal": ResponseSignal.PROCESSING_SUCCESS.value,
        "total_no_files": 1,
        "no_files_proceeds": 1,
        "no_files_success": 1,
        "no_records_added": 2,
        "file_results": [
            {
                "file_name": "x_document.txt",
                "file_type": "txt",
                "outcome": "success",
                "duration_seconds": 0.01,
                "error": None,
            }
        ],
    }
    assert index_response.status_code == 200
    assert index_response.json()["signal"] == (
        ResponseSignal.INSERT_INTO_VECTOR_DATABASE_SUCCESS.value
    )
    assert search_response.status_code == 200
    assert search_response.json()["result"] == [
        {"text": "retrieved text", "score": 0.91}
    ]
    assert answer_response.status_code == 200
    assert answer_response.json()["answer"] == "grounded answer"
    assert answer_response.json()["full_prompt"] == "prompt"

    assert ingest.commands[0].project_id == 12
    assert process.commands[0].do_reset is False
    assert index.commands[0].do_reset is True
    assert search.commands[0].text == "query"
    assert answer.commands[0].text == "question"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code"),
    [
        (
            ApplicationError(ErrorCode.UNSUPPORTED_UPLOAD_TYPE, "unsupported"),
            400,
            ErrorCode.UNSUPPORTED_UPLOAD_TYPE.value,
        ),
        (
            ApplicationError(ErrorCode.UPLOAD_TOO_LARGE, "too large"),
            400,
            ErrorCode.UPLOAD_TOO_LARGE.value,
        ),
        (
            ApplicationError(ErrorCode.ASSET_ALREADY_EXISTS, "already exists"),
            409,
            ErrorCode.ASSET_ALREADY_EXISTS.value,
        ),
        (
            ApplicationError(ErrorCode.FILE_STORAGE_ERROR, "storage failed"),
            500,
            ErrorCode.FILE_STORAGE_ERROR.value,
        ),
        (
            ApplicationError(ErrorCode.PROJECT_NOT_FOUND, "Project 12 was not found."),
            404,
            ErrorCode.PROJECT_NOT_FOUND.value,
        ),
    ],
)
async def test_application_errors_are_mapped_centrally(
    error,
    expected_status,
    expected_code,
):
    app = build_app()
    failing_upload = FakeUseCase(error=error)
    app.dependency_overrides[get_ingest_file_use_case] = (
        lambda: failing_upload
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/data/upload/12",
            files={"file": ("document.txt", b"text", "text/plain")},
        )

    assert response.status_code == expected_status
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["code"] == expected_code
    assert body["status"] == expected_status
    assert body["instance"] == "/api/v1/data/upload/12"

@pytest.mark.asyncio
async def test_formats_endpoint_returns_supported_disabled_and_unimplemented_formats():
    app = build_app()

    class FakeFormatsUseCase:
        def execute(self):
            return AvailableFormatsResult(
                supported=[".markdown", ".md", ".txt"],
                disabled=[
                    DisabledFormat(
                        extension=".docx",
                        reason="Missing optional dependency: python-docx",
                    ),
                    DisabledFormat(
                        extension=".epub",
                        reason="Missing optional dependency: ebooklib",
                    ),
                    DisabledFormat(
                        extension=".pdf",
                        reason="Missing optional dependency: pymupdf",
                    ),
                    DisabledFormat(
                        extension=".xls",
                        reason=(
                            "Legacy XLS workbooks are not supported; convert to .xlsx."
                        ),
                    ),
                    DisabledFormat(
                        extension=".xlsm",
                        reason=(
                            "Macro-enabled workbooks are not supported; save as .xlsx."
                        ),
                    ),
                ],
                not_implemented=[],
            )

    app.dependency_overrides[get_available_formats_use_case] = (
        FakeFormatsUseCase
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/formats")

    assert response.status_code == 200
    assert response.json() == {
        "supported": [".markdown", ".md", ".txt"],
        "disabled": [
            {
                "extension": ".docx",
                "reason": "Missing optional dependency: python-docx",
            },
            {
                "extension": ".epub",
                "reason": "Missing optional dependency: ebooklib",
            },
            {
                "extension": ".pdf",
                "reason": "Missing optional dependency: pymupdf",
            },
            {
                "extension": ".xls",
                "reason": (
                    "Legacy XLS workbooks are not supported; convert to .xlsx."
                ),
            },
            {
                "extension": ".xlsm",
                "reason": (
                    "Macro-enabled workbooks are not supported; save as .xlsx."
                ),
            },
        ],
        "not_implemented": [],
    }

def test_error_code_mapping_covers_every_error_code():
    assert set(ERROR_CODE_RESPONSES) == set(ErrorCode)


@pytest.mark.asyncio
async def test_project_not_found_from_search_use_case_uses_central_handler():
    app = build_app()
    app.dependency_overrides[get_search_project_use_case] = lambda: FakeUseCase(
        error=ApplicationError(
            ErrorCode.PROJECT_NOT_FOUND,
            "Project 55 was not found.",
            extra={"project_id": 55},
        )
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/nlp/index/search/55",
            json={"text": "query"},
        )

    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    assert response.json() == {
        "type": "urn:minirag:error:project-not-found",
        "title": "Project not found",
        "status": 404,
        "detail": "Project 55 was not found.",
        "instance": "/api/v1/nlp/index/search/55",
        "code": "PROJECT_NOT_FOUND",
        "project_id": 55,
    }
