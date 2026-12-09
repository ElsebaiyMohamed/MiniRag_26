from .base import Chunk, Chunker
from .default import DefaultChunker
from .factory import ChunkerFactory


def create_default_chunker_factory(max_tokens: int = 8192) -> ChunkerFactory:
    chunker_factory = ChunkerFactory(max_tokens=max_tokens)
    chunker_factory.register(name="default", chunker=DefaultChunker(max_tokens=max_tokens))
    # new register per chunkers
    return chunker_factory


__all__ = [
    "Chunk",
    "Chunker",
    "DefaultChunker",
    "ChunkerFactory",
    "create_default_chunker_factory",
]
