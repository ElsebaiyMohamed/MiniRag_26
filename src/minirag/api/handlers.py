import logging
from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from minirag.application.errors import ApplicationError, ErrorCode

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"


@dataclass(frozen=True)
class ProblemSpec:
    status_code: int
    title: str
    default_detail: str


ERROR_CODE_RESPONSES: dict[ErrorCode, ProblemSpec] = {
    ErrorCode.BAD_REQUEST: ProblemSpec(400, "Bad request", "The request could not be processed."),
    ErrorCode.VALIDATION_FAILED: ProblemSpec(
        422, "Validation failed", "Request validation failed."
    ),
    ErrorCode.UNAUTHENTICATED: ProblemSpec(
        401, "Authentication required", "Authentication credentials are missing or invalid."
    ),
    ErrorCode.ACCESS_DENIED: ProblemSpec(
        403, "Access denied", "You do not have permission to perform this action."
    ),
    ErrorCode.NOT_FOUND: ProblemSpec(404, "Not found", "The requested resource was not found."),
    ErrorCode.INTERNAL_ERROR: ProblemSpec(
        500, "Internal server error", "An unexpected error occurred."
    ),
    ErrorCode.PROJECT_NOT_FOUND: ProblemSpec(
        404, "Project not found", "The specified project does not exist."
    ),
    ErrorCode.NO_FILES_ERROR: ProblemSpec(
        404, "No files found", "No uploaded files were found for this project."
    ),
    ErrorCode.UNSUPPORTED_UPLOAD_TYPE: ProblemSpec(
        400, "Unsupported upload type", "The uploaded file type or MIME type is not supported."
    ),
    ErrorCode.UPLOAD_TOO_LARGE: ProblemSpec(
        400, "Upload too large", "The uploaded file exceeds the configured size limit."
    ),
    ErrorCode.FILE_STORAGE_ERROR: ProblemSpec(
        500, "File storage error", "The uploaded file could not be stored."
    ),
    ErrorCode.ASSET_ALREADY_EXISTS: ProblemSpec(
        409, "Asset already exists", "An asset with the same name already exists in this project."
    ),
    ErrorCode.INVALID_CHUNK_PARAMS: ProblemSpec(
        400,
        "Invalid chunk parameters",
        "Chunk size must be positive and overlap size must be between 0 and chunk size.",
    ),
    ErrorCode.INSERT_INTO_VECTORDB_ERROR: ProblemSpec(
        400, "Vector indexing failed", "Failed to insert document chunks into the vector store."
    ),
    ErrorCode.EMBEDDING_GENERATION_ERROR: ProblemSpec(
        502, "Embedding generation failed", "Failed to generate embeddings for the request."
    ),
    ErrorCode.VECTORDB_SEARCH_ERROR: ProblemSpec(
        502, "Vector search failed", "Failed to search the vector store."
    ),
    ErrorCode.RAG_ANSWER_ERROR: ProblemSpec(
        502, "Answer generation failed", "Failed to generate a grounded answer."
    ),
}

_HTTP_STATUS_CODES: dict[int, ErrorCode] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.ACCESS_DENIED,
    404: ErrorCode.NOT_FOUND,
    422: ErrorCode.VALIDATION_FAILED,
}


def problem_response(
    status_code: int,
    code: ErrorCode,
    title: str,
    detail: str,
    instance: str,
    *,
    extra: Mapping[str, object] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build an RFC 9457 Problem Details JSON response."""
    slug = code.value.lower().replace("_", "-")
    content: dict[str, object] = {
        "type": f"urn:minirag:error:{slug}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "code": code.value,
    }
    if extra:
        content.update(extra)
    return JSONResponse(
        status_code=status_code,
        content=content,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=dict(headers) if headers else None,
    )


def problem_for_code(
    code: ErrorCode,
    instance: str,
    *,
    detail: str | None = None,
    extra: Mapping[str, object] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build a Problem Details response using the canonical spec for ``code``."""
    spec = ERROR_CODE_RESPONSES.get(code)
    if spec is None:
        logger.error("Unmapped application error code: %s", code)
        internal = ERROR_CODE_RESPONSES[ErrorCode.INTERNAL_ERROR]
        return problem_response(
            internal.status_code,
            ErrorCode.INTERNAL_ERROR,
            internal.title,
            internal.default_detail,
            instance,
        )
    return problem_response(
        spec.status_code,
        code,
        spec.title,
        detail or spec.default_detail,
        instance,
        extra=extra,
        headers=headers,
    )


def http_exception_problem(
    error: StarletteHTTPException,
    instance: str,
) -> JSONResponse:
    """Convert an HTTPException into an RFC 9457 Problem Details response."""
    code = _HTTP_STATUS_CODES.get(
        error.status_code,
        ErrorCode.INTERNAL_ERROR if error.status_code >= 500 else ErrorCode.BAD_REQUEST,
    )
    spec = ERROR_CODE_RESPONSES[code]
    detail = error.detail if isinstance(error.detail, str) else spec.default_detail
    return problem_response(
        error.status_code,
        code,
        spec.title,
        detail,
        instance,
        headers=error.headers,
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def handle_application_error(
        request: Request,
        error: ApplicationError,
    ) -> JSONResponse:
        if error.code is ErrorCode.FILE_STORAGE_ERROR:
            cause = error.__cause__ or error
            logger.error(
                "File storage operation failed: %s",
                cause,
                exc_info=(type(cause), cause, cause.__traceback__),
            )

        return problem_for_code(
            error.code,
            request.url.path,
            detail=error.detail,
            extra=error.extra,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(part) for part in item.get("loc", ())),
                "message": item.get("msg", "Invalid value"),
            }
            for item in error.errors()
        ]
        return problem_for_code(
            ErrorCode.VALIDATION_FAILED,
            request.url.path,
            extra={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        error: StarletteHTTPException,
    ) -> JSONResponse:
        return http_exception_problem(error, request.url.path)

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(
        request: Request,
        error: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return problem_for_code(
            ErrorCode.INTERNAL_ERROR,
            request.url.path,
        )
