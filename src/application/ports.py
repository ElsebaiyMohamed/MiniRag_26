
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Protocol


class UploadSource(Protocol):
    """Framework-independent interface for an uploaded file."""

    filename: str | None
    content_type: str | None
    size: int

    async def read(self, size: int = -1) -> bytes:
        ...

class LoadedDocumentInfo(Protocol):
    """Framework-independent loaded document representation."""

    text: str
    metadata: dict

class DocumentLoaderInfo(Protocol):
    """Metadata and loading interface exposed by a registered loader."""

    mime_types: tuple[str, ...]

    def load(self, path: Path) -> list[LoadedDocumentInfo]:
        ...


class LoaderResolver(Protocol):
    """Resolves document loaders and reports supported file extensions."""

    def for_path(self, path: Path) -> DocumentLoaderInfo:
        ...

    def supported_extensions(self) -> set[str]:
        ...

    def disabled_extensions(self) -> dict[str, str]:
        """Returns implemented extensions unavailable due to missing dependencies."""
        ...


class FileStorage(Protocol):
    """Stores uploaded files and returns their stored filename."""

    async def store(
        self,
        project_id: int,
        original_filename: str,
        source: UploadSource,
        chunk_size: int,
    ) -> str:
        ...

    async def delete(
        self,
        project_id: int,
        stored_filename: str,
    ) -> None:
        ...


class ProjectRepository(Protocol):
    """Reads projects and creates them for ingestion when required."""

    async def get_or_create(self, project_id: int) -> int:
        ...

    async def exists(self, project_id: int) -> bool:
        ...


@dataclass(frozen=True)
class NewAsset:
    project_id: int
    asset_type: str
    asset_name: str
    asset_size: int
    asset_status: int


@dataclass(frozen=True)
class AssetRecord:
    asset_name: str


@dataclass(frozen=True)
class ProjectAsset:
    asset_id: int
    asset_name: str
    asset_status: int


class AssetRepository(Protocol):
    """Persists and retrieves project assets."""

    async def create(self, asset: NewAsset) -> AssetRecord:
        ...

    async def get_project_assets(
        self,
        project_id: int,
        asset_type: str,
    ) -> list[ProjectAsset]:
        ...

    async def set_status(self, asset_id: int, status: int) -> None:
        ...


class AssetFileResolver(Protocol):
    """Resolves the physical path of a stored asset."""

    def resolve(self, project_id: int, asset_name: str) -> Path:
        ...


class ChunkInfo(Protocol):
    """Framework-independent chunk representation."""

    text: str
    order: int
    metadata: dict[str, Any]


class ChunkerInfo(Protocol):
    """Interface exposed by a configured chunker."""

    def chunk(
        self,
        documents: Iterable[LoadedDocumentInfo],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[ChunkInfo]:
        ...


class ChunkerResolver(Protocol):
    """Resolves a configured chunker."""

    def get_chunker(self, name: str | None) -> ChunkerInfo:
        ...


@dataclass(frozen=True)
class NewChunk:
    """Application-level representation of a chunk to persist."""

    project_id: int
    asset_id: int
    text: str
    order: int
    metadata: dict[str, Any]


class AssetProcessingRepository(Protocol):
    """Persists an asset's chunks and updates its processing status."""

    async def persist(
        self,
        asset_id: int,
        chunks: list[NewChunk],
    ) -> int:
        ...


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
    ) -> list[IndexableChunk]:
        ...

    async def delete_project(self, project_id: int) -> int:
        ...

    async def count_asset_chunks(self, asset_id: int) -> int:
        ...


class Embedder(Protocol):
    """Generates embeddings without exposing provider-specific result types."""

    embedding_size: int

    async def embed(
        self,
        texts: list[str],
    ) -> EmbeddingResult:
        ...


class VectorStore(Protocol):
    """Provides the vector operations required by project indexing."""

    async def create_collection(
        self,
        project_id: int,
        embedding_size: int,
        do_reset: bool = False,
    ) -> bool:
        ...

    async def delete_asset_vectors(
        self,
        project_id: int,
        asset_id: int,
    ) -> int:
        ...

    async def insert_many(
        self,
        project_id: int,
        texts: list[str],
        vectors: list[list[float]],
        chunk_ids: list[int],
        asset_ids: list[int],
        metadatas: list[dict[str, Any]],
    ) -> VectorInsertResult:
        ...


@dataclass(frozen=True)
class EmbeddingTelemetry:
    """Framework-independent embedding telemetry."""

    content: Any
    provider: str
    model: str
    operation: str
    latency_ms: float
    success: bool
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class QueryEmbeddingResult:
    """Query vector and its provider-independent telemetry."""

    vector: list[float] | None
    telemetry: EmbeddingTelemetry


@dataclass(frozen=True)
class RetrievedChunk:
    """A document retrieved from the project's vector collection."""

    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class QueryEmbedder(Protocol):
    """Generates an embedding for a search query."""

    async def embed_query(self, text: str) -> QueryEmbeddingResult:
        ...


class ProjectSearchVectorStore(Protocol):
    """Searches a project's vector collection."""

    async def search(
        self,
        project_id: int,
        vector: list[float],
        limit: int,
    ) -> list[RetrievedChunk] | None:
        ...

@dataclass(frozen=True)
class PromptBundle:
    """Provider-independent prompts required to generate an answer."""

    system_prompt: str
    user_prompt: str


@dataclass(frozen=True)
class ChatMessage:
    """Provider-independent chat message."""

    role: str
    content: str


@dataclass(frozen=True)
class GenerationTelemetry:
    """Provider-independent generation telemetry."""

    provider: str
    model: str
    operation: str
    latency_ms: float
    success: bool
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    """Generated answer and its provider-independent telemetry."""

    content: str | None
    telemetry: GenerationTelemetry


class RAGPromptBuilder(Protocol):
    """Builds the system and user prompts for retrieved documents."""

    def build(
        self,
        query: str,
        documents: list[RetrievedChunk],
    ) -> PromptBundle:
        ...


class AnswerGenerator(Protocol):
    """Generates an answer using provider-independent chat messages."""

    async def generate(
        self,
        prompt: str,
        chat_history: list[ChatMessage],
    ) -> GenerationResult:
        ...
