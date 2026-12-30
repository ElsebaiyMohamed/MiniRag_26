"""Direct tests for the application-layer exception contract."""

import pytest

from minirag.application.errors import (
    AssetAlreadyExists,
    DocumentLoadError,
    DomainError,
    FileStorageError,
    IngestFileError,
    ProjectNotFound,
    UnsupportedUploadType,
    UploadTooLarge,
)


@pytest.mark.parametrize(
    ("error_type", "expected_base"),
    [
        (UnsupportedUploadType, IngestFileError),
        (UploadTooLarge, IngestFileError),
        (FileStorageError, IngestFileError),
        (AssetAlreadyExists, IngestFileError),
        (IngestFileError, DomainError),
        (ProjectNotFound, DomainError),
    ],
)
def test_domain_error_inheritance(error_type, expected_base):
    assert issubclass(error_type, expected_base)


def test_document_load_error_is_not_an_http_domain_error():
    assert issubclass(DocumentLoadError, Exception)
    assert not issubclass(DocumentLoadError, DomainError)


@pytest.mark.parametrize(
    "error_type",
    [
        DomainError,
        DocumentLoadError,
        IngestFileError,
        UnsupportedUploadType,
        UploadTooLarge,
        FileStorageError,
        AssetAlreadyExists,
    ],
)
def test_simple_errors_preserve_message(error_type):
    error = error_type("operation failed")

    assert str(error) == "operation failed"
    assert error.args == ("operation failed",)


@pytest.mark.parametrize("include_project_id", [False, True])
def test_project_not_found_preserves_project_context(include_project_id):
    error = ProjectNotFound(42, include_project_id=include_project_id)

    assert error.project_id == 42
    assert error.include_project_id is include_project_id
    assert str(error) == "Project 42 was not found"
    assert error.args == ("Project 42 was not found",)
