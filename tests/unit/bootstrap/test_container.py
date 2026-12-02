import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import bootstrap.container as container_module
from ingestion.loaders import create_default_loader_registry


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
        POSTGRES_PASSWORD="password",
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
        POSTGRES_MAIN_DATABASE="minirag",
        PROCESSING_MAX_CONCURRENCY=2,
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
        CSV_MAX_ROWS=100_000,
        XLSX_ROWS_PER_DOC=20,
        XLSX_MAX_CELLS=1_000_000,
        XLSX_SKIP_HIDDEN_SHEETS=True,
        EPUB_MAX_CHARS=5_000_000,
    )


def install_provider_fakes(monkeypatch, settings, vector_client):
    generation_client = FakeLLMClient()
    embedding_client = FakeLLMClient()
    llm_factory = FakeLLMFactory(
        settings,
        generation_client,
        embedding_client,
    )
    llm_module = ModuleType("stores.llm")
    llm_module.__path__ = []
    llm_module.LLMProviderFactory = lambda config: llm_factory
    templates_module = ModuleType("stores.llm.templates")
    templates_module.TemplateParser = lambda **kwargs: SimpleNamespace(
        language=kwargs["language"],
        default_language=kwargs["default_language"],
    )
    vector_module = ModuleType("stores.vectordb")
    vector_module.__path__ = []
    vector_module.VectorDBProviderFactory = (
        lambda config, db_client: FakeVectorDBFactory(
            config,
            db_client,
            vector_client,
        )
    )
    monkeypatch.setitem(sys.modules, "stores.llm", llm_module)
    monkeypatch.setitem(sys.modules, "stores.llm.templates", templates_module)
    monkeypatch.setitem(sys.modules, "stores.vectordb", vector_module)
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
        lambda: object(),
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
        lambda client: SimpleNamespace(embedding_size=client.embedding_size),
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
