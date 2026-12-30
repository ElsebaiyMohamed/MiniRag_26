
import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.indexing.ports import (
    EmbeddingResult,
    IndexableChunk,
    VectorInsertResult,
)
from minirag.application.use_cases.indexing.views import IndexProjectCommand
from minirag.application.use_cases.ingestion.ports import ProjectAsset
from minirag.models.enums.asset_type_enums import AssetStatus


class FakeProjectRepository:
    async def exists(self, project_id):
        return True


class FakeAssetRepository:
    def __init__(self, assets):
        self.assets = assets
        self.status_updates = []
        self.calls = []

    async def get_project_assets(self, project_id, asset_type):
        self.calls.append((project_id, asset_type))
        return self.assets

    async def set_status(self, asset_id, status):
        self.status_updates.append((asset_id, status))


class FakeChunkRepository:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    async def get_page(self, asset_id, page_no, page_size):
        self.calls.append((asset_id, page_no, page_size))
        return self.pages.get((asset_id, page_no), [])

    async def count_asset_chunks(self, asset_id):
        return sum(len(chunks) for (chunk_asset_id, _), chunks in self.pages.items() if chunk_asset_id == asset_id)


class FakeEmbedder:
    embedding_size = 3

    def __init__(self, result=None):
        self.result = result or EmbeddingResult(
            vectors=[[0.1, 0.2, 0.3]],
            success=True,
        )
        self.calls = []

    async def embed(self, texts):
        self.calls.append(texts)
        return self.result


class FakeVectorStore:
    def __init__(self, insert_result=None, collection_result=True):
        self.insert_result = insert_result or VectorInsertResult(
            success=1,
            failed=0,
        )
        self.collection_result = collection_result
        self.collection_calls = []
        self.delete_calls = []
        self.insert_calls = []

    async def create_collection(
        self, project_id, embedding_size, do_reset=False
    ):
        self.collection_calls.append(
            (project_id, embedding_size, do_reset)
        )
        return self.collection_result

    async def delete_asset_vectors(self, project_id, asset_id):
        self.delete_calls.append((project_id, asset_id))
        return 0

    async def insert_many(
        self,
        project_id,
        texts,
        vectors,
        chunk_ids,
        asset_ids,
        metadatas,
    ):
        self.insert_calls.append({
            "project_id": project_id,
            "texts": texts,
            "vectors": vectors,
            "chunk_ids": chunk_ids,
            "asset_ids": asset_ids,
            "metadatas": metadatas,
        })
        return self.insert_result


def build_use_case(
    assets,
    pages,
    *,
    embedding_result=None,
    insert_result=None,
    collection_result=True,
    **options,
):
    asset_repository = FakeAssetRepository(assets)
    chunk_repository = FakeChunkRepository(pages)
    embedder = FakeEmbedder(embedding_result)
    vector_store = FakeVectorStore(
        insert_result=insert_result,
        collection_result=collection_result,
    )

    use_case = IndexProject(
        project_repository=FakeProjectRepository(),
        asset_repository=asset_repository,
        chunk_repository=chunk_repository,
        embedder=embedder,
        vector_store=vector_store,
        **options,
    )

    return (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    )


