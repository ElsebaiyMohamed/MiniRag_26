
from types import SimpleNamespace

import pytest
from prometheus_client import REGISTRY

from minirag.application.use_cases.indexing.ports import (
    EmbeddingResult,
    IndexableChunk,
    VectorInsertResult,
)
from minirag.application.use_cases.ingestion.ports import ProjectAsset
from minirag.infrastructure.adapters.embedding_adapter import LLMEmbedder
from minirag.infrastructure.adapters.indexing_metrics import PrometheusIndexingMetrics
from minirag.infrastructure.adapters.repositories import (
    SqlAlchemyAssetRepository,
    SqlAlchemyChunkRepository,
)
from minirag.infrastructure.adapters.vector_store_adapter import (
    PgVectorStoreAdapter,
)
from minirag.models.enums import DocumentTypeEnum


def test_indexing_metrics_track_attempts_duration_and_final_chunk_counts():
    metrics = PrometheusIndexingMetrics()

    def samples():
        return (
            REGISTRY.get_sample_value("embedding_requests_total", {"outcome": "failure"}) or 0,
            REGISTRY.get_sample_value("embedding_batch_seconds_count") or 0,
            REGISTRY.get_sample_value("indexing_chunks_total", {"outcome": "indexed"}) or 0,
        )

    attempts, observations, chunks = samples()
    metrics.embedding("failure", 0.3)
    metrics.chunks("indexed", 2)
    assert samples() == (attempts + 1, observations + 1, chunks + 2)


@pytest.mark.asyncio
async def test_asset_repository_maps_project_assets(monkeypatch):
    assets = [
        SimpleNamespace(
            asset_id=10,
            asset_name="document.txt",
            asset_status=1,
        )
    ]

    async def fake_get_all_project_assets(
        asset_project_id,
        asset_type,
    ):
        assert asset_project_id == 5
        assert asset_type == "file"
        return assets

    monkeypatch.setattr(
        "minirag.infrastructure.adapters.repositories.AssetDataModel",
        lambda db_client: SimpleNamespace(
            get_all_project_assets=fake_get_all_project_assets,
        ),
    )

    repository = SqlAlchemyAssetRepository(object())

    result = await repository.get_project_assets(5, "file")

    assert result == [
        ProjectAsset(
            asset_id=10,
            asset_name="document.txt",
            asset_status=1,
        )
    ]


@pytest.mark.asyncio
async def test_asset_repository_updates_status(monkeypatch):
    calls = []

    async def fake_set_asset_status(asset_id, status):
        calls.append((asset_id, status))

    monkeypatch.setattr(
        "minirag.infrastructure.adapters.repositories.AssetDataModel",
        lambda db_client: SimpleNamespace(
            set_asset_status=fake_set_asset_status,
        ),
    )

    repository = SqlAlchemyAssetRepository(object())

    await repository.set_status(10, 2)

    assert calls == [(10, 2)]


@pytest.mark.asyncio
async def test_chunk_repository_maps_page_and_empty_metadata(monkeypatch):
    chunks = [
        SimpleNamespace(
            chunk_id=100,
            chunk_asset_id=10,
            chunk_text="First chunk",
            chunk_metadata={"source": "document.txt"},
        ),
        SimpleNamespace(
            chunk_id=101,
            chunk_asset_id=10,
            chunk_text="Second chunk",
            chunk_metadata=None,
        ),
    ]

    calls = []

    async def fake_get_project_asset_chunks(
        asset_id,
        page_no,
        page_size,
    ):
        calls.append((asset_id, page_no, page_size))
        return chunks

    monkeypatch.setattr(
        "minirag.infrastructure.adapters.repositories.ChunkDataModel",
        lambda db_client: SimpleNamespace(
            get_project_asset_chunks=fake_get_project_asset_chunks,
        ),
    )

    repository = SqlAlchemyChunkRepository(object())

    result = await repository.get_page(10, 2, 20)

    assert calls == [(10, 2, 20)]
    assert result == [
        IndexableChunk(
            chunk_id=100,
            asset_id=10,
            text="First chunk",
            metadata={"source": "document.txt"},
        ),
        IndexableChunk(
            chunk_id=101,
            asset_id=10,
            text="Second chunk",
            metadata={},
        ),
    ]


