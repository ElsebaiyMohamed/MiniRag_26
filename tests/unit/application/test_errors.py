import httpx
import pytest
from fastapi import FastAPI

from minirag.api.handlers import (
    ERROR_CODE_RESPONSES,
    PROBLEM_MEDIA_TYPE,
    install_exception_handlers,
)
from minirag.application.errors import ApplicationError, ErrorCode


def _make_app(error: ApplicationError) -> FastAPI:
    app = FastAPI()
    install_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise error

    return app


@pytest.mark.asyncio
@pytest.mark.parametrize(("code", "spec"), sorted(ERROR_CODE_RESPONSES.items()))
async def test_application_error_maps_to_rfc9457_problem_details(code, spec):
    extra = {"project_id": 7} if code is ErrorCode.PROJECT_NOT_FOUND else None
    app = _make_app(ApplicationError(code, "boom", extra=extra))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/boom")

    assert response.status_code == spec.status_code
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    expected_body = {
        "type": f"urn:minirag:error:{code.value.lower().replace('_', '-')}",
        "title": spec.title,
        "status": spec.status_code,
        "detail": "boom",
        "instance": "/boom",
        "code": code.value,
    }
    if code is ErrorCode.PROJECT_NOT_FOUND:
        expected_body["project_id"] = 7
    assert response.json() == expected_body


@pytest.mark.asyncio
async def test_every_error_code_has_a_problem_spec():
    assert set(ERROR_CODE_RESPONSES) == set(ErrorCode)
