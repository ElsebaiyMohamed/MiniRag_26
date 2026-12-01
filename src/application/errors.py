"""Domain errors raised by application use cases."""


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
