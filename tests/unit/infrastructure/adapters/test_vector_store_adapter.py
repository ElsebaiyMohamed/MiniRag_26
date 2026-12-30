
import pytest

from minirag.application.use_cases.indexing.ports import VectorInsertResult
from minirag.infrastructure.adapters.vector_store_adapter import PgVectorStoreAdapter


@pytest.mark.asyncio
async def test_search_maps_none_from_provider_to_missing_collection():
    class FakeVectorDB:
        async def search_by_vector(self, **kwargs):
            return None

    result = await PgVectorStoreAdapter(FakeVectorDB()).search(
        project_id=8,
        vector=[0.1, 0.2],
        limit=5,
    )

    assert result is None


@pytest.mark.asyncio
async def test_insert_many_defaults_missing_provider_counts_to_zero():
    class FakeVectorDB:
        async def insert_many(self, **kwargs):
            return {}

    result = await PgVectorStoreAdapter(FakeVectorDB()).insert_many(
        project_id=8,
        texts=["chunk"],
        vectors=[[0.1, 0.2]],
        chunk_ids=[1],
        asset_ids=[2],
        metadatas=[{}],
    )

    assert result == VectorInsertResult(success=0, failed=0)
