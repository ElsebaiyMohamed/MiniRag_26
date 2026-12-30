from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LoadedDocument:
    text: str
    metadata: dict


@dataclass
class Chunk:
    """Represents a processed text chunk with its sequence order and metadata."""

    text: str
    order: int
    metadata: dict[str, Any] = field(default_factory=dict)


class Chunker(Protocol):
    """Protocol defining the interface for document chunkers."""

    def chunk(
        self,
        documents: Iterable[LoadedDocument],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[Chunk]:
        ...


@dataclass(frozen=True)
class UploadMetadata:
    filename: str
    mime_type: str
    size_bytes: int
