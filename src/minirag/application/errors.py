"""Application-level errors and stable error codes.

The API layer maps each ErrorCode to an HTTP status and wire body
(1.x ResponseSignal JSON today; RFC 9457 Problem Details in v2.0.0).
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
    UNSUPPORTED_UPLOAD_TYPE = "UNSUPPORTED_UPLOAD_TYPE"
    UPLOAD_TOO_LARGE = "UPLOAD_TOO_LARGE"
    FILE_STORAGE_ERROR = "FILE_STORAGE_ERROR"
    ASSET_ALREADY_EXISTS = "ASSET_ALREADY_EXISTS"
    INVALID_CHUNK_PARAMS = "INVALID_CHUNK_PARAMS"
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


# Existing 1.x domain exceptions retained during the incremental migration to ErrorCode.
class DomainError(Exception):
    """Base class for errors with an HTTP-facing application contract."""


class DocumentLoadError(Exception):
    """A document could not be decoded or parsed during processing."""


class IngestFileError(DomainError):
    """Base exception for file ingestion failures."""


class UnsupportedUploadType(IngestFileError):
    """The extension or MIME type is not supported."""


class UploadTooLarge(IngestFileError):
    """The uploaded file exceeds the configured size limit."""


class FileStorageError(IngestFileError):
    """The uploaded file could not be stored."""


class AssetAlreadyExists(IngestFileError):
    """An asset with the same name already exists in the project."""


class ProjectNotFound(DomainError):
    """An operation targeted a project that does not exist."""

    def __init__(self, project_id: int, *, include_project_id: bool = False):
        self.project_id = project_id
        self.include_project_id = include_project_id
        super().__init__(f"Project {project_id} was not found")
