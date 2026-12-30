import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import SecretStr

import minirag.bootstrap.container as container_module
from minirag.ingestion.loaders import create_default_loader_registry


class FakeLLMClient:
    embedding_size = 3

    def __init__(self):
        self.set_generation_model = Mock()
        self.set_embedding_model = Mock()
        self.close = AsyncMock()


class FakeLLMFactory:
    def __init__(self, settings, generation_client, embedding_client):
        self.settings = settings
        self.generation_client = generation_client
        self.embedding_client = embedding_client
        self.calls = []

    def create(self, provider):
        self.calls.append(provider)
        if provider == self.settings.GENERATION_BACKEND:
            return self.generation_client
        return self.embedding_client


class FakeVectorDBClient:
    def __init__(self, connect_error=None):
        self.connect = AsyncMock(side_effect=connect_error)
        self.disconnect = AsyncMock()


class FakeVectorDBFactory:
    def __init__(self, settings, db_client, client):
        self.settings = settings
        self.db_client = db_client
        self.client = client

    def create(self, provider):
        assert provider == self.settings.VECTORDB_BACKEND
        return self.client


def make_settings():
    return SimpleNamespace(
        POSTGRES_USERNAME="user",
        POSTGRES_PASSWORD=SecretStr("password"),
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
        POSTGRES_MAIN_DATABASE="minirag",
        PROCESSING_MAX_CONCURRENCY=2,
        EMBEDDING_BATCH_SIZE=None,
        INDEX_PAGE_SIZE=500,
        EMBEDDING_MAX_CONCURRENCY=1,
        EMBEDDING_MAX_RETRIES=3,
        EMBEDDING_RETRY_BASE_DELAY_SEC=0.5,
        RETRIEVAL_MIN_SCORE=None,
        GENERATION_BACKEND="OPENAI",
        GENERATION_MODEL_ID="generation-model",
        EMBEDDING_BACKEND="COHERE",
        EMBEDDING_MODEL_ID="embedding-model",
        EMBEDDING_MODEL_SIZE=3,
        VECTORDB_BACKEND="PGVECTOR",
        PRIMARY_LANG="en",
        DEFAULT_LANG="en",
        FILE_ALLOWED_EXTENTIONS=["text/plain"],
        FILE_MAX_SIZE_IN_MB=10,
        FILE_DEAFAULT_CHUNK_SIZE=1024,
        CSV_ROWS_PER_DOC=20,
        PAGE_WIDTH_MM=210,
        PAGE_HEIGHT_MM=297,
        PAGE_MARGIN_MM=20,
        PAGE_CHARACTER_WIDTH_MM=2.125,
        PAGE_LINE_HEIGHT_MM=5.14,
        CSV_ROWS_PER_PAGE=None,
        XLSX_ROWS_PER_PAGE=None,
        CSV_MAX_ROWS=100_000,
        XLSX_ROWS_PER_DOC=20,
        XLSX_MAX_CELLS=1_000_000,
        XLSX_SKIP_HIDDEN_SHEETS=True,
        EPUB_MAX_CHARS=5_000_000,
        EMBED_MAX_TOKENS=8192,
        CHUNKER="default",
        AR_NORMALIZE="off",
    )


def install_provider_fakes(monkeypatch, settings, vector_client):
    generation_client = FakeLLMClient()
    embedding_client = FakeLLMClient()
    llm_factory = FakeLLMFactory(
        settings,
        generation_client,
        embedding_client,
    )
    llm_module = ModuleType("minirag.stores.llm")
    llm_module.__path__ = []
    llm_module.LLMProviderFactory = lambda config: llm_factory
    templates_module = ModuleType("minirag.stores.llm.templates")
    templates_module.TemplateParser = lambda **kwargs: SimpleNamespace(
        language=kwargs["language"],
        default_language=kwargs["default_language"],
    )
    vector_module = ModuleType("minirag.stores.vectordb")
    vector_module.__path__ = []
    vector_module.VectorDBProviderFactory = (
        lambda config, db_client: FakeVectorDBFactory(
            config,
            db_client,
            vector_client,
        )
    )
    monkeypatch.setitem(sys.modules, "minirag.stores.llm", llm_module)
    monkeypatch.setitem(sys.modules, "minirag.stores.llm.templates", templates_module)
    monkeypatch.setitem(sys.modules, "minirag.stores.vectordb", vector_module)
    return llm_factory, generation_client, embedding_client


def patch_infrastructure(monkeypatch, engine, session_factory):
    loader_registry = create_default_loader_registry()

    monkeypatch.setattr(
        container_module,
        "create_async_engine",
        Mock(return_value=engine),
    )
    monkeypatch.setattr(
        container_module,
        "sessionmaker",
        Mock(return_value=session_factory),
    )

    monkeypatch.setattr(
        container_module,
        "create_default_loader_registry",
        lambda **kwargs: loader_registry,
    )
    monkeypatch.setattr(
        container_module,
        "create_default_chunker_factory",
        lambda **kwargs: object(),
    )
    for name in (
        "SqlAlchemyProjectRepository",
        "SqlAlchemyAssetRepository",
        "SqlAlchemyChunkRepository",
        "SqlAlchemyAssetProcessingRepository",
        "LocalFileStorage",
        "LocalAssetFileResolver",
        "PgVectorStoreAdapter",
        "LLMQueryEmbedder",
        "TemplateRAGPromptBuilder",
        "LLMAnswerGenerator",
    ):
        monkeypatch.setattr(
            container_module,
            name,
            lambda *args, **kwargs: object(),
        )
    monkeypatch.setattr(
        container_module,
        "LLMEmbedder",
        lambda client, **kwargs: SimpleNamespace(embedding_size=client.embedding_size),
    )


