from .base import Chunk, Chunker
from .default import DefaultChunker
from .factory import ChunkerFactory
from .recursive import RecursiveChunker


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