@pytest.mark.asyncio
async def test_llm_embedder_maps_successful_embedding_result():
    class FakeEmbeddingClient:
        embedding_size = 3

        def __init__(self):
            self.calls = []

        async def embed_text(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                content=[[0.1, 0.2, 0.3]],
                success=True,
                error_message=None,
            )

    client = FakeEmbeddingClient()
    embedder = LLMEmbedder(client)

    result = await embedder.embed(["test text"])

    assert result == EmbeddingResult(
        vectors=[[0.1, 0.2, 0.3]],
        success=True,
        error=None,
    )
    assert embedder.embedding_size == 3
    assert client.calls == [
        {
            "prompts": ["test text"],
            "document_type": DocumentTypeEnum.DOCUMENT.value,
        }
    ]


@pytest.mark.asyncio
async def test_llm_embedder_maps_provider_failure():
    class FakeEmbeddingClient:
        embedding_size = 3

        async def embed_text(self, **kwargs):
            return SimpleNamespace(
                content=None,
                success=False,
                error_message="Provider unavailable",
            )

    embedder = LLMEmbedder(FakeEmbeddingClient())

    result = await embedder.embed(["test text"])

    assert result == EmbeddingResult(
        vectors=[],
        success=False,
        error="Provider unavailable",
    )


@pytest.mark.asyncio
async def test_pgvector_adapter_creates_collection():
    class FakeVectorDB:
        def __init__(self):
            self.calls = []

        async def create_collection(self, **kwargs):
            self.calls.append(kwargs)
            return True

    client = FakeVectorDB()
    adapter = PgVectorStoreAdapter(client)

    result = await adapter.create_collection(
        project_id=5,
        embedding_size=768,
        do_reset=True,
    )

    assert result is True
    assert client.calls == [
        {
            "collection_name": "collection_5",
            "embedding_size": 768,
            "do_reset": True,
        }
    ]


@pytest.mark.asyncio
async def test_pgvector_adapter_deletes_asset_vectors():
    class FakeVectorDB:
        async def delete_embeddings_by_asset_id(self, **kwargs):
            self.calls = kwargs
            return 4

    client = FakeVectorDB()
    adapter = PgVectorStoreAdapter(client)

    result = await adapter.delete_asset_vectors(5, 10)

    assert result == 4
    assert client.calls == {
        "collection_name": "collection_5",
        "asset_id": 10,
    }


@pytest.mark.asyncio
async def test_pgvector_adapter_maps_insert_counts():
    class FakeVectorDB:
        def __init__(self):
            self.calls = []

        async def insert_many(self, **kwargs):
            self.calls.append(kwargs)
            return {"success": 1, "failed": 1, "failed_chunk_ids": [101]}

    client = FakeVectorDB()
    adapter = PgVectorStoreAdapter(client)

    result = await adapter.insert_many(
        project_id=5,
        texts=["first", "second"],
        vectors=[[0.1, 0.2], [0.3, 0.4]],
        chunk_ids=[100, 101],
        asset_ids=[10, 10],
        metadatas=[{"page": 1}, {"page": 2}],
    )

    assert result == VectorInsertResult(success=1, failed=1, failed_chunk_ids=(101,))
    assert client.calls == [
        {
            "collection_name": "collection_5",
            "texts": ["first", "second"],
            "vectors": [[0.1, 0.2], [0.3, 0.4]],
            "metadatas": [{"page": 1}, {"page": 2}],
            "record_ids": [100, 101],
            "asset_ids": [10, 10],
        }
    ]


@pytest.mark.asyncio
async def test_chunk_repository_deletes_project_chunks(monkeypatch):
    calls = []

    async def fake_delete_chunks_by_project_id(project_id):
        calls.append(project_id)
        return 7

    monkeypatch.setattr(
        "minirag.infrastructure.adapters.repositories.ChunkDataModel",
        lambda db_client: SimpleNamespace(
            delete_chunks_by_project_id=fake_delete_chunks_by_project_id,
        ),
    )

    repository = SqlAlchemyChunkRepository(object())

    assert await repository.delete_project(15) == 7
    assert calls == [15]
