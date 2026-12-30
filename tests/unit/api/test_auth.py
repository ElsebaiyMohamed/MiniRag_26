import hashlib
import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from minirag.api import auth
from minirag.helpers import get_settings
from minirag.helpers.config import Settings
from minirag.main import app as application
from minirag.routes.base import base_router


def make_settings(
    *,
    enabled=True,
    api_keys="",
    metrics_token=None,
    protect_docs=True,
    header_name="X-API-Key",
):
    return SimpleNamespace(
        AUTH_ENABLED=enabled,
        API_KEYS=api_keys,
        AUTH_HEADER=header_name,
        AUTH_PROTECT_DOCS=protect_docs,
        METRICS_TOKEN=SecretStr(metrics_token) if metrics_token is not None else None,
    )


def make_test_app(settings):
    app = FastAPI()
    app.include_router(base_router)
    app.dependency_overrides[get_settings] = lambda: settings
    return app


@pytest.mark.asyncio
async def test_auth_disabled_preserves_router_access():
    app = make_test_app(make_settings(enabled=False))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/version")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_enabled_auth_rejects_missing_and_invalid_keys():
    valid_key = "client-secret"
    digest = hashlib.sha256(valid_key.encode()).hexdigest()
    app = make_test_app(make_settings(api_keys=digest))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        missing = await client.get("/version")
        invalid = await client.get("/version", headers={"X-API-Key": "wrong"})
    for response in (missing, invalid):
        assert response.status_code == 401
        assert response.json() == {"detail": {"signal": "UNAUTHORIZED"}}
        assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        {"X-API-Key": "client-secret"},
        {"Authorization": "Bearer client-secret"},
    ],
)
async def test_enabled_auth_accepts_configured_header_and_bearer(headers):
    digest = hashlib.sha256(b"client-secret").hexdigest()
    app = make_test_app(make_settings(api_keys=digest))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/version", headers=headers)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_auth_respects_configured_header_name():
    digest = hashlib.sha256(b"client-secret").hexdigest()
    app = make_test_app(
        make_settings(api_keys=digest, header_name="X-Client-Key")
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/version", headers={"X-Client-Key": "client-secret"}
        )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_auth_logs_only_matching_key_index(caplog):
    key = "sensitive-client-key"
    digest = hashlib.sha256(key.encode()).hexdigest()
    second_digest = hashlib.sha256(b"another-key").hexdigest()

    app = make_test_app(make_settings(api_keys=f"{second_digest},{digest}"))
    caplog.set_level(logging.INFO, logger="minirag.api.auth")


    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/version", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert "key#2" in caplog.text
    assert key not in caplog.text
    assert digest not in caplog.text
    assert second_digest not in caplog.text


@pytest.mark.asyncio
async def test_timing_safe_comparison_is_used(monkeypatch):
    key = "client-secret"
    digest = hashlib.sha256(key.encode()).hexdigest()
    calls = []
    real_compare_digest = auth.hmac.compare_digest

    def recording_compare_digest(left, right):
        calls.append((left, right))
        return real_compare_digest(left, right)

    monkeypatch.setattr(auth.hmac, "compare_digest", recording_compare_digest)
    app = make_test_app(make_settings(api_keys=digest))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/version", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert calls == [(digest, digest)]


@pytest.mark.asyncio
async def test_metrics_accepts_api_key_or_dedicated_metrics_token(monkeypatch):
    api_key = "client-secret"
    digest = hashlib.sha256(api_key.encode()).hexdigest()
    settings = make_settings(api_keys=digest, metrics_token="prometheus-secret")
    application.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr("minirag.main.get_settings", lambda: settings)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        missing = await client.get("/metrics")
        api_key_response = await client.get(
            "/metrics", headers={"X-API-Key": api_key}
        )
        metrics_token_response = await client.get(
            "/metrics", headers={"Authorization": "Bearer prometheus-secret"}
        )

    assert missing.status_code == 401
    assert api_key_response.status_code == 200
    assert metrics_token_response.status_code == 200
    application.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_health_is_public_and_docs_follow_auth_protection_setting(monkeypatch):
    settings = make_settings(api_keys=hashlib.sha256(b"client-secret").hexdigest())
    application.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr("minirag.main.get_settings", lambda: settings)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        health = await client.get("/health")
        docs = await client.get("/docs")
        openapi = await client.get("/openapi.json")

    assert health.status_code == 200
    assert docs.status_code == 401
    assert openapi.status_code == 401

    settings.AUTH_PROTECT_DOCS = False
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        docs = await client.get("/docs")
        openapi = await client.get("/openapi.json")

    assert docs.status_code == 200
    assert openapi.status_code == 200
    application.dependency_overrides.clear()



def _settings_values(**overrides):
    values = {
        "POSTGRES_USERNAME": "postgres",
        "POSTGRES_PASSWORD": "password",
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": 5432,
        "POSTGRES_MAIN_DATABASE": "minirag26",
        "APP_NAME": "MiniRag_26",
        "APP_DESCRIPTION": "Test app",
        "FILE_ALLOWED_EXTENTIONS": ["text/plain"],
        "FILE_MAX_SIZE_IN_MB": 10,
        "FILE_DEAFAULT_CHUNK_SIZE": 1024,
        "VECTOR_DB_PGVEC_INDEX_THRESHOLD": 1500,
        "GENERATION_BACKEND": "LOCAL",
        "EMBEDDING_BACKEND": "LOCAL",
        "OPENAI_API_KEY": "",
        "COHERE_API_KEY": "",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_settings_require_sha256_hashes_when_authentication_is_enabled():
    with pytest.raises(ValueError, match="at least one SHA-256 hash"):
        _settings_values(AUTH_ENABLED=True)

    with pytest.raises(ValueError, match="SHA-256 hex digests"):
        _settings_values(AUTH_ENABLED=True, API_KEYS="plaintext-key")

    digest = hashlib.sha256(b"client-secret").hexdigest()
    settings = _settings_values(
        AUTH_ENABLED=True,
        API_KEYS=f"{digest},{hashlib.sha256(b'next-key').hexdigest()}",
    )
    assert settings.AUTH_ENABLED is True

    with pytest.raises(ValueError, match="valid HTTP header name"):
        _settings_values(AUTH_HEADER="invalid header name")


@pytest.mark.asyncio
async def test_metrics_token_does_not_authorize_application_routes():
    digest = hashlib.sha256(b"client-secret").hexdigest()
    app = make_test_app(
        make_settings(api_keys=digest, metrics_token="prometheus-secret")
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/version",
            headers={"Authorization": "Bearer prometheus-secret"},
        )
    assert response.status_code == 401



@pytest.mark.asyncio
async def test_configured_authorization_header_accepts_bearer_key():
    digest = hashlib.sha256(b"client-secret").hexdigest()
    app = make_test_app(
        make_settings(api_keys=digest, header_name="Authorization")
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/version",
            headers={"Authorization": "Bearer client-secret"},
        )

    assert response.status_code == 200