def make_chunk(chunk_id, asset_id=20):
    return IndexableChunk(
        chunk_id=chunk_id,
        asset_id=asset_id,
        text=f"Chunk {chunk_id}",
        metadata={"source": "document.txt"},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(("size", "expected"), [
    (0, []), (2, [[1, 2]]), (3, [[1, 2], [3]]), (5, [[1, 2], [3, 4], [5]]),
])
async def test_batch_boundaries(size, expected, caplog):
    chunks = [make_chunk(i + 1) for i in range(size)]
    case, _, repository, embedder, store = build_use_case(
        [ProjectAsset(20, "file.txt", AssetStatus.CHUNKED.value)],
        {(20, 1): chunks}, embedding_batch_size=2, page_size=7, max_concurrency=2,
    )
    active = peak = 0

    async def embed(texts):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        return EmbeddingResult([[float(text[-1])] * 3 for text in texts], True)

    embedder.embed = AsyncMock(side_effect=embed)
    store.insert_many = AsyncMock(side_effect=lambda **kw: VectorInsertResult(len(kw["texts"]), 0))
    with caplog.at_level("INFO"):
        result = await case.execute(IndexProjectCommand(1))
    assert repository.calls[0] == (20, 1, 7)
    assert peak == min(2, len(expected))
    assert result.call_status["chunk_success"] == size
    assert [call.kwargs["chunk_ids"] for call in store.insert_many.await_args_list] == expected
    for call in store.insert_many.await_args_list:
        assert [v[0] for v in call.kwargs["vectors"]] == call.kwargs["chunk_ids"]
    if size:
        assert f"done={size} total={size} rate=" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "attempts"), [(400, 1), (429, 4), (501, 4), (599, 4), (600, 1)])
async def test_retry_budget_and_continue_after_failed_batch(status, attempts):
    sleep = AsyncMock()
    metrics = Mock()
    case, assets, _, embedder, store = build_use_case(
        [ProjectAsset(i, "file.txt", AssetStatus.CHUNKED.value) for i in (20, 21)],
        {(20, 1): [make_chunk(1), make_chunk(2)], (21, 1): [make_chunk(3, 21)]},
        embedding_batch_size=1, sleep=sleep, jitter=lambda low, high: high, metrics=metrics,
    )

    async def embed(texts):
        if texts == ["Chunk 1"]:
            return EmbeddingResult([], False, status_code=status)
        return EmbeddingResult([[1, 2, 3]], True)

    embedder.embed = AsyncMock(side_effect=embed)
    result = await case.execute(IndexProjectCommand(1))
    assert embedder.embed.await_count == attempts + 2
    assert [call.args[0] for call in sleep.await_args_list] == [0.625, 1.25, 2.5][:attempts-1]
    assert result.failed_chunk_ids == (1,)
    assert result.call_status["chunk_failed"] == 2
    assert [call["chunk_ids"] for call in store.insert_calls] == [[2], [3]]
    assert assets.status_updates == [(21, AssetStatus.INDEXED.value)]
    assert metrics.embedding.call_count == attempts + 2
    metrics.chunks.assert_any_call("failed", 2)
    metrics.chunks.assert_any_call("indexed", 1)


