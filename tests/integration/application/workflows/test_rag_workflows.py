import asyncio
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from minirag.api.deps import (
    get_answer_question_use_case,
    get_index_project_use_case,
    get_ingest_file_use_case,
    get_process_project_use_case,
    get_search_project_use_case,
)
from minirag.api.handlers import install_exception_handlers
from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.indexing.ports import (
    EmbeddingResult,
    IndexableChunk,
    VectorInsertResult,
)
from minirag.application.use_cases.indexing.views import IndexProjectCommand
from minirag.application.use_cases.ingestion.ingest_file import IngestFile
from minirag.application.use_cases.ingestion.ports import (
    AssetRecord,
    NewAsset,
    NewChunk,
    ProjectAsset,
)
from minirag.application.use_cases.ingestion.process_asset import ProcessAsset
from minirag.application.use_cases.ingestion.process_project import ProcessProject
from minirag.application.use_cases.rag.answer_question import AnswerQuestion
from minirag.application.use_cases.rag.ports import (
    EmbeddingTelemetry,
    GenerationResult,
    GenerationTelemetry,
    PromptBundle,
    QueryEmbeddingResult,
    RetrievedChunk,
)
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.domain.projects.models import AssetStatus
from minirag.helpers import get_settings
from minirag.infrastructure.adapters import LocalAssetFileResolver, LocalFileStorage
from minirag.ingestion.chunkers import create_default_chunker_factory
from minirag.ingestion.loaders import create_default_loader_registry
from minirag.models.enums import ResponseSignal
from minirag.routes.data import data_router
from minirag.routes.nlp import nlp_router


class InMemoryProjectRepository:
    def __init__(self):
        self.projects = set()

    async def get_or_create(self, project_id):
        self.projects.add(project_id)
        return project_id

    async def exists(self, project_id):
        return project_id in self.projects


class InMemoryAssetRepository:
    def __init__(self):
        self.assets = {}
        self.next_id = 1

    async def create(self, asset: NewAsset):
        asset_id = self.next_id
        self.next_id += 1
        self.assets[asset_id] = ProjectAsset(
            asset_id=asset_id,
            asset_name=asset.asset_name,
            asset_status=asset.asset_status,
        )
        return AssetRecord(asset_name=asset.asset_name)

    async def get_project_assets(self, project_id, asset_type):
        return list(self.assets.values())

    async def set_status(self, asset_id, status):
        asset = self.assets[asset_id]
        self.assets[asset_id] = ProjectAsset(
            asset_id=asset.asset_id,
            asset_name=asset.asset_name,
            asset_status=status,
        )


class InMemoryChunkRepository:
    def __init__(self):
        self.chunks = []
        self.next_id = 1

    async def add(self, chunks: list[NewChunk]):
        for chunk in chunks:
            self.chunks.append(
                IndexableChunk(
                    chunk_id=self.next_id,
                    asset_id=chunk.asset_id,
                    text=chunk.text,
                    metadata=chunk.metadata,
                )
            )
            self.next_id += 1
        return len(chunks)

    async def count_asset_chunks(self, asset_id):
        return sum(chunk.asset_id == asset_id for chunk in self.chunks)

    async def get_page(self, asset_id, page_no, page_size):
        matching = [
            chunk for chunk in self.chunks if chunk.asset_id == asset_id
        ]
        start = (page_no - 1) * page_size
        return matching[start:start + page_size]

    async def delete_project(self, project_id):
        self.chunks.clear()
        return 0


class InMemoryAssetProcessingRepository:
    def __init__(self, assets, chunks):
        self.assets = assets
        self.chunks = chunks

    async def persist(self, asset_id, chunks):
        if asset_id not in self.assets.assets:
            return 0
        if any(chunk.asset_id != asset_id for chunk in chunks):
            return 0
        count = await self.chunks.add(chunks)
        await self.assets.set_status(asset_id, AssetStatus.CHUNKED.value)
        return count


