"""Direct tests for immutable application DTOs and port declarations."""

import inspect
from dataclasses import FrozenInstanceError, asdict, is_dataclass
from typing import get_type_hints

import pytest

from minirag.application.use_cases.indexing import ports as indexing_ports
from minirag.application.use_cases.ingestion import ports as ingestion_ports
from minirag.application.use_cases.rag import ports as rag_ports


def _get_symbol(name: str):
    for module in (ingestion_ports, indexing_ports, rag_ports):
        if hasattr(module, name):
            return getattr(module, name)
    raise AttributeError(f"Symbol {name!r} not found in any feature-slice ports module")


@pytest.fixture
def dto_samples():
    telemetry = rag_ports.EmbeddingTelemetry(
        content=["query"],
        provider="provider",
        model="model",
        operation="embed_text",
        latency_ms=1.5,
        success=True,
    )
    generation_telemetry = rag_ports.GenerationTelemetry(
        provider="provider",
        model="model",
        operation="generate_text",
        latency_ms=2.5,
        success=True,
    )
    return [
        (ingestion_ports.NewAsset(1, "file", "doc.txt", 12, 0), {"project_id": 1, "asset_type": "file", "asset_name": "doc.txt", "asset_size": 12, "asset_status": 0}),
        (ingestion_ports.AssetRecord("doc.txt"), {"asset_name": "doc.txt"}),
        (ingestion_ports.ProjectAsset(2, "doc.txt", 1), {"asset_id": 2, "asset_name": "doc.txt", "asset_status": 1}),
        (ingestion_ports.NewChunk(1, 2, "chunk", 0, {"source": "doc.txt"}), {"project_id": 1, "asset_id": 2, "text": "chunk", "order": 0, "metadata": {"source": "doc.txt"}}),
        (indexing_ports.IndexableChunk(3, 2, "chunk", {"source": "doc.txt"}), {"chunk_id": 3, "asset_id": 2, "text": "chunk", "metadata": {"source": "doc.txt"}}),
        (indexing_ports.EmbeddingResult([[0.1, 0.2]], True), {"vectors": [[0.1, 0.2]], "success": True, "error": None, "total_tokens": None, "status_code": None, "retry_after_seconds": None}),
        (indexing_ports.VectorInsertResult(1, 0), {"success": 1, "failed": 0, "failed_chunk_ids": ()}),
        (telemetry, {"content": ["query"], "provider": "provider", "model": "model", "operation": "embed_text", "latency_ms": 1.5, "success": True, "prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "error_message": None}),
        (rag_ports.QueryEmbeddingResult([0.1, 0.2], telemetry), {"vector": [0.1, 0.2], "telemetry": {"content": ["query"], "provider": "provider", "model": "model", "operation": "embed_text", "latency_ms": 1.5, "success": True, "prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "error_message": None}}),
        (rag_ports.RetrievedChunk("text", 0.9), {"text": "text", "score": 0.9, "metadata": {}}),
        (rag_ports.PromptBundle("system", "user"), {"system_prompt": "system", "user_prompt": "user"}),
        (rag_ports.ChatMessage("user", "hello"), {"role": "user", "content": "hello"}),
        (generation_telemetry, {"provider": "provider", "model": "model", "operation": "generate_text", "latency_ms": 2.5, "success": True, "prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "error_message": None}),
        (rag_ports.GenerationResult("answer", generation_telemetry), {"content": "answer", "telemetry": {"provider": "provider", "model": "model", "operation": "generate_text", "latency_ms": 2.5, "success": True, "prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "error_message": None}}),
    ]


def test_all_application_data_contracts_preserve_values_and_are_frozen(dto_samples):
    assert len(dto_samples) == 14

    for dto, expected in dto_samples:
        assert is_dataclass(dto)
        assert asdict(dto) == expected
        first_field = next(iter(dto.__dataclass_fields__))
        with pytest.raises(FrozenInstanceError):
            setattr(dto, first_field, object())


@pytest.mark.parametrize(
    ("dto", "expected"),
    [
        (
            rag_ports.EmbeddingTelemetry(
                content="input",
                provider="provider",
                model="model",
                operation="embed_text",
                latency_ms=1.0,
                success=False,
            ),
            {
                "prompt_tokens": None,
                "completion_tokens": None,
                "total_tokens": None,
                "error_message": None,
            },
        ),
        (
            rag_ports.GenerationTelemetry(
                provider="provider",
                model="model",
                operation="generate_text",
                latency_ms=1.0,
                success=False,
            ),
            {
                "prompt_tokens": None,
                "completion_tokens": None,
                "total_tokens": None,
                "error_message": None,
            },
        ),
    ],
)
def test_telemetry_optional_fields_default_to_none(dto, expected):
    values = asdict(dto)

    for field, value in expected.items():
        assert values[field] is value


@pytest.mark.parametrize(
    ("protocol_name", "methods", "async_methods"),
    [
        ("UploadSource", {"read"}, {"read"}),
        ("LoadedDocumentInfo", set(), set()),
        ("DocumentLoaderInfo", {"load"}, set()),
        ("LoaderResolver", {"for_path", "supported_extensions", "disabled_extensions"}, set()),
        ("FileStorage", {"store", "delete"}, {"store", "delete"}),
        ("ProjectRepository", {"get_or_create", "exists"}, {"get_or_create", "exists"}),
        ("AssetRepository", {"create", "get_project_assets", "set_status"}, {"create", "get_project_assets", "set_status"}),
        ("AssetFileResolver", {"resolve"}, set()),
        ("ChunkInfo", set(), set()),
        ("ChunkerInfo", {"chunk"}, set()),
        ("ChunkerResolver", {"get_chunker"}, set()),
        ("AssetProcessingRepository", {"persist"}, {"persist"}),
        ("ChunkRepository", {"get_page", "delete_project", "count_asset_chunks"}, {"get_page", "delete_project", "count_asset_chunks"}),
        ("IndexingMetrics", {"embedding", "chunks"}, set()),
        ("Embedder", {"embed"}, {"embed"}),
        ("VectorStore", {"create_collection", "delete_asset_vectors", "insert_many"}, {"create_collection", "delete_asset_vectors", "insert_many"}),
        ("QueryEmbedder", {"embed_query"}, {"embed_query"}),
        ("ProjectSearchVectorStore", {"search"}, {"search"}),
        ("RAGPromptBuilder", {"build"}, set()),
        ("AnswerGenerator", {"generate"}, {"generate"}),
    ],
)
def test_protocol_declares_expected_methods(protocol_name, methods, async_methods):
    protocol = _get_symbol(protocol_name)
    declared_methods = {
        name
        for name, member in vars(protocol).items()
        if callable(member) and not name.startswith("_")
    }

    assert declared_methods == methods

    for method_name in methods:
        method = getattr(protocol, method_name)
        assert inspect.iscoroutinefunction(method) is (method_name in async_methods)
        assert get_type_hints(method)


@pytest.mark.parametrize(
    ("protocol_name", "method_name", "parameters"),
    [
        ("UploadSource", "read", ["self", "size"]),
        ("DocumentLoaderInfo", "load", ["self", "path"]),
        ("LoaderResolver", "for_path", ["self", "path"]),
        ("LoaderResolver", "supported_extensions", ["self"]),
        ("LoaderResolver", "disabled_extensions", ["self"]),
        ("FileStorage", "store", ["self", "project_id", "original_filename", "source", "chunk_size"]),
        ("FileStorage", "delete", ["self", "project_id", "stored_filename"]),
        ("ProjectRepository", "get_or_create", ["self", "project_id"]),
        ("ProjectRepository", "exists", ["self", "project_id"]),
        ("AssetRepository", "create", ["self", "asset"]),
        ("AssetRepository", "get_project_assets", ["self", "project_id", "asset_type"]),
        ("AssetRepository", "set_status", ["self", "asset_id", "status"]),
        ("AssetFileResolver", "resolve", ["self", "project_id", "asset_name"]),
        ("ChunkerInfo", "chunk", ["self", "documents", "chunk_size", "chunk_overlap"]),
        ("ChunkerResolver", "get_chunker", ["self", "name"]),
        ("AssetProcessingRepository", "persist", ["self", "asset_id", "chunks"]),
        ("ChunkRepository", "get_page", ["self", "asset_id", "page_no", "page_size"]),
        ("ChunkRepository", "delete_project", ["self", "project_id"]),
        ("Embedder", "embed", ["self", "texts"]),
        ("VectorStore", "create_collection", ["self", "project_id", "embedding_size", "do_reset"]),
        ("VectorStore", "delete_asset_vectors", ["self", "project_id", "asset_id"]),
        ("VectorStore", "insert_many", ["self", "project_id", "texts", "vectors", "chunk_ids", "asset_ids", "metadatas"]),
        ("QueryEmbedder", "embed_query", ["self", "text"]),
        ("ProjectSearchVectorStore", "search", ["self", "project_id", "vector", "limit"]),
        ("RAGPromptBuilder", "build", ["self", "query", "documents"]),
        ("AnswerGenerator", "generate", ["self", "prompt", "chat_history"]),
    ],
)
def test_protocol_method_parameter_names_are_stable(protocol_name, method_name, parameters):
    method = getattr(_get_symbol(protocol_name), method_name)

    assert list(inspect.signature(method).parameters) == parameters