def test_index_project_success_with_pagination():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.CHUNKED.value,
        )
    ]

    pages = {
        (20, 1): [make_chunk(1), make_chunk(2)],
        (20, 2): [make_chunk(3), make_chunk(4)],
    }

    embedding_result = EmbeddingResult(
        vectors=[
            [0.1, 0.2, 0.3],
            [0.4, 0.5, 0.6],
        ],
        success=True,
        total_tokens=30,
    )

    (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case(
        assets,
        pages,
        embedding_result=embedding_result,
        insert_result=VectorInsertResult(success=2, failed=0),
    )

    result = asyncio.run(
        use_case.execute(
            IndexProjectCommand(
                project_id=10,
                page_size=2,
            )
        )
    )

    assert result.outcome == "success"
    assert result.project_status_before_run == {
        "total_files": 1,
        "uploaded_files": 0,
        "chunked_files": 1,
        "indexed_files": 0,
    }
    assert result.call_status == {
        "file_success": 1,
        "file_failed": 0,
        "chunk_success": 4,
        "chunk_failed": 0,
    }
    assert result.embedding_tokens == 60

    assert asset_repository.calls == [(10, "file")]
    assert asset_repository.status_updates == [
        (20, AssetStatus.INDEXED.value)
    ]

    assert chunk_repository.calls == [
        (20, 1, 2),
        (20, 2, 2),
        (20, 3, 2),
    ]

    assert len(embedder.calls) == 2
    assert vector_store.collection_calls == [(10, 3, False)]
    assert vector_store.delete_calls == [(10, 20)]
    assert len(vector_store.insert_calls) == 2


def test_index_project_deletes_all_asset_vectors_on_partial_failure():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.CHUNKED.value,
        )
    ]

    pages = {
        (20, 1): [make_chunk(1), make_chunk(2)],
    }

    (
        use_case,
        asset_repository,
        _chunk_repository,
        _embedder,
        vector_store,
    ) = build_use_case(
        assets,
        pages,
        embedding_result=EmbeddingResult(
            vectors=[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
            success=True,
        ),
        insert_result=VectorInsertResult(success=1, failed=1, failed_chunk_ids=(2,)),
    )

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "failed"
    assert result.failed_chunk_ids == (2,)
    assert result.call_status == {
        "file_success": 0,
        "file_failed": 1,
        "chunk_success": 0,
        "chunk_failed": 2,
    }

    # Initial cleanup + cleanup after partial insertion failure.
    assert vector_store.delete_calls == [
        (10, 20),
        (10, 20),
    ]

    # The asset must not be marked INDEXED.
    assert asset_repository.status_updates == []


def test_index_project_marks_asset_failed_when_embedding_fails():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.CHUNKED.value,
        )
    ]

    pages = {
        (20, 1): [make_chunk(1)],
    }

    (
        use_case,
        asset_repository,
        _chunk_repository,
        _embedder,
        vector_store,
    ) = build_use_case(
        assets,
        pages,
        embedding_result=EmbeddingResult(
            vectors=[],
            success=False,
            error="Embedding provider unavailable",
        ),
    )

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "failed"
    assert result.call_status == {
        "file_success": 0,
        "file_failed": 1,
        "chunk_success": 0,
        "chunk_failed": 1,
    }

    assert vector_store.insert_calls == []
    assert vector_store.delete_calls == [
        (10, 20),
        (10, 20),
    ]
    assert asset_repository.status_updates == []


def test_index_project_returns_no_files_when_project_has_no_assets():
    (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case([], {})

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "no_files"
    assert result.project_status_before_run == {
        "total_files": 0,
        "uploaded_files": 0,
        "chunked_files": 0,
        "indexed_files": 0,
    }
    assert result.call_status == {
        "file_success": 0,
        "file_failed": 0,
        "chunk_success": 0,
        "chunk_failed": 0,
    }

    assert asset_repository.calls == [(10, "file")]
    assert chunk_repository.calls == []
    assert embedder.calls == []
    assert vector_store.collection_calls == []


def test_index_project_requires_chunking_when_only_uploaded_assets_exist():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.UPLOADED.value,
        )
    ]

    (
        use_case,
        _asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case(assets, {})

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "needs_chunking"
    assert result.project_status_before_run == {
        "total_files": 1,
        "uploaded_files": 1,
        "chunked_files": 0,
        "indexed_files": 0,
    }

    assert chunk_repository.calls == []
    assert embedder.calls == []
    assert vector_store.collection_calls == []


def test_index_project_returns_collection_error_when_creation_fails():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.CHUNKED.value,
        )
    ]

    (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case(
        assets,
        {},
        collection_result=False,
    )

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "collection_error"
    assert result.project_status_before_run == {
        "total_files": 1,
        "uploaded_files": 0,
        "chunked_files": 1,
        "indexed_files": 0,
    }

    assert vector_store.collection_calls == [(10, 3, False)]
    assert vector_store.delete_calls == []
    assert chunk_repository.calls == []
    assert embedder.calls == []
    assert asset_repository.status_updates == []


def test_index_project_reindexes_existing_assets_when_resetting():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.INDEXED.value,
        )
    ]

    pages = {
        (20, 1): [make_chunk(1)],
    }

    (
        use_case,
        asset_repository,
        _chunk_repository,
        _embedder,
        vector_store,
    ) = build_use_case(
        assets,
        pages,
        embedding_result=EmbeddingResult(
            vectors=[[0.1, 0.2, 0.3]],
            success=True,
        ),
        insert_result=VectorInsertResult(success=1, failed=0),
    )

    result = asyncio.run(
        use_case.execute(
            IndexProjectCommand(
                project_id=10,
                do_reset=True,
            )
        )
    )

    assert result.outcome == "success"
    assert result.project_status_before_run == {
        "total_files": 1,
        "uploaded_files": 0,
        "chunked_files": 0,
        "indexed_files": 1,
    }
    assert result.call_status == {
        "file_success": 1,
        "file_failed": 0,
        "chunk_success": 1,
        "chunk_failed": 0,
    }

    assert vector_store.collection_calls == [(10, 3, True)]
    assert asset_repository.status_updates == [
        (20, AssetStatus.CHUNKED.value),
        (20, AssetStatus.INDEXED.value),
    ]
    assert vector_store.delete_calls == [(10, 20)]