class FakeEmbedder:
    embedding_size = 2

    async def embed(self, texts):
        return EmbeddingResult(
            vectors=[[1.0, 0.0] for _ in texts],
            success=True,
        )


class FakeQueryEmbedder:
    async def embed_query(self, text):
        return QueryEmbeddingResult(
            vector=[1.0, 0.0],
            telemetry=EmbeddingTelemetry(
                content=[1.0, 0.0],
                provider="fake",
                model="fake-embedding",
                operation="embed_text",
                latency_ms=1.0,
                success=True,
            ),
        )


class InMemoryVectorStore:
    def __init__(self):
        self.documents = []

    async def create_collection(self, project_id, embedding_size, do_reset=False):
        if do_reset:
            self.documents.clear()
        return True

    async def delete_asset_vectors(self, project_id, asset_id):
        before = len(self.documents)
        self.documents = [
            document
            for document in self.documents
            if document["asset_id"] != asset_id
        ]
        return before - len(self.documents)

    async def insert_many(
        self,
        project_id,
        texts,
        vectors,
        chunk_ids,
        asset_ids,
        metadatas,
    ):
        self.documents.extend(
            {
                "asset_id": asset_id,
                "document": RetrievedChunk(text=text, score=0.95),
            }
            for text, asset_id in zip(texts, asset_ids, strict=True)
        )
        return VectorInsertResult(success=len(texts), failed=0)

    async def search(self, project_id, vector, limit):
        return [item["document"] for item in self.documents[:limit]]


@pytest.mark.asyncio
async def test_index_project_survives_two_rate_limits():
    projects = InMemoryProjectRepository()
    await projects.get_or_create(1)
    assets = InMemoryAssetRepository()
    assets.assets[1] = ProjectAsset(1, "battery.txt", AssetStatus.CHUNKED.value)
    chunks = InMemoryChunkRepository()
    chunks.chunks = [IndexableChunk(10, 1, "Battery", {"page": 2})]
    vectors = InMemoryVectorStore()
    delays = []

    async def sleep(seconds):
        delays.append(seconds)

    class RateLimited(FakeEmbedder):
        calls = 0

        async def embed(self, texts):
            self.calls += 1
            if self.calls <= 2:
                return EmbeddingResult([], False, status_code=429, retry_after_seconds=3)
            return await super().embed(texts)

    embedder = RateLimited()
    index = IndexProject(projects, assets, chunks, embedder, vectors, sleep=sleep)
    result = await index.execute(IndexProjectCommand(1))
    assert result.outcome == "success"
    assert result.failed_chunk_ids == ()
    assert embedder.calls == 3 and delays == [3, 3]
    assert assets.assets[1].asset_status == AssetStatus.INDEXED.value
    assert [item["document"].text for item in vectors.documents] == ["Battery"]


class FakePromptBuilder:
    def build(self, query, documents):
        content = "\n".join(document.text for document in documents)
        return PromptBundle(
            system_prompt="Answer only from the provided documents.",
            user_prompt=f"Question: {query}\nDocuments: {content}",
        )


class FakeAnswerGenerator:
    async def generate(self, prompt, chat_history):
        return GenerationResult(
            content="The answer is 42.",
            telemetry=GenerationTelemetry(
                provider="fake",
                model="fake-generation",
                operation="generate_text",
                latency_ms=2.0,
                success=True,
            ),
        )


