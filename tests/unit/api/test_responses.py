import json

import pytest

from minirag.api.handlers import PROBLEM_MEDIA_TYPE
from minirag.api.responses import (
    answer_response,
    index_response,
    process_response,
    search_response,
    upload_response,
)
from minirag.application.ports import (
    ChatMessage,
    EmbeddingTelemetry,
    GenerationTelemetry,
    RetrievedChunk,
)
from minirag.application.use_cases.answer_question import AnswerQuestionResult
from minirag.application.use_cases.index_project import IndexProjectResult
from minirag.application.use_cases.ingest_file import IngestFileResult
from minirag.application.use_cases.process_project import (
    ProcessedFile,
    ProcessProjectResult,
)
from minirag.application.use_cases.search_project import SearchProjectResult
from minirag.models.enums import ResponseSignal


def body(response):
    return json.loads(response.body)


def embedding_telemetry(*, success=True, error_message=None):
    return EmbeddingTelemetry(
        content=[],
        provider="test-provider",
        model="test-model",
        operation="embedding",
        latency_ms=1.25,
        success=success,
        error_message=error_message,
    )


def generation_telemetry(*, success=True, error_message=None):
    return GenerationTelemetry(
        provider="test-provider",
        model="test-model",
        operation="generation",
        latency_ms=2.5,
        success=success,
        error_message=error_message,
    )


def process_result(outcome):
    return ProcessProjectResult(
        outcome=outcome,
        total_no_files=2,
        no_files_proceeds=2,
        no_files_success=1,
        no_records_added=4,
        file_results=[
            ProcessedFile(
                file_name="report.txt",
                file_type="txt",
                outcome="success",
                duration_seconds=0.25,
            )
        ],
    )


def index_result(outcome):
    return IndexProjectResult(
        outcome=outcome,
        project_status_before_run={"total_files": 2, "chunked_files": 1},
        call_status={"file_success": 1, "chunk_success": 4},
    )


def test_upload_response_serializes_file_id_and_success_signal():
    response = upload_response(IngestFileResult(file_id="report.txt"))

    assert response.status_code == 200
    assert body(response) == {
        "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
        "file_id": "report.txt",
    }


@pytest.mark.parametrize(
    ("outcome", "status_code", "expected"),
    [
        (
            "no_files",
            404,
            {
                "type": "urn:minirag:error:no-files-error",
                "title": "No files found",
                "status": 404,
                "detail": "No uploaded files were found for this project.",
                "instance": "/api/v1/data/process/1",
                "code": "NO_FILES_ERROR",
            },
        ),
        (
            "already_processed",
            200,
            {
                "signal": ResponseSignal.FILES_ALREADY_PROCESSED.value,
                "total_no_files": 2,
                "no_files_proceeds": 0,
                "no_files_success": 0,
                "no_records_added": 0,
                "file_results": [],
            },
        ),
        (
            "processed",
            200,
            {
                "signal": ResponseSignal.PROCESSING_SUCCESS.value,
                "total_no_files": 2,
                "no_files_proceeds": 2,
                "no_files_success": 1,
                "no_records_added": 4,
                "file_results": [
                    {
                        "file_name": "report.txt",
                        "file_type": "txt",
                        "outcome": "success",
                        "duration_seconds": 0.25,
                        "error": None,
                    }
                ],
            },
        ),
    ],
)
def test_process_response_covers_all_outcomes(outcome, status_code, expected):
    response = process_response(
        process_result(outcome),
        instance="/api/v1/data/process/1",
    )

    assert response.status_code == status_code
    if status_code >= 400:
        assert response.media_type == PROBLEM_MEDIA_TYPE
    assert body(response) == expected


@pytest.mark.parametrize("outcome", ["success", "failed"])
def test_index_response_exposes_failed_ids_even_on_partial_success(outcome):
    from dataclasses import replace

    result = replace(index_result(outcome), failed_chunk_ids=[3, 8])
    assert body(index_response(result))["insertion_status"]["failed_chunk_ids"] == [3, 8]


@pytest.mark.parametrize(
    ("outcome", "status_code", "signal"),
    [
        ("no_files", 404, ResponseSignal.NO_FILES_ERROR),
        ("nothing_to_index", 200, ResponseSignal.NO_FILES_TO_BE_INDEXED),
        ("needs_chunking", 200, ResponseSignal.FILES_NEED_CHUNKING),
        ("collection_error", 400, ResponseSignal.INSERT_INTO_VECTORDB_ERROR),
        ("failed", 400, ResponseSignal.INSERT_INTO_VECTORDB_ERROR),
        ("success", 200, ResponseSignal.INSERT_INTO_VECTOR_DATABASE_SUCCESS),
    ],
)
def test_index_response_covers_all_outcomes(outcome, status_code, signal):
    response = index_response(
        index_result(outcome),
        instance="/api/v1/nlp/index/push/1",
    )

    assert response.status_code == status_code
    result = body(response)
    if status_code >= 400:
        assert response.media_type == PROBLEM_MEDIA_TYPE
        assert result["code"] == (
            "NO_FILES_ERROR"
            if outcome == "no_files"
            else "INSERT_INTO_VECTORDB_ERROR"
        )
        assert result["status"] == status_code
        assert result["instance"] == "/api/v1/nlp/index/push/1"
    else:
        assert result["signal"] == signal.value
    if outcome == "no_files":
        assert set(result) == {"type", "title", "status", "detail", "instance", "code"}
    else:
        assert result["insertion_status"] == {
            "project_status_before_run": {
                "total_files": 2,
                "chunked_files": 1,
            },
            "call_status": {"file_success": 1, "chunk_success": 4},
        }


