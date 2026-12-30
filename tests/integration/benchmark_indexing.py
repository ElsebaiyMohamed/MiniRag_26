"""Explicit local-only benchmark. See docs/Indexing.md for the command."""

from time import perf_counter

import pytest
from sqlalchemy import insert

from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.indexing.views import IndexProjectCommand
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.application.use_cases.rag.views import SearchProjectCommand
from minirag.domain.projects.models import AssetStatus
from minirag.infrastructure.adapters import (
    LLMEmbedder,
    LLMQueryEmbedder,
    PgVectorStoreAdapter,
    SqlAlchemyAssetRepository,
    SqlAlchemyChunkRepository,
    SqlAlchemyProjectRepository,
)
from minirag.models.db_schemas import Asset, DataChunk, Project
from minirag.stores.llm.providers.openai_provider import OpenAiProvider
from minirag.stores.vectordb.providers.pg_vector import PgVector

SAMPLES = {
    "en": ("Battery voltage drops at startup", "Coolant level low", "Uneven tire wear"),
    "ar": ("ينخفض جهد البطارية عند التشغيل", "نقص سائل التبريد", "تآكل الإطارات غير المتساوي"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("batch", [16, 64, 96])
async def test_local_indexing(pgvector_session_factory, batch):
    db = pgvector_session_factory
    provider = OpenAiProvider(
        api_key="ollama", api_url="http://127.0.0.1:11434/v1", request_timeout_sec=120
    )
    provider.set_embedding_model("qwen3-embedding:4b", 2560)
    vectors = PgVector(db, distance_method="cosine", index_threshold=10000)
    await vectors.connect()
    store = PgVectorStoreAdapter(vectors)
    projects = SqlAlchemyProjectRepository(db)
    embedder = LLMEmbedder(provider)
    index = IndexProject(
        projects, SqlAlchemyAssetRepository(db), SqlAlchemyChunkRepository(db),
        embedder, store, embedding_batch_size=batch,
    )
    search = SearchProject(projects, LLMQueryEmbedder(provider), store)
    try:
        warm = await embedder.embed([samples[0] for samples in SAMPLES.values()])
        assert warm.success and [len(v) for v in warm.vectors] == [2560, 2560]
        for number, (language, samples) in enumerate(SAMPLES.items()):
            project = 820000 + batch * 10 + number
            async with db.begin() as session:
                session.add(Project(project_id=project))
                await session.flush()
                asset = Asset(
                    asset_project_id=project, asset_name=f"{language}.txt",
                    asset_status=AssetStatus.CHUNKED.value, asset_size=1, asset_type="file",
                )
                session.add(asset)
                await session.flush()
                await session.execute(insert(DataChunk), [
                    {
                        "chunk_project_id": project,
                        "chunk_asset_id": asset.asset_id,
                        "chunk_text": f"{samples[i % len(samples)]} #{i}",
                        "chunk_order": i,
                        "chunk_metadata": {"language": language, "row": i},
                    }
                    for i in range(2500)
                ])
            started = perf_counter()
            result = await index.execute(IndexProjectCommand(project))
            elapsed = perf_counter() - started
            assert result.call_status["chunk_success"] == 2500, (
                batch, language, result.call_status, result.failed_chunk_ids[:10]
            )
            assert not result.failed_chunk_ids
            info = await vectors.get_collection_info(f"collection_{project}")
            assert info["record_count"] == 2500
            hit = await search.execute(SearchProjectCommand(project, samples[0] + " #0", 1))
            assert hit.outcome == "success"
            assert hit.documents[0].metadata == {"language": language, "row": 0}
            print(f"batch={batch} language={language} chunks=2500 ms={elapsed*1000:.2f} "
                  f"chunks/s={2500/elapsed:.2f} top1={hit.documents[0].score:.3f}", flush=True)
    finally:
        await provider.client.close()
