import asyncio

from minirag.application.use_cases.rag.ports import (
    EmbeddingTelemetry,
    QueryEmbeddingResult,
    RetrievedChunk,
)
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.application.use_cases.rag.views import SearchProjectCommand


class FakeProjectRepository:
    async def exists(self, project_id):
        return True


class FakeQueryEmbedder:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def embed_query(self, text):
        self.calls.append(text)
        return self.result


class FakeProjectSearchVectorStore:
    def __init__(self, result=None):
        self.result = result
        self.calls = []

    async def search(self, project_id, vector, limit):
        self.calls.append({
            "project_id": project_id,
            "vector": vector,
            "limit": limit,
        })
        return self.result


def make_telemetry(
    *,
    success=True,
    content=None,
    error_message=None,
):
    return EmbeddingTelemetry(
        content=content,
        provider="test-provider",
        model="test-model",
        operation="embedding",
        latency_ms=12.5,
        success=success,
        prompt_tokens=5,
        completion_tokens=0,
        total_tokens=5,
        error_message=error_message,
    )


def build_use_case(embedding_result, search_result=None):
    embedder = FakeQueryEmbedder(embedding_result)
    vector_store = FakeProjectSearchVectorStore(search_result)

    use_case = SearchProject(
        project_repository=FakeProjectRepository(),
        query_embedder=embedder,
        vector_store=vector_store,
    )

    return use_case, embedder, vector_store


def test_search_project_success_preserves_documents_and_order():
    documents = [
        RetrievedChunk(text="First result", score=0.95),
        RetrievedChunk(text="Second result", score=0.82),
    ]

    embedding_result = QueryEmbeddingResult(
        vector=[0.1, 0.2, 0.3],
        telemetry=make_telemetry(
            content=[0.1, 0.2, 0.3],
        ),
    )

    use_case, embedder, vector_store = build_use_case(
        embedding_result,
        documents,
    )

    result = asyncio.run(
        use_case.execute(
            SearchProjectCommand(
                project_id=15,
                text="What is machine learning?",
                limit=5,
            )
        )
    )

    assert result.outcome == "success"
    assert result.documents == tuple(documents)
    assert [doc.text for doc in result.documents] == [
        "First result",
        "Second result",
    ]
    assert [doc.score for doc in result.documents] == [0.95, 0.82]

    assert embedder.calls == ["What is machine learning?"]
    assert vector_store.calls == [{
        "project_id": 15,
        "vector": [0.1, 0.2, 0.3],
        "limit": 5,
    }]

    # Raw query embeddings must not leak through telemetry.
    assert result.telemetry.content == []


def test_search_project_embedding_failure_skips_vector_search():
    embedding_result = QueryEmbeddingResult(
        vector=None,
        telemetry=make_telemetry(
            success=False,
            content=None,
            error_message="Embedding provider unavailable",
        ),
    )

    use_case, embedder, vector_store = build_use_case(
        embedding_result,
        [],
    )

    result = asyncio.run(
        use_case.execute(
            SearchProjectCommand(
                project_id=15,
                text="Search query",
            )
        )
    )

    assert result.outcome == "embedding_error"
    assert result.documents == ()
    assert result.telemetry.success is False
    assert result.telemetry.error_message == (
        "Embedding provider unavailable"
    )

    assert embedder.calls == ["Search query"]
    assert vector_store.calls == []


def test_search_project_empty_results_returns_success():
    embedding_result = QueryEmbeddingResult(
        vector=[0.1, 0.2, 0.3],
        telemetry=make_telemetry(
            content=[0.1, 0.2, 0.3],
        ),
    )

    use_case, _embedder, vector_store = build_use_case(
        embedding_result,
        [],
    )

    result = asyncio.run(
        use_case.execute(
            SearchProjectCommand(
                project_id=15,
                text="Search query",
            )
        )
    )

    assert result.outcome == "success"
    assert result.documents == ()
    assert result.telemetry.content == []

    assert len(vector_store.calls) == 1


def test_search_project_missing_collection_returns_search_error():
    embedding_result = QueryEmbeddingResult(
        vector=[0.1, 0.2, 0.3],
        telemetry=make_telemetry(
            content=[0.1, 0.2, 0.3],
        ),
    )

    # The pgvector provider uses False when the collection is missing.
    use_case, _embedder, vector_store = build_use_case(
        embedding_result,
        None,
    )

    result = asyncio.run(
        use_case.execute(
            SearchProjectCommand(
                project_id=15,
                text="Search query",
            )
        )
    )

    assert result.outcome == "search_error"
    assert result.documents == ()
    assert result.telemetry.content == []

    assert len(vector_store.calls) == 1

def test_search_project_rejects_missing_project_before_embedding():
    import pytest

    from minirag.application.errors import ApplicationError, ErrorCode

    class MissingProjectRepository:
        async def exists(self, project_id):
            return False

    embedding_result = QueryEmbeddingResult(
        vector=[0.1, 0.2, 0.3],
        telemetry=make_telemetry(content=[0.1, 0.2, 0.3]),
    )
    embedder = FakeQueryEmbedder(embedding_result)
    vector_store = FakeProjectSearchVectorStore([])
    use_case = SearchProject(
        project_repository=MissingProjectRepository(),
        query_embedder=embedder,
        vector_store=vector_store,
    )

    with pytest.raises(ApplicationError) as exc_info:
        asyncio.run(
            use_case.execute(
                SearchProjectCommand(project_id=999, text="query")
            )
        )
    assert exc_info.value.code is ErrorCode.PROJECT_NOT_FOUND

    assert embedder.calls == []
    assert vector_store.calls == []