@pytest.mark.parametrize(
    ("outcome", "status_code", "signal"),
    [
        (
            "embedding_error",
            502,
            ResponseSignal.EMBEDDING_GENERATION_ERROR,
        ),
        ("success", 200, ResponseSignal.VECTORDB_SEARCH_SUCCESS),
        ("search_error", 502, ResponseSignal.VECTORDB_SEARCH_ERROR),
    ],
)
def test_search_response_covers_all_outcomes(outcome, status_code, signal):
    telemetry = embedding_telemetry(
        success=outcome != "embedding_error",
        error_message="embedding unavailable" if outcome == "embedding_error" else None,
    )
    result = SearchProjectResult(
        outcome=outcome,
        documents=[RetrievedChunk(text="retrieved text", score=0.9)]
        if outcome == "success"
        else [],
        telemetry=telemetry,
    )

    response = search_response(result, instance="/api/v1/nlp/index/search/1")

    assert response.status_code == status_code
    content = body(response)
    assert content["telemetry"]["provider"] == "test-provider"
    if outcome == "embedding_error":
        assert response.media_type == PROBLEM_MEDIA_TYPE
        assert content["code"] == "EMBEDDING_GENERATION_ERROR"
        assert content["detail"] == "embedding unavailable"
    elif outcome == "success":
        assert content["signal"] == signal.value
        assert content["result"] == [{"text": "retrieved text", "score": 0.9}]
    else:
        assert response.media_type == PROBLEM_MEDIA_TYPE
        assert content["code"] == "VECTORDB_SEARCH_ERROR"
        assert "error" not in content


def answer_result(
    outcome,
    *,
    answer=None,
    error=None,
    generation_success=True,
):
    return AnswerQuestionResult(
        outcome=outcome,
        answer=answer or ("grounded answer" if outcome == "success" else None),
        embedding_telemetry=embedding_telemetry(
            success=outcome != "embedding_error",
            error_message=error if outcome == "embedding_error" else None,
        ),
        generation_telemetry=(
            generation_telemetry(
                success=generation_success,
                error_message=error,
            )
            if outcome in {"success", "generation_error"}
            else None
        ),
        full_prompt="user prompt",
        chat_history=[ChatMessage(role="system", content="system prompt")],
        error=error,
    )


@pytest.mark.asyncio
async def test_answer_response_embedding_error_contract():
    response = answer_response(
        answer_result("embedding_error", error="embedding unavailable"),
        instance="/api/v1/nlp/index/answer/1",
    )

    assert response.status_code == 502
    assert response.media_type == PROBLEM_MEDIA_TYPE
    content = body(response)
    assert content["code"] == "EMBEDDING_GENERATION_ERROR"
    assert content["detail"] == "embedding unavailable"
    assert content["telemetry"]["provider"] == "test-provider"


@pytest.mark.parametrize("debug", [False, True])
def test_answer_response_success_and_debug_fields(debug):
    response = answer_response(answer_result("success"), debug=debug)

    assert response.status_code == 200
    content = body(response)
    assert content["signal"] == ResponseSignal.RAG_ANSWER_SUCCESS.value
    assert content["answer"] == "grounded answer"
    assert content["telemetry"]["embedding_metrics"]["provider"] == "test-provider"
    assert content["telemetry"]["generation_metrics"]["provider"] == "test-provider"
    if debug:
        assert content["full_prompt"] == "user prompt"
        assert content["chat_history"] == [
            {"role": "system", "content": "system prompt"}
        ]
    else:
        assert "full_prompt" not in content
        assert "chat_history" not in content


def test_answer_response_no_relevant_context_contract():
    response = answer_response(
        answer_result(
            "no_relevant_context",
            answer="لم أجد هذه المعلومة في مستندات المشروع.",
        ),
        debug=True,
    )

    assert response.status_code == 200
    content = body(response)
    assert content["signal"] == ResponseSignal.NO_RELEVANT_CONTEXT.value
    assert content["answer"] == "لم أجد هذه المعلومة في مستندات المشروع."
    assert "generation_metrics" not in content["telemetry"]


@pytest.mark.parametrize(
    ("outcome", "error", "expected_detail"),
    [
        ("generation_error", "generation unavailable", "generation unavailable"),
        ("generation_error", None, "Failed to generate RAG answer."),
        ("no_documents", None, "Failed to generate RAG answer."),
    ],
)
def test_answer_response_non_success_uses_error_fallback(
    outcome,
    error,
    expected_detail,
):
    response = answer_response(
        answer_result(
            outcome,
            error=error,
            generation_success=False,
        ),
        instance="/api/v1/nlp/index/answer/1",
    )

    assert response.status_code == 502
    assert response.media_type == PROBLEM_MEDIA_TYPE
    content = body(response)
    assert content["code"] == "RAG_ANSWER_ERROR"
    assert content["detail"] == expected_detail