@pytest.mark.asyncio
async def test_upload_process_index_search_and_answer_end_to_end(tmp_path):
    projects = InMemoryProjectRepository()
    assets = InMemoryAssetRepository()
    chunks = InMemoryChunkRepository()
    loader_registry = create_default_loader_registry()
    chunker_factory = create_default_chunker_factory()
    vector_store = InMemoryVectorStore()

    ingest_file = IngestFile(
        loader_registry=loader_registry,
        file_storage=LocalFileStorage(Path(tmp_path)),
        project_repository=projects,
        asset_repository=assets,
        allowed_mime_types={"text/plain"},
        max_size_bytes=1024 * 1024,
        chunk_size=64,
    )
    process_asset = ProcessAsset(
        file_resolver=LocalAssetFileResolver(Path(tmp_path)),
        loader_registry=loader_registry,
        chunker_factory=chunker_factory,
        processing_repository=InMemoryAssetProcessingRepository(
            assets,
            chunks,
        ),
    )
    process_project = ProcessProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        process_asset=process_asset,
        loader_registry=loader_registry,
        processing_semaphore=asyncio.Semaphore(2),
    )
    index_project = IndexProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        embedder=FakeEmbedder(),
        vector_store=vector_store,
    )
    search_project = SearchProject(
        project_repository=projects,
        query_embedder=FakeQueryEmbedder(),
        vector_store=vector_store,
    )
    answer_question = AnswerQuestion(
        search_project=search_project,
        prompt_builder=FakePromptBuilder(),
        answer_generator=FakeAnswerGenerator(),
    )

    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(data_router)
    app.include_router(nlp_router)
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file
    app.dependency_overrides[get_process_project_use_case] = lambda: process_project
    app.dependency_overrides[get_index_project_use_case] = lambda: index_project
    app.dependency_overrides[get_search_project_use_case] = lambda: search_project
    app.dependency_overrides[get_answer_question_use_case] = lambda: answer_question

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            "/api/v1/data/upload/42",
            files={"file": ("facts.txt", b"The answer is 42.\n", "text/plain")},
        )
        process = await client.post(
            "/api/v1/data/process/42",
            json={"chunk_size": 100},
        )
        index = await client.post(
            "/api/v1/nlp/index/push/42",
            json={},
        )
        search = await client.post(
            "/api/v1/nlp/index/search/42",
            json={"text": "What is the answer?", "limit": 3},
        )
        answer = await client.post(
            "/api/v1/nlp/index/answer/42",
            json={"text": "What is the answer?", "debug": True},
        )

    assert upload.status_code == 200
    assert upload.json()["signal"] == ResponseSignal.FILE_UPLOAD_SUCCESS.value
    assert process.status_code == 200
    assert process.json()["no_files_success"] == 1
    assert process.json()["no_records_added"] == 1
    file_result = process.json()["file_results"][0]

    assert file_result["file_name"].endswith("facts.txt")
    assert file_result["file_type"] == "txt"
    assert file_result["outcome"] == "success"
    assert file_result["duration_seconds"] >= 0
    assert file_result["error"] is None
    assert index.status_code == 200
    assert index.json()["signal"] == ResponseSignal.INSERT_INTO_VECTOR_DATABASE_SUCCESS.value
    assert search.status_code == 200
    assert search.json()["result"][0]["text"] == "The answer is 42.\n"
    assert answer.status_code == 200
    assert answer.json()["answer"] == "The answer is 42."
    assert "full_prompt" in answer.json()
    assert assets.assets[1].asset_status == AssetStatus.INDEXED.value


