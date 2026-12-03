from .base import Chunker
from .default import DefaultChunker


class ChunkerFactory:
    """Factory to instantiate the configured chunker implementation."""
    def __init__(self):
        self._chunkers: dict[str, Chunker] = {}
        self._default_chunker = DefaultChunker()

    def register(self, name: str, chunker: Chunker) -> None:
        self._chunkers[name] = chunker

    def get_chunker(self, name: str) -> Chunker:
        return self._chunkers.get(name, self._default_chunker)
