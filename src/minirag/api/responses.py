from dataclasses import asdict

from fastapi import status
from fastapi.responses import JSONResponse

from minirag.application.use_cases.answer_question import AnswerQuestionResult
from minirag.application.use_cases.index_project import IndexProjectResult
from minirag.application.use_cases.ingest_file import IngestFileResult
from minirag.application.use_cases.process_project import ProcessProjectResult
from minirag.application.use_cases.search_project import SearchProjectResult
from minirag.models.enums import ResponseSignal


def upload_response(result: IngestFileResult) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
            "file_id": result.file_id,
        },
    )


def process_response(result: ProcessProjectResult) -> JSONResponse:
    if result.outcome == "no_files":
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.NO_FILES_ERROR.value},
        )

    if result.outcome == "already_processed":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.FILES_ALREADY_PROCESSED.value,
                "total_no_files": result.total_no_files,
                "no_files_proceeds": 0,
                "no_files_success": 0,
                "no_records_added": 0,
                "file_results": [],
            },
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "signal": ResponseSignal.PROCESSING_SUCCESS.value,
            "total_no_files": result.total_no_files,
            "no_files_proceeds": result.no_files_proceeds,
            "no_files_success": result.no_files_success,
            "no_records_added": result.no_records_added,
            "file_results": [
                asdict(file_result)
                for file_result in result.file_results
            ],
        },
    )


def index_response(result: IndexProjectResult) -> JSONResponse:
    insertion_status = {
        "project_status_before_run": result.project_status_before_run,
        "call_status": result.call_status,
    }
    if result.failed_chunk_ids:
        insertion_status["failed_chunk_ids"] = result.failed_chunk_ids

    if result.outcome == "no_files":
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.NO_FILES_ERROR.value},
        )

    if result.outcome == "nothing_to_index":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.NO_FILES_TO_BE_INDEXED.value,
                "insertion_status": insertion_status,
            },
        )

    if result.outcome == "needs_chunking":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.FILES_NEED_CHUNKING.value,
                "insertion_status": insertion_status,
            },
        )

    if result.outcome in {"collection_error", "failed"}:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "signal": ResponseSignal.INSERT_INTO_VECTORDB_ERROR.value,
                "insertion_status": insertion_status,
            },
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "signal": ResponseSignal.INSERT_INTO_VECTOR_DATABASE_SUCCESS.value,
            "insertion_status": insertion_status,
        },
    )


def search_response(result: SearchProjectResult) -> JSONResponse:
    telemetry = asdict(result.telemetry)

    if result.outcome == "embedding_error":
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "signal": ResponseSignal.EMBEDDING_GENERATION_ERROR.value,
                "error": result.telemetry.error_message,
                "telemetry": telemetry,
            },
        )

    if result.outcome == "success":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.VECTORDB_SEARCH_SUCCESS.value,
                "result": [
                    {"text": document.text, "score": document.score}
                    for document in result.documents
                ],
                "telemetry": telemetry,
            },
        )

    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={
            "signal": ResponseSignal.VECTORDB_SEARCH_ERROR.value,
            "telemetry": telemetry,
        },
    )


def answer_response(
    result: AnswerQuestionResult,
    *,
    debug: bool = False,
) -> JSONResponse:
    embedding_telemetry = asdict(result.embedding_telemetry)

    if result.outcome == "embedding_error":
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "signal": ResponseSignal.EMBEDDING_GENERATION_ERROR.value,
                "error": result.error,
                "telemetry": embedding_telemetry,
            },
        )

    if result.outcome == "success":
        content = {
            "signal": ResponseSignal.RAG_ANSWER_SUCCESS.value,
            "answer": result.answer,
            "telemetry": {
                "generation_metrics": asdict(result.generation_telemetry),
                "embedding_metrics": embedding_telemetry,
            },
        }
        if debug:
            content["full_prompt"] = result.full_prompt
            content["chat_history"] = [
                asdict(message) for message in result.chat_history or []
            ]
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=content,
        )

    if result.outcome == "no_relevant_context":
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "signal": ResponseSignal.NO_RELEVANT_CONTEXT.value,
                "answer": result.answer,
                "telemetry": {"embedding_metrics": embedding_telemetry},
            },
        )

    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={
            "signal": ResponseSignal.RAG_ANSWER_ERROR.value,
            "error": result.error or "Failed to generate RAG answer",
            "telemetry": embedding_telemetry,
        },
    )