@pytest.mark.asyncio
async def test_csv_upload_process_index_and_search_returns_matching_row(
    tmp_path,
):
    projects = InMemoryProjectRepository()
    assets = InMemoryAssetRepository()
    chunks = InMemoryChunkRepository()

    # One CSV row per document makes row-level retrieval independently testable.
    loader_registry = create_default_loader_registry(csv_rows_per_doc=1)
    chunker_factory = create_default_chunker_factory()
    vector_store = InMemoryVectorStore()

    ingest_file = IngestFile(
        loader_registry=loader_registry,
        file_storage=LocalFileStorage(Path(tmp_path)),
        project_repository=projects,
        asset_repository=assets,
        allowed_mime_types={"text/csv"},
        max_size_bytes=1024 * 1024,
        chunk_size=128,
    )

    process_asset = ProcessAsset(
        file_resolver=LocalAssetFileResolver(Path(tmp_path)),
        loader_registry=loader_registry,
        chunker_factory=chunker_factory,
        processing_repository=InMemoryAssetProcessingRepository(
            assets,
            chunks,
        ),
    )

    process_project = ProcessProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        process_asset=process_asset,
        loader_registry=loader_registry,
        processing_semaphore=asyncio.Semaphore(2),
    )

    index_project = IndexProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        embedder=FakeEmbedder(),
        vector_store=vector_store,
    )

    search_project = SearchProject(
        project_repository=projects,
        query_embedder=FakeQueryEmbedder(),
        vector_store=vector_store,
    )

    app = FastAPI()
    install_exception_handlers(app)

    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )

    app.include_router(data_router)
    app.include_router(nlp_router)

    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file
    app.dependency_overrides[get_process_project_use_case] = (
        lambda: process_project
    )
    app.dependency_overrides[get_index_project_use_case] = lambda: index_project
    app.dependency_overrides[get_search_project_use_case] = lambda: search_project

    csv_content = (
        b"product,price,currency\n"
        b"Keyboard,50,USD\n"
        b"Mouse,25,USD\n"
        b"Monitor,180,USD\n"
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            "/api/v1/data/upload/42",
            files={
                "file": (
                    "products.csv",
                    csv_content,
                    "text/csv",
                )
            },
        )

        process = await client.post(
            "/api/v1/data/process/42",
            json={"chunk_size": 128},
        )

        index = await client.post(
            "/api/v1/nlp/index/push/42",
            json={},
        )

        search = await client.post(
            "/api/v1/nlp/index/search/42",
            json={"text": "price of Mouse", "limit": 3},
        )

    assert upload.status_code == 200
    assert process.status_code == 200
    assert process.json()["no_files_success"] == 1
    assert process.json()["no_records_added"] == 1

    assert index.status_code == 200
    assert index.json()["signal"] == (
        ResponseSignal.INSERT_INTO_VECTOR_DATABASE_SUCCESS.value
    )

    assert search.status_code == 200

    results = search.json()["result"]
    assert len(results) <= 3

    matching_rows = [
        result["text"]
        for result in results
        if (
            "product: Mouse" in result["text"]
            and "price: 25" in result["text"]
            and "currency: USD" in result["text"]
        )
    ]

    assert matching_rows, (
        "The search results did not contain the CSV row for Mouse."
    )

    assert assets.assets[1].asset_status == AssetStatus.INDEXED.value


@pytest.mark.asyncio
async def test_docx_upload_and_processing_end_to_end(tmp_path):
    pytest.importorskip(
        "docx",
        reason="DOCX end-to-end test requires the optional 'docx' extra",
    )

    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "docs"
        / "docx"
        / "small"
        / "ordered_with_table.docx"
    )
    projects = InMemoryProjectRepository()
    assets = InMemoryAssetRepository()
    chunks = InMemoryChunkRepository()
    loader_registry = create_default_loader_registry()
    chunker_factory = create_default_chunker_factory()
    mime_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    ingest_file = IngestFile(
        loader_registry=loader_registry,
        file_storage=LocalFileStorage(Path(tmp_path)),
        project_repository=projects,
        asset_repository=assets,
        allowed_mime_types={mime_type},
        max_size_bytes=1024 * 1024,
        chunk_size=64,
    )
    process_asset = ProcessAsset(
        file_resolver=LocalAssetFileResolver(Path(tmp_path)),
        loader_registry=loader_registry,
        chunker_factory=chunker_factory,
        processing_repository=InMemoryAssetProcessingRepository(
            assets,
            chunks,
        ),
    )
    process_project = ProcessProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        process_asset=process_asset,
        loader_registry=loader_registry,
        processing_semaphore=asyncio.Semaphore(2),
    )

    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(data_router)
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file
    app.dependency_overrides[get_process_project_use_case] = (
        lambda: process_project
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            "/api/v1/data/upload/73",
            files={
                "file": (
                    fixture_path.name,
                    fixture_path.read_bytes(),
                    mime_type,
                )
            },
        )
        process = await client.post(
            "/api/v1/data/process/73",
            json={"chunk_size": 5000},
        )

    assert upload.status_code == 200
    assert upload.json()["signal"] == ResponseSignal.FILE_UPLOAD_SUCCESS.value
    assert process.status_code == 200
    assert process.json()["no_files_success"] == 1
    assert chunks.chunks
    assert any(
        "Access review | Security team" in chunk.text
        for chunk in chunks.chunks
    )
    assert {section for chunk in chunks.chunks for section in chunk.metadata["sections"]} == {
        "Operations",
        "Operations > Controls",
        "Recovery",
    }


