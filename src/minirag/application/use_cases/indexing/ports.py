from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class IndexableChunk:
    """Framework-independent chunk representation for vector indexing."""

    chunk_id: int
    asset_id: int
    text: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class EmbeddingResult:
    """Application-level result returned by an embedding provider."""

    vectors: list[list[float]]
    success: bool
    error: str | None = None
    total_tokens: int | None = None
    status_code: int | None = None
    retry_after_seconds: float | None = None


@dataclass(frozen=True)
class VectorInsertResult:
    """Application-level result returned by a vector store insertion."""

    success: int
    failed: int
    failed_chunk_ids: tuple[int, ...] = ()


class IndexingMetrics(Protocol):
    def embedding(self, outcome: str, elapsed_seconds: float) -> None: ...

    def chunks(self, outcome: str, count: int) -> None: ...


class ChunkRepository(Protocol):
    """Retrieves an asset's chunks and removes project chunks."""

    async def get_page(
        self,
        asset_id: int,
        page_no: int,
        page_size: int,
    ) -> list[IndexableChunk]: ...

    async def delete_project(self, project_id: int) -> int: ...

    async def count_asset_chunks(self, asset_id: int) -> int: ...


class Embedder(Protocol):
    """Generates embeddings without exposing provider-specific result types."""

    embedding_size: int

    async def embed(
        self,
        texts: list[str],
    ) -> EmbeddingResult: ...


class VectorStore(Protocol):
    """Provides the vector operations required by project indexing."""

    async def create_collection(
        self,
        project_id: int,
        embedding_size: int,
        do_reset: bool = False,
    ) -> bool: ...

    async def delete_asset_vectors(
        self,
        project_id: int,
        asset_id: int,
    ) -> int: ...

    async def insert_many(
        self,
        project_id: int,
        texts: list[str],
        vectors: list[list[float]],
        chunk_ids: list[int],
        asset_ids: list[int],
        metadatas: list[dict[str, Any]],
    ) -> VectorInsertResult: ...
