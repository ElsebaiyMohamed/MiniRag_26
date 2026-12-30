from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from minirag.bootstrap.about import ABOUT
from minirag.helpers import get_settings
from minirag.main import app as application
from minirag.routes.base import base_router


def build_version_test_app():
    test_app = FastAPI(version=application.version)
    test_app.include_router(base_router)
    test_app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    return test_app


def test_version_endpoint():
    test_app = build_version_test_app()
    with TestClient(test_app) as client:
        response = client.get("/version")

    assert response.status_code == 200
    assert response.json() == {"version": ABOUT.version}


def test_root_endpoint_is_simple():
    test_app = build_version_test_app()
    with TestClient(test_app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_about_endpoint_uses_pyproject_metadata():
    test_app = build_version_test_app()
    with TestClient(test_app) as client:
        response = client.get("/about")

    assert response.status_code == 200
    assert response.json() == {
        "name": ABOUT.name,
        "version": ABOUT.version,
        "description": ABOUT.description,
    }


def test_formats_endpoint_returns_supported_disabled_and_unimplemented_formats():
    from minirag.api.deps import get_available_formats_use_case
    from minirag.application.use_cases.get_available_formats import (
        AvailableFormatsResult,
        DisabledFormat,
    )

    test_app = build_version_test_app()

    class FakeFormatsUseCase:
        def execute(self):
            return AvailableFormatsResult(
                supported=[".txt", ".md"],
                disabled=[
                    DisabledFormat(".pdf", "Missing optional dependency")
                ],
                not_implemented=[".rtf"],
            )

    test_app.dependency_overrides[get_available_formats_use_case] = (
        lambda: FakeFormatsUseCase()
    )

    with TestClient(test_app) as client:
        response = client.get("/formats")

    assert response.status_code == 200
    assert response.json() == {
        "supported": [".txt", ".md"],
        "disabled": [
            {
                "extension": ".pdf",
                "reason": "Missing optional dependency",
            }
        ],
        "not_implemented": [".rtf"],
    }
