import logging

import httpx
import pytest
from fastapi import FastAPI

from minirag.api.handlers import install_exception_handlers
from minirag.application.errors import (
    AssetAlreadyExists,
    DomainError,
    FileStorageError,
    IngestFileError,
    ProjectNotFound,
    UnsupportedUploadType,
    UploadTooLarge,
)
from minirag.models.enums import ResponseSignal


def build_app(error):
    app = FastAPI()
    install_exception_handlers(app)

    @app.get("/trigger")
    async def trigger():
        raise error

    return app


@pytest.mark.asyncio
async def test_unmapped_domain_error_returns_generic_internal_error(caplog):
    caplog.set_level(logging.ERROR, logger="api.handlers")
    app = build_app(DomainError("sensitive internal detail"))

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal application error"}
    assert "Unmapped domain error: DomainError" in caplog.text
    assert "sensitive internal detail" not in response.text


@pytest.mark.asyncio
async def test_file_storage_error_logs_original_cause(caplog):
    cause = OSError("disk unavailable")
    error = FileStorageError("storage operation failed")
    error.__cause__ = cause
    app = build_app(error)

    caplog.set_level(logging.ERROR, logger="api.handlers")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 500
    assert response.json() == {"signal": "file upload failed"}
    assert "File storage operation failed: disk unavailable" in caplog.text
    assert any(
        record.exc_info and record.exc_info[1] is cause
        for record in caplog.records
    )


@pytest.mark.parametrize(
    ("error", "status_code", "expected"),
    [
        (
            IngestFileError("ingestion failed"),
            500,
            {"signal": ResponseSignal.FILE_UPLOAD_FAILED.value},
        ),
        (
            UnsupportedUploadType("unsupported"),
            400,
            {"signal": ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value},
        ),
        (
            UploadTooLarge("too large"),
            400,
            {"signal": ResponseSignal.FILE_SIZE_EXCEEDED.value},
        ),
        (
            AssetAlreadyExists("already exists"),
            409,
            {"signal": ResponseSignal.ASSET_ALREADY_EXISTS.value},
        ),
        (
            ProjectNotFound(42),
            404,
            {"signal": ResponseSignal.PROJECT_NOT_FOUND.value},
        ),
    ],
)
@pytest.mark.asyncio
async def test_mapped_domain_errors_return_their_declared_http_contract(
    error, status_code, expected
):
    app = build_app(error)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == status_code
    assert response.json() == expected


@pytest.mark.asyncio
async def test_project_not_found_omits_project_id_by_default():
    app = build_app(ProjectNotFound(73))

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 404
    assert response.json() == {"signal": ResponseSignal.PROJECT_NOT_FOUND.value}
