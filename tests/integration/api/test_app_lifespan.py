from types import SimpleNamespace
from typing import Annotated
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from minirag import main


@pytest.mark.asyncio
async def test_application_lifespan_builds_exposes_and_closes_container(
    monkeypatch, caplog,
):
    container = type("FakeContainer", (), {})()
    container.close = AsyncMock()
    build_container = AsyncMock(return_value=container)
    monkeypatch.setattr(main, "build_container", build_container)
    monkeypatch.setattr(
        main, "get_settings", lambda: SimpleNamespace(AUTH_ENABLED=False)
    )

    app = FastAPI()
    async with main.lifespan(app):
        build_container.assert_awaited_once_with()
        assert app.state.container is container

    container.close.assert_awaited_once_with()
    assert app.state.container is None
    assert caplog.text.count(
        "Authentication is DISABLED; every endpoint is public"
    ) == 1


@pytest.mark.asyncio
async def test_application_lifespan_clears_container_when_shutdown_fails(
    monkeypatch,
):
    container = type("FakeContainer", (), {})()
    container.close = AsyncMock(side_effect=RuntimeError("close failed"))
    monkeypatch.setattr(
        main,
        "build_container",
        AsyncMock(return_value=container),
    )
    monkeypatch.setattr(
        main, "get_settings", lambda: SimpleNamespace(AUTH_ENABLED=False)
    )

    app = FastAPI()
    with pytest.raises(RuntimeError, match="close failed"):
        async with main.lifespan(app):
            assert app.state.container is container

    assert app.state.container is None


def test_container_is_available_through_request_state(monkeypatch):
    from fastapi import Depends
    from fastapi.testclient import TestClient

    from minirag.api.deps import get_container

    container = type("FakeContainer", (), {"marker": "lifespan-state"})()
    container.close = AsyncMock()
    monkeypatch.setattr(
        main,
        "build_container",
        AsyncMock(return_value=container),
    )
    monkeypatch.setattr(
        main, "get_settings", lambda: SimpleNamespace(AUTH_ENABLED=False)
    )

    app = FastAPI(lifespan=main.lifespan)

    @app.get("/container")
    async def read_container(current_container: Annotated[object, Depends(get_container)],):
        return {"marker": current_container.marker}

    with TestClient(app) as client:
        response = client.get("/container")

    assert response.status_code == 200
    assert response.json() == {"marker": "lifespan-state"}
    container.close.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_container_close_disposes_database_even_if_vector_disconnect_fails():
    from minirag.bootstrap.container import Container

    engine = type("FakeEngine", (), {})()
    engine.dispose = AsyncMock()
    vector_client = type("FakeVectorClient", (), {})()
    vector_client.disconnect = AsyncMock(
        side_effect=RuntimeError("disconnect failed")
    )
    generation_client = type("FakeGenerationClient", (), {})()
    generation_client.close = AsyncMock(
        side_effect=RuntimeError("generation close failed")
    )
    embedding_client = type("FakeEmbeddingClient", (), {})()
    embedding_client.close = AsyncMock()

    container = Container(
        settings=None,
        db_engine=engine,
        db_session_factory=None,
        generation_client=generation_client,
        embedding_client=embedding_client,
        vectordb_client=vector_client,
        loader_registry=None,
        chunker_factory=None,
        processing_semaphore=None,
        ingest_file=None,
        process_project=None,
        index_project=None,
        search_project=None,
        answer_question=None,
        get_available_formats=None,
    )

    with pytest.raises(RuntimeError, match="disconnect failed"):
        await container.close()

    vector_client.disconnect.assert_awaited_once_with()
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_awaited_once_with()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_application_lifespan_does_not_expose_container_when_startup_fails(
    monkeypatch,
):
    startup_error = RuntimeError("container startup failed")
    build_container = AsyncMock(side_effect=startup_error)
    monkeypatch.setattr(main, "build_container", build_container)
    monkeypatch.setattr(
        main, "get_settings", lambda: SimpleNamespace(AUTH_ENABLED=False)
    )

    app = FastAPI()
    with pytest.raises(RuntimeError, match="container startup failed") as raised:
        async with main.lifespan(app):
            pytest.fail("lifespan must not yield after startup failure")

    assert raised.value is startup_error
    build_container.assert_awaited_once_with()
    assert not hasattr(app.state, "container")