@pytest.mark.asyncio
async def test_build_container_wires_use_cases_and_connects_resources(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()
    vector_client = FakeVectorDBClient()
    patch_infrastructure(monkeypatch, engine, session_factory)
    llm_factory, generation_client, embedding_client = install_provider_fakes(
        monkeypatch, settings, vector_client
    )

    container = await container_module.build_container(settings)

    assert container.db_engine is engine
    assert container.db_session_factory is session_factory
    assert container.vectordb_client is vector_client
    assert container.ingest_file is not None
    assert container.process_project is not None
    assert container.index_project is not None
    assert container.search_project is not None
    assert container.answer_question is not None
    vector_client.connect.assert_awaited_once_with()
    generation_client.set_generation_model.assert_called_once_with(
        model_id="generation-model"
    )
    embedding_client.set_embedding_model.assert_called_once_with(
        model_id="embedding-model",
        embedding_size=3,
    )
    assert llm_factory.calls == ["OPENAI", "COHERE"]

    await container.close()
    vector_client.disconnect.assert_awaited_once_with()
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_awaited_once_with()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
@pytest.mark.parametrize(("backend", "requested", "expected"), [
    ("COHERE", None, 96), ("OPENAI", None, 100), ("COHERE", 128, 96),
    ("OPENAI", 3000, 2048), ("OPENAI", 32, 32),
])
async def test_embedding_batch_limits(monkeypatch, caplog, backend, requested, expected):
    settings = make_settings()
    settings.EMBEDDING_BACKEND = backend
    settings.EMBEDDING_BATCH_SIZE = requested
    settings.INDEX_PAGE_SIZE = 321
    settings.RETRIEVAL_MIN_SCORE = 0.42
    patch_infrastructure(monkeypatch, SimpleNamespace(dispose=AsyncMock()), object())
    install_provider_fakes(monkeypatch, settings, FakeVectorDBClient())
    container = await container_module.build_container(settings)
    try:
        assert container.index_project.embedding_batch_size == expected
        assert container.index_project.page_size == 321
        assert container.answer_question.retrieval_min_score == 0.42
        assert ("Clamping EMBEDDING_BATCH_SIZE" in caplog.text) == (
            requested is not None and requested > expected
        )
    finally:
        await container.close()


@pytest.mark.asyncio
async def test_container_wires_configured_chunker_and_symmetric_normalization(monkeypatch):
    from minirag.infrastructure.adapters.embedding_adapter import (
        LLMEmbedder,
        LLMQueryEmbedder,
    )
    from minirag.ingestion.chunkers import (
        RecursiveChunker,
        create_default_chunker_factory,
    )

    settings = make_settings()
    settings.CHUNKER = "recursive"
    settings.AR_NORMALIZE = "basic"
    vector_client = FakeVectorDBClient()
    patch_infrastructure(monkeypatch, SimpleNamespace(dispose=AsyncMock()), object())
    install_provider_fakes(monkeypatch, settings, vector_client)
    monkeypatch.setattr(container_module, "create_default_chunker_factory", create_default_chunker_factory)
    monkeypatch.setattr(container_module, "LLMEmbedder", LLMEmbedder)
    monkeypatch.setattr(container_module, "LLMQueryEmbedder", LLMQueryEmbedder)
    container = await container_module.build_container(settings)
    try:
        assert type(container.chunker_factory.get_chunker(None)) is RecursiveChunker
        assert container.index_project.embedder.normalization == "basic"
        assert container.search_project.query_embedder.normalization == "basic"
    finally:
        await container.close()


@pytest.mark.asyncio
async def test_build_container_cleans_up_when_vector_connection_fails(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()
    connect_error = RuntimeError("vector connection failed")
    vector_client = FakeVectorDBClient(connect_error=connect_error)
    patch_infrastructure(monkeypatch, engine, session_factory)
    _, generation_client, embedding_client = install_provider_fakes(
        monkeypatch, settings, vector_client
    )

    with pytest.raises(RuntimeError, match="vector connection failed"):
        await container_module.build_container(settings)

    vector_client.connect.assert_awaited_once_with()
    vector_client.disconnect.assert_awaited_once_with()
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_awaited_once_with()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_close_client_prefers_aclose_over_close():
    from minirag.bootstrap.container import _close_client

    client = SimpleNamespace(aclose=AsyncMock(), close=AsyncMock())

    await _close_client(client)

    client.aclose.assert_awaited_once_with()
    client.close.assert_not_awaited()


@pytest.mark.asyncio
async def test_close_client_awaits_async_close_method():
    from minirag.bootstrap.container import _close_client

    client = SimpleNamespace(close=AsyncMock())

    await _close_client(client)

    client.close.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_close_client_supports_synchronous_close_method():
    from minirag.bootstrap.container import _close_client

    client = SimpleNamespace(close=Mock())

    await _close_client(client)

    client.close.assert_called_once_with()


@pytest.mark.asyncio
async def test_close_client_is_noop_when_client_has_no_close_method():
    from minirag.bootstrap.container import _close_client

    await _close_client(object())


@pytest.mark.asyncio
async def test_container_close_closes_shared_llm_client_only_once():
    from minirag.bootstrap.container import Container

    shared_client = FakeLLMClient()
    vector_client = FakeVectorDBClient()
    engine = SimpleNamespace(dispose=AsyncMock())
    container = Container(
        settings=None,
        db_engine=engine,
        db_session_factory=None,
        generation_client=shared_client,
        embedding_client=shared_client,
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

    await container.close()

    shared_client.close.assert_awaited_once_with()
    vector_client.disconnect.assert_awaited_once_with()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_build_container_disposes_engine_when_loader_setup_fails(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    monkeypatch.setattr(
        container_module, "create_async_engine", Mock(return_value=engine)
    )
    error = RuntimeError("loader setup failed")
    monkeypatch.setattr(
        container_module,
        "create_default_loader_registry",
        Mock(side_effect=error),
    )

    with pytest.raises(RuntimeError, match="loader setup failed") as raised:
        await container_module.build_container(settings)

    assert raised.value is error
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_build_container_rolls_back_generation_client_when_model_setup_fails(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()
    vector_client = FakeVectorDBClient()
    patch_infrastructure(monkeypatch, engine, session_factory)
    llm_factory, generation_client, embedding_client = install_provider_fakes(
        monkeypatch, settings, vector_client
    )
    error = RuntimeError("generation model setup failed")
    generation_client.set_generation_model.side_effect = error
    generation_client.close.side_effect = RuntimeError("cleanup failed")
    engine.dispose.side_effect = RuntimeError("engine cleanup failed")

    with pytest.raises(
        RuntimeError, match="generation model setup failed"
    ) as raised:
        await container_module.build_container(settings)

    assert raised.value is error
    assert llm_factory.calls == ["OPENAI"]
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_not_awaited()
    vector_client.connect.assert_not_awaited()
    vector_client.disconnect.assert_not_awaited()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_container_close_attempts_all_resources_and_raises_first_error():
    from minirag.bootstrap.container import Container

    first_error = RuntimeError("vector disconnect failed")
    second_error = RuntimeError("generation close failed")
    vector_client = FakeVectorDBClient()
    vector_client.disconnect.side_effect = first_error
    generation_client = FakeLLMClient()
    generation_client.close.side_effect = second_error
    embedding_client = FakeLLMClient()
    engine = SimpleNamespace(dispose=AsyncMock())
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

    with pytest.raises(RuntimeError, match="vector disconnect failed") as raised:
        await container.close()

    assert raised.value is first_error
    vector_client.disconnect.assert_awaited_once_with()
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_awaited_once_with()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_build_container_rolls_back_when_embedding_provider_creation_fails(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()
    vector_client = FakeVectorDBClient()
    patch_infrastructure(monkeypatch, engine, session_factory)
    llm_factory, generation_client, embedding_client = install_provider_fakes(
        monkeypatch, settings, vector_client
    )
    original_create = llm_factory.create
    error = RuntimeError("embedding provider creation failed")

    def create_provider(provider):
        if provider == settings.EMBEDDING_BACKEND:
            raise error
        return original_create(provider)

    llm_factory.create = create_provider

    with pytest.raises(
        RuntimeError, match="embedding provider creation failed"
    ) as raised:
        await container_module.build_container(settings)

    assert raised.value is error
    assert llm_factory.calls == [settings.GENERATION_BACKEND]
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_not_awaited()
    vector_client.disconnect.assert_not_awaited()
    engine.dispose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_build_container_rolls_back_when_vector_factory_creation_fails(
    monkeypatch,
):
    settings = make_settings()
    engine = SimpleNamespace(dispose=AsyncMock())
    session_factory = object()
    vector_client = FakeVectorDBClient()
    patch_infrastructure(monkeypatch, engine, session_factory)
    _, generation_client, embedding_client = install_provider_fakes(
        monkeypatch, settings, vector_client
    )
    error = RuntimeError("vector factory creation failed")
    vector_module = sys.modules["minirag.stores.vectordb"]

    def fail_vector_factory(config, db_client):
        raise error

    monkeypatch.setattr(
        vector_module, "VectorDBProviderFactory", fail_vector_factory
    )

    with pytest.raises(
        RuntimeError, match="vector factory creation failed"
    ) as raised:
        await container_module.build_container(settings)

    assert raised.value is error
    generation_client.close.assert_awaited_once_with()
    embedding_client.close.assert_awaited_once_with()
    vector_client.connect.assert_not_awaited()
    vector_client.disconnect.assert_not_awaited()
    engine.dispose.assert_awaited_once_with()