@pytest.mark.asyncio
async def test_docx_upload_returns_unsupported_signal_without_extra(
    monkeypatch,
    tmp_path,
):
    from minirag.ingestion import loaders

    monkeypatch.setattr(loaders, "DocxLoader", None)
    projects = InMemoryProjectRepository()
    assets = InMemoryAssetRepository()
    loader_registry = create_default_loader_registry()
    mime_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    ingest_file = IngestFile(
        loader_registry=loader_registry,
        file_storage=LocalFileStorage(Path(tmp_path)),
        project_repository=projects,
        asset_repository=assets,
        allowed_mime_types={mime_type},
        max_size_bytes=1024 * 1024,
        chunk_size=64,
    )

    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(data_router)
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/data/upload/73",
            files={
                "file": (
                    "document.docx",
                    b"not parsed because the extra is missing",
                    mime_type,
                )
            },
        )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "UNSUPPORTED_UPLOAD_TYPE"
    assert projects.projects == set()


@pytest.mark.asyncio
async def test_epub_upload_and_processing_end_to_end(tmp_path):
    pytest.importorskip(
        "ebooklib",
        reason="EPUB end-to-end test requires the optional 'epub' extra",
    )
    pytest.importorskip("bs4", reason="EPUB end-to-end test requires the 'epub' extra")
    pytest.importorskip("lxml", reason="EPUB end-to-end test requires the 'epub' extra")

    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "docs"
        / "epub"
        / "small"
        / "alice_public_domain.epub"
    )
    projects = InMemoryProjectRepository()
    assets = InMemoryAssetRepository()
    chunks = InMemoryChunkRepository()
    loader_registry = create_default_loader_registry()
    chunker_factory = create_default_chunker_factory()
    mime_type = "application/epub+zip"

    ingest_file = IngestFile(
        loader_registry=loader_registry,
        file_storage=LocalFileStorage(Path(tmp_path)),
        project_repository=projects,
        asset_repository=assets,
        allowed_mime_types={mime_type},
        max_size_bytes=1024 * 1024,
        chunk_size=64,
    )
    process_asset = ProcessAsset(
        file_resolver=LocalAssetFileResolver(Path(tmp_path)),
        loader_registry=loader_registry,
        chunker_factory=chunker_factory,
        processing_repository=InMemoryAssetProcessingRepository(assets, chunks),
    )
    process_project = ProcessProject(
        project_repository=projects,
        asset_repository=assets,
        chunk_repository=chunks,
        process_asset=process_asset,
        loader_registry=loader_registry,
        processing_semaphore=asyncio.Semaphore(2),
    )

    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(data_router)
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file
    app.dependency_overrides[get_process_project_use_case] = lambda: process_project

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            "/api/v1/data/upload/75",
            files={"file": (fixture_path.name, fixture_path.read_bytes(), mime_type)},
        )
        process = await client.post(
            "/api/v1/data/process/75",
            json={"chunk_size": 5000},
        )

    assert upload.status_code == 200
    assert upload.json()["signal"] == ResponseSignal.FILE_UPLOAD_SUCCESS.value
    assert process.status_code == 200
    assert process.json()["no_files_success"] == 1
    assert chunks.chunks
    assert any("Alice was beginning" in chunk.text for chunk in chunks.chunks)
    assert any("Curiouser and curiouser" in chunk.text for chunk in chunks.chunks)
    assert {
        page_range["metadata"]["chapter_title"]
        for chunk in chunks.chunks
        for page_range in chunk.metadata["page_ranges"]
    } == {
        "Down the Rabbit-Hole",
        "The Pool of Tears",
    }
