"""Application-level errors and stable error codes.

The API layer maps each ``ErrorCode`` to an HTTP status and an
RFC 9457 Problem Details (``application/problem+json``) response.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    BAD_REQUEST = "BAD_REQUEST"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    ACCESS_DENIED = "ACCESS_DENIED"
    NOT_FOUND = "NOT_FOUND"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    PROJECT_NOT_FOUND = "PROJECT_NOT_FOUND"
    NO_FILES_ERROR = "NO_FILES_ERROR"
    UNSUPPORTED_UPLOAD_TYPE = "UNSUPPORTED_UPLOAD_TYPE"
    UPLOAD_TOO_LARGE = "UPLOAD_TOO_LARGE"
    FILE_STORAGE_ERROR = "FILE_STORAGE_ERROR"
    ASSET_ALREADY_EXISTS = "ASSET_ALREADY_EXISTS"
    INVALID_CHUNK_PARAMS = "INVALID_CHUNK_PARAMS"
    INSERT_INTO_VECTORDB_ERROR = "INSERT_INTO_VECTORDB_ERROR"
    EMBEDDING_GENERATION_ERROR = "EMBEDDING_GENERATION_ERROR"
    VECTORDB_SEARCH_ERROR = "VECTORDB_SEARCH_ERROR"
    RAG_ANSWER_ERROR = "RAG_ANSWER_ERROR"


class ApplicationError(Exception):
    """Framework-independent error raised by application use cases."""

    def __init__(
        self,
        code: ErrorCode,
        detail: str,
        *,
        extra: dict[str, object] | None = None,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.extra = extra or {}


class DocumentLoadError(Exception):
    """A document could not be decoded or parsed during processing."""
