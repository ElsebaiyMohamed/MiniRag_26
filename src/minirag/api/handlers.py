import logging
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from minirag.application.errors import (
    ApplicationError,
    AssetAlreadyExists,
    DomainError,
    ErrorCode,
    FileStorageError,
    IngestFileError,
    ProjectNotFound,
    UnsupportedUploadType,
    UploadTooLarge,
)
from minirag.models.enums import ResponseSignal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ErrorResponse:
    status_code: int
    signal: ResponseSignal


ERROR_CODE_RESPONSES: dict[ErrorCode, ErrorResponse] = {
    ErrorCode.UNSUPPORTED_UPLOAD_TYPE: ErrorResponse(
        400, ResponseSignal.FILE_TYPE_NOT_SUPPORTED
    ),
    ErrorCode.UPLOAD_TOO_LARGE: ErrorResponse(
        400, ResponseSignal.FILE_SIZE_EXCEEDED
    ),
    ErrorCode.INVALID_CHUNK_PARAMS: ErrorResponse(
        400, ResponseSignal.INVALID_CHUNK_PARAMS
    ),
    ErrorCode.ASSET_ALREADY_EXISTS: ErrorResponse(
        409, ResponseSignal.ASSET_ALREADY_EXISTS
    ),
    ErrorCode.FILE_STORAGE_ERROR: ErrorResponse(
        500, ResponseSignal.FILE_UPLOAD_FAILED
    ),
    ErrorCode.PROJECT_NOT_FOUND: ErrorResponse(
        404, ResponseSignal.PROJECT_NOT_FOUND
    ),
    ErrorCode.EMBEDDING_GENERATION_ERROR: ErrorResponse(
        502, ResponseSignal.EMBEDDING_GENERATION_ERROR
    ),
    ErrorCode.VECTORDB_SEARCH_ERROR: ErrorResponse(
        502, ResponseSignal.VECTORDB_SEARCH_ERROR
    ),
    ErrorCode.RAG_ANSWER_ERROR: ErrorResponse(
        502, ResponseSignal.RAG_ANSWER_ERROR
    ),
}

DOMAIN_ERROR_RESPONSES = {
    IngestFileError: ErrorResponse(500, ResponseSignal.FILE_UPLOAD_FAILED),
    UnsupportedUploadType: ErrorResponse(
        400, ResponseSignal.FILE_TYPE_NOT_SUPPORTED
    ),
    UploadTooLarge: ErrorResponse(400, ResponseSignal.FILE_SIZE_EXCEEDED),
    AssetAlreadyExists: ErrorResponse(
        409, ResponseSignal.ASSET_ALREADY_EXISTS
    ),
    FileStorageError: ErrorResponse(500, ResponseSignal.FILE_UPLOAD_FAILED),
    ProjectNotFound: ErrorResponse(404, ResponseSignal.PROJECT_NOT_FOUND),
}


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def handle_application_error(
        request: Request,
        error: ApplicationError,
    ) -> JSONResponse:
        response = ERROR_CODE_RESPONSES.get(error.code)
        if response is None:
            logger.error("Unmapped application error code: %s", error.code)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal application error"},
            )

        if error.code is ErrorCode.FILE_STORAGE_ERROR:
            cause = error.__cause__ or error
            logger.error(
                "File storage operation failed: %s",
                cause,
                exc_info=(type(cause), cause, cause.__traceback__),
            )

        content: dict[str, object] = {"signal": response.signal.value, **error.extra}
        return JSONResponse(status_code=response.status_code, content=content)

    @app.exception_handler(DomainError)
    async def handle_domain_error(
        request: Request,
        error: DomainError,
    ) -> JSONResponse:
        response = DOMAIN_ERROR_RESPONSES.get(type(error))
        if response is None:
            logger.error("Unmapped domain error: %s", type(error).__name__)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal application error"},
            )

        if isinstance(error, FileStorageError):
            cause = error.__cause__ or error
            logger.error(
                "File storage operation failed: %s",
                cause,
                exc_info=(type(cause), cause, cause.__traceback__),
            )

        content = {"signal": response.signal.value}
        if isinstance(error, ProjectNotFound) and error.include_project_id:
            content["project_id"] = error.project_id

        return JSONResponse(
            status_code=response.status_code,
            content=content,
        )
