from types import SimpleNamespace

import pytest

from minirag.infrastructure.adapters.embedding_adapter import LLMQueryEmbedder
from minirag.infrastructure.adapters.vector_store_adapter import PgVectorStoreAdapter
from minirag.models.enums import DocumentTypeEnum


@pytest.mark.asyncio
async def test_query_embedder_uses_query_document_type_and_maps_telemetry():
    class FakeEmbeddingClient:
        def __init__(self):
            self.calls = []

        async def embed_text(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                content=[0.1, 0.2, 0.3],
                provider="test-provider",
                model="test-model",
                operation="embed_text",
                latency_ms=15.5,
                prompt_tokens=4,
                completion_tokens=0,
                total_tokens=4,
                success=True,
                error_message=None,
            )

    client = FakeEmbeddingClient()
    adapter = LLMQueryEmbedder(client)

    result = await adapter.embed_query("test query")

    assert result.vector == [0.1, 0.2, 0.3]
    assert result.telemetry.success is True
    assert result.telemetry.provider == "test-provider"
    assert result.telemetry.model == "test-model"
    assert result.telemetry.operation == "embed_text"
    assert result.telemetry.latency_ms == 15.5
    assert result.telemetry.prompt_tokens == 4
    assert result.telemetry.completion_tokens == 0
    assert result.telemetry.total_tokens == 4

    assert client.calls == [{
        "prompts": "test query",
        "document_type": DocumentTypeEnum.QUERY.value,
    }]


@pytest.mark.asyncio
async def test_query_embedder_maps_provider_failure():
    class FakeEmbeddingClient:
        async def embed_text(self, **kwargs):
            return SimpleNamespace(
                content=None,
                provider="test-provider",
                model="test-model",
                operation="embed_text",
                latency_ms=10.0,
                prompt_tokens=None,
                completion_tokens=None,
                total_tokens=None,
                success=False,
                error_message="Provider unavailable",
            )

    adapter = LLMQueryEmbedder(FakeEmbeddingClient())

    result = await adapter.embed_query("test query")

    assert result.vector is None
    assert result.telemetry.success is False
    assert result.telemetry.content is None
    assert result.telemetry.error_message == "Provider unavailable"


@pytest.mark.asyncio
async def test_query_embedder_rejects_invalid_vector():
    class FakeEmbeddingClient:
        async def embed_text(self, **kwargs):
            return SimpleNamespace(
                content=[[0.1, 0.2, 0.3]],
                provider="test-provider",
                model="test-model",
                operation="embed_text",
                latency_ms=10.0,
                prompt_tokens=4,
                completion_tokens=0,
                total_tokens=4,
                success=True,
                error_message=None,
            )

    adapter = LLMQueryEmbedder(FakeEmbeddingClient())

    result = await adapter.embed_query("test query")

    assert result.vector is None
    assert result.telemetry.success is False
    assert result.telemetry.error_message == (
        "Embedding provider returned an invalid query vector"
    )


@pytest.mark.asyncio
async def test_pgvector_search_maps_retrieved_documents():
    class FakeVectorDB:
        def __init__(self):
            self.calls = []

        async def search_by_vector(self, **kwargs):
            self.calls.append(kwargs)
            return [
                SimpleNamespace(
                    text="First result", score=0.95, metadata={"source": "first"}
                ),
                SimpleNamespace(text="Second result", score=0.82),
            ]

    client = FakeVectorDB()
    adapter = PgVectorStoreAdapter(client)

    result = await adapter.search(
        project_id=5,
        vector=[0.1, 0.2, 0.3],
        limit=7,
    )

    from minirag.application.use_cases.rag.ports import RetrievedChunk

    assert result == [
        RetrievedChunk(
            text="First result", score=0.95, metadata={"source": "first"}
        ),
        RetrievedChunk(text="Second result", score=0.82),
    ]

    assert client.calls == [{
        "collection_name": "collection_5",
        "vector": [0.1, 0.2, 0.3],
        "limit": 7,
    }]


@pytest.mark.asyncio
async def test_pgvector_search_maps_missing_collection_to_none():
    class FakeVectorDB:
        async def search_by_vector(self, **kwargs):
            return False

    adapter = PgVectorStoreAdapter(FakeVectorDB())

    result = await adapter.search(
        project_id=5,
        vector=[0.1, 0.2, 0.3],
        limit=10,
    )

    assert result is None


@pytest.mark.asyncio
async def test_pgvector_search_preserves_empty_results():
    class FakeVectorDB:
        async def search_by_vector(self, **kwargs):
            return []

    adapter = PgVectorStoreAdapter(FakeVectorDB())

    result = await adapter.search(
        project_id=5,
        vector=[0.1, 0.2, 0.3],
        limit=10,
    )

    assert result == []