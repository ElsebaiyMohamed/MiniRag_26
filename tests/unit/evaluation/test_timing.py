from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from eval.timing import PipelineTiming, TimedPort


@pytest.mark.asyncio
async def test_port_timer_records_failures_and_preserves_values(monkeypatch):
    ticks = iter([1, 1.125, 2, 2.25])
    monkeypatch.setattr("eval.timing.time.perf_counter", lambda: next(ticks))
    target = SimpleNamespace(
        search=AsyncMock(side_effect=[[], RuntimeError("db")]), size=2560
    )
    timing = PipelineTiming()
    proxy = TimedPort(target, {"search": "vector_retrieval"}, timing)
    assert proxy.size == 2560
    assert await proxy.search(project_id=1) == []
    with pytest.raises(RuntimeError, match="db"):
        await proxy.search(project_id=2)
    assert timing.elapsed("vector_retrieval") == 375
    assert timing.elapsed("vector_retrieval", 1) == 250
    assert timing.elapsed("vector_insert") is None
    assert target.search.await_count == 2


@pytest.mark.asyncio
async def test_index_stages_attribute_batches_without_counting_database_as_embedding(
    monkeypatch,
):
    ticks = iter([0, 0.01, 1, 1.1, 2, 2.02, 3, 3.2, 4, 4.03])
    monkeypatch.setattr("eval.timing.time.perf_counter", lambda: next(ticks))
    index = SimpleNamespace(
        chunk_repository=SimpleNamespace(
            get_page=AsyncMock(
                side_effect=[
                    [SimpleNamespace(metadata={"source": r"C:\uploads\en.md"})],
                    [SimpleNamespace(metadata={"source": "/uploads/ar.md"})],
                ]
            )
        ),
        embedder=SimpleNamespace(
            embed=AsyncMock(return_value="vectors"), embedding_size=2560
        ),
        vector_store=SimpleNamespace(
            create_collection=AsyncMock(), insert_many=AsyncMock()
        ),
    )
    timing = PipelineTiming()
    timing.instrument_indexing(index, {"en.md": "en", "ar.md": "ar"})
    await index.vector_store.create_collection()
    for lang in ("en", "ar"):
        await index.chunk_repository.get_page(asset_id=1)
        assert timing.language == lang
        assert await index.embedder.embed([lang]) == "vectors"
        await index.vector_store.insert_many(texts=[lang])
    summary = timing.summary()
    assert summary["document_embedding"]["en"]["total_ms"] == pytest.approx(100)
    assert summary["document_embedding"]["ar"]["total_ms"] == pytest.approx(200)
    assert summary["vector_insert"]["all"]["total_ms"] == pytest.approx(50)
    assert summary["vector_collection_setup"]["all"]["total_ms"] == pytest.approx(10)
    assert summary["vector_cleanup"]["all"]["total_ms"] is None
    assert index.embedder.embedding_size == 2560


@pytest.mark.asyncio
async def test_unknown_and_mixed_sources_are_not_guessed():
    index = SimpleNamespace(
        chunk_repository=SimpleNamespace(
            get_page=AsyncMock(
                return_value=[
                    SimpleNamespace(metadata={"source": "en.md"}),
                    SimpleNamespace(metadata={}),
                ]
            )
        ),
        embedder=object(),
        vector_store=object(),
    )
    timing = PipelineTiming()
    timing.instrument_indexing(index, {"en.md": "en"})
    await index.chunk_repository.get_page()
    assert timing.language == "mixed"


@pytest.mark.asyncio
async def test_repeated_model_loads_are_subtracted_from_each_batch(monkeypatch):
    ticks = iter([0, 1, 2, 4])
    monkeypatch.setattr(
        "eval.timing.time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )
    loads = [0]

    async def embed():
        loads[0] += 200

    timing = PipelineTiming()
    timing.loading_ms = lambda: loads[0]
    proxy = TimedPort(
        SimpleNamespace(embed=embed), {"embed": "document_embedding"}, timing
    )
    await proxy.embed()
    await proxy.embed()
    assert [e["latency_ms"] for e in timing.events] == [800, 1800]
    assert timing.summary()["document_embedding"]["all"]["total_ms"] == 2600


def test_loading_and_chunking_measure_actual_work_and_language(monkeypatch):
    ticks = iter([0, 0.1, 1, 1.2])
    monkeypatch.setattr(
        "eval.timing.time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )
    doc = SimpleNamespace(text="text")
    use_case = SimpleNamespace(
        loader_registry=SimpleNamespace(
            for_path=lambda path: SimpleNamespace(load=lambda path: iter([doc]))
        ),
        chunker_factory=SimpleNamespace(
            get_chunker=lambda **kwargs: SimpleNamespace(
                chunk=lambda docs, **kwargs: docs
            )
        ),
    )
    timing = PipelineTiming()
    timing.instrument_processing(use_case, {"ar.md": "ar"})
    docs = use_case.loader_registry.for_path("ar.md").load("ar.md")
    assert use_case.chunker_factory.get_chunker(name="default").chunk(docs) == [doc]
    stats = timing.summary()
    assert stats["file_load"]["ar"]["total_ms"] == pytest.approx(100)
    assert stats["file_chunk"]["ar"]["total_ms"] == pytest.approx(200)