def test_index_project_rejects_missing_project_before_repository_access():
    import pytest

    from minirag.application.errors import ApplicationError, ErrorCode

    class MissingProjectRepository:
        async def exists(self, project_id):
            return False

    asset_repository = FakeAssetRepository([])
    use_case = IndexProject(
        project_repository=MissingProjectRepository(),
        asset_repository=asset_repository,
        chunk_repository=FakeChunkRepository({}),
        embedder=FakeEmbedder(),
        vector_store=FakeVectorStore(),
    )

    with pytest.raises(ApplicationError) as exc_info:
        asyncio.run(use_case.execute(IndexProjectCommand(project_id=999)))
    assert exc_info.value.code is ErrorCode.PROJECT_NOT_FOUND

    assert asset_repository.calls == []


def test_index_project_returns_collection_error_when_reset_creation_fails():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.INDEXED.value,
        )
    ]

    (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case(assets, {}, collection_result=False)

    result = asyncio.run(
        use_case.execute(
            IndexProjectCommand(project_id=10, do_reset=True)
        )
    )

    assert result.outcome == "collection_error"
    assert result.call_status == {
        "file_success": 0,
        "file_failed": 0,
        "chunk_success": 0,
        "chunk_failed": 0,
    }
    assert asset_repository.status_updates == [
        (20, AssetStatus.CHUNKED.value)
    ]
    assert vector_store.collection_calls == [(10, 3, True)]
    assert vector_store.delete_calls == []
    assert chunk_repository.calls == []
    assert embedder.calls == []


def test_index_project_reset_requires_chunking_for_uploaded_assets():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.UPLOADED.value,
        )
    ]

    (
        use_case,
        asset_repository,
        chunk_repository,
        embedder,
        vector_store,
    ) = build_use_case(assets, {})

    result = asyncio.run(
        use_case.execute(
            IndexProjectCommand(project_id=10, do_reset=True)
        )
    )

    assert result.outcome == "needs_chunking"
    assert result.project_status_before_run["uploaded_files"] == 1
    assert asset_repository.status_updates == []
    assert vector_store.collection_calls == [(10, 3, True)]
    assert vector_store.delete_calls == []
    assert chunk_repository.calls == []
    assert embedder.calls == []


def test_index_project_cleans_up_vectors_when_insert_raises():
    assets = [
        ProjectAsset(
            asset_id=20,
            asset_name="document.txt",
            asset_status=AssetStatus.CHUNKED.value,
        )
    ]
    pages = {(20, 1): [make_chunk(1)]}
    (
        use_case,
        asset_repository,
        _chunk_repository,
        _embedder,
        vector_store,
    ) = build_use_case(assets, pages)

    async def fail_insert(**kwargs):
        raise RuntimeError("vector store unavailable")

    vector_store.insert_many = fail_insert

    result = asyncio.run(
        use_case.execute(IndexProjectCommand(project_id=10))
    )

    assert result.outcome == "failed"
    assert result.call_status == {
        "file_success": 0,
        "file_failed": 1,
        "chunk_success": 0,
        "chunk_failed": 1,
    }
    assert vector_store.delete_calls == [(10, 20), (10, 20)]
    assert asset_repository.status_updates == []
