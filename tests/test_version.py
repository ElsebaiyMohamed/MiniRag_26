import tomllib
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

import __version__ as app_version
from helpers import get_settings
from main import app as application
from routes.base import base_router


def build_version_test_app():
    test_app = FastAPI(version=application.version)
    test_app.include_router(base_router)
    test_app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        APP_NAME="MiniRag_26",
        APP_DESCRIPTION="Question Answering System",
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    return test_app


def test_version_matches_pyproject():
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"

    with pyproject_path.open("rb") as file:
        expected_version = tomllib.load(file)["project"]["version"]

    assert app_version.__version__ == expected_version
    assert application.version == expected_version


def test_version_fallback_when_package_metadata_missing(monkeypatch):
    def raise_package_not_found(_package_name):
        raise PackageNotFoundError

    monkeypatch.setattr(app_version, "version", raise_package_not_found)

    expected_version = app_version._version_from_pyproject()

    assert app_version.get_app_version() == expected_version


def test_version_endpoint():
    test_app = build_version_test_app()
    with TestClient(test_app) as client:
        response = client.get("/version")

    assert response.status_code == 200
    assert response.json() == {"version": test_app.version}


def test_root_endpoint_uses_canonical_version():
    test_app = build_version_test_app()
    with TestClient(test_app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json()["version"] == test_app.version
