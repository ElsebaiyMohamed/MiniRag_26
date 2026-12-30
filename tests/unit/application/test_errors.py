import httpx
import pytest
from fastapi import FastAPI

from minirag.api.handlers import ERROR_CODE_RESPONSES, install_exception_handlers
from minirag.application.errors import ApplicationError, ErrorCode


def _make_app(error: ApplicationError) -> FastAPI:
    app = FastAPI()
    install_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise error

    return app


@pytest.mark.asyncio
@pytest.mark.parametrize(("code", "expected"), sorted(ERROR_CODE_RESPONSES.items()))
async def test_application_error_maps_to_expected_status_and_signal(code, expected):
    app = _make_app(ApplicationError(code, "boom", extra={"project_id": 7} if code is ErrorCode.PROJECT_NOT_FOUND else None))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/boom")

    assert response.status_code == expected.status_code
    expected_body = {"signal": expected.signal.value}
    if code is ErrorCode.PROJECT_NOT_FOUND:
        expected_body["project_id"] = 7
    assert response.json() == expected_body


@pytest.mark.asyncio
async def test_unmapped_application_error_returns_500():
    app = _make_app(ApplicationError(ErrorCode.INTERNAL_ERROR, "unexpected"))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/boom")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal application error"}
