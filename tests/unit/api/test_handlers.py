import logging

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from minirag.api.handlers import PROBLEM_MEDIA_TYPE, install_exception_handlers
from minirag.application.errors import ApplicationError, ErrorCode


def build_app(handler):
    app = FastAPI()
    install_exception_handlers(app)
    app.get("/trigger")(handler)
    return app


@pytest.mark.asyncio
async def test_file_storage_error_logs_original_cause(caplog):
    cause = OSError("disk unavailable")
    error = ApplicationError(
        ErrorCode.FILE_STORAGE_ERROR,
        "The uploaded file could not be stored.",
    )
    error.__cause__ = cause

    async def trigger():
        raise error

    app = build_app(trigger)
    caplog.set_level(logging.ERROR, logger="minirag.api.handlers")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    assert response.json() == {
        "type": "urn:minirag:error:file-storage-error",
        "title": "File storage error",
        "status": 500,
        "detail": "The uploaded file could not be stored.",
        "instance": "/trigger",
        "code": "FILE_STORAGE_ERROR",
    }
    assert "File storage operation failed: disk unavailable" in caplog.text
    assert any(
        record.exc_info and record.exc_info[1] is cause
        for record in caplog.records
    )


@pytest.mark.asyncio
async def test_validation_error_returns_422_problem_details_with_errors_list():
    app = FastAPI()
    install_exception_handlers(app)

    @app.get("/items/{item_id}")
    async def get_item(item_id: int):
        return {"item_id": item_id}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/items/not-an-int")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["type"] == "urn:minirag:error:validation-failed"
    assert body["title"] == "Validation failed"
    assert body["status"] == 422
    assert body["instance"] == "/items/not-an-int"
    assert body["code"] == "VALIDATION_FAILED"
    assert isinstance(body["errors"], list) and body["errors"]
    assert body["errors"][0]["field"] == "path.item_id"


@pytest.mark.asyncio
async def test_http_exception_returns_problem_details_and_preserves_headers():
    async def trigger():
        raise HTTPException(
            status_code=401,
            detail="Missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    app = build_app(trigger)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 401
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    assert response.headers["www-authenticate"] == "ApiKey"
    assert response.json() == {
        "type": "urn:minirag:error:unauthenticated",
        "title": "Authentication required",
        "status": 401,
        "detail": "Missing API key",
        "instance": "/trigger",
        "code": "UNAUTHENTICATED",
    }


@pytest.mark.asyncio
async def test_unhandled_exception_returns_500_problem_details_without_leaking():
    async def trigger():
        raise RuntimeError("secret database password")

    app = build_app(trigger)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    assert response.json() == {
        "type": "urn:minirag:error:internal-error",
        "title": "Internal server error",
        "status": 500,
        "detail": "An unexpected error occurred.",
        "instance": "/trigger",
        "code": "INTERNAL_ERROR",
    }
    assert "secret database password" not in response.text


@pytest.mark.asyncio
async def test_project_not_found_omits_project_id_by_default():
    async def trigger():
        raise ApplicationError(ErrorCode.PROJECT_NOT_FOUND, "Project 73 was not found.")

    app = build_app(trigger)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/trigger")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    assert response.json() == {
        "type": "urn:minirag:error:project-not-found",
        "title": "Project not found",
        "status": 404,
        "detail": "Project 73 was not found.",
        "instance": "/trigger",
        "code": "PROJECT_NOT_FOUND",
    }
