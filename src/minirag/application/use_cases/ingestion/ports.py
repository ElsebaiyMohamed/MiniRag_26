from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class UploadSource(Protocol):
    """Framework-independent interface for an uploaded file."""

    filename: str | None
    content_type: str | None
    size: int

    async def read(self, size: int = -1) -> bytes: ...


class LoadedDocumentInfo(Protocol):
    """Framework-independent loaded document representation."""

    text: str
    metadata: dict[str, Any]


class DocumentLoaderInfo(Protocol):
    """Metadata and loading interface exposed by a registered loader."""

    mime_types: tuple[str, ...]

    def load(self, path: Path) -> list[LoadedDocumentInfo]: ...


class LoaderResolver(Protocol):
    """Resolves document loaders and reports supported file extensions."""

    def for_path(self, path: Path) -> DocumentLoaderInfo: ...

    def supported_extensions(self) -> set[str]: ...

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
    ) -> str: ...

    async def delete(
        self,
        project_id: int,
        stored_filename: str,
    ) -> None: ...


class ProjectRepository(Protocol):
    """Reads projects and creates them for ingestion when required."""

    async def get_or_create(self, project_id: int) -> int: ...

    async def exists(self, project_id: int) -> bool: ...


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

    async def create(self, asset: NewAsset) -> AssetRecord: ...

    async def get_project_assets(
        self,
        project_id: int,
        asset_type: str,
    ) -> list[ProjectAsset]: ...

    async def set_status(self, asset_id: int, status: int) -> None: ...


class AssetFileResolver(Protocol):
    """Resolves the physical path of a stored asset."""

    def resolve(self, project_id: int, asset_name: str) -> Path: ...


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
    ) -> list[ChunkInfo]: ...


class ChunkerResolver(Protocol):
    """Resolves a configured chunker."""

    def get_chunker(self, name: str | None) -> ChunkerInfo: ...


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
    ) -> int: ...
