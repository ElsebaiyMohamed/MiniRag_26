from minirag.domain.ingestion.models import (
    Chunk,
    Chunker,
)
from minirag.domain.ingestion.chunking.default import DefaultChunker
from .factory import ChunkerFactory
from minirag.domain.ingestion.chunking.recursive import RecursiveChunker


def create_default_chunker_factory(max_tokens: int = 8192, default_name: str = "default") -> ChunkerFactory:
    chunker_factory = ChunkerFactory(max_tokens=max_tokens, default_name=default_name)
    chunker_factory.register(name="default", chunker=DefaultChunker(max_tokens=max_tokens))
    chunker_factory.register(name="recursive", chunker=RecursiveChunker(max_tokens=max_tokens))
    return chunker_factory


__all__ = [
    "Chunk",
    "Chunker",
    "ChunkerFactory",
    "DefaultChunker",
    "RecursiveChunker",
    "create_default_chunker_factory",
]
