from minirag.domain.ingestion.models import Chunker
from minirag.domain.ingestion.chunking.default import DefaultChunker


class ChunkerFactory:
    """Factory to instantiate the configured chunker implementation."""
    def __init__(self, max_tokens: int = 8192, default_name: str = "default"):
        self._chunkers: dict[str, Chunker] = {}
        self._default_name = default_name
        self._default_chunker = DefaultChunker(max_tokens=max_tokens)

    def register(self, name: str, chunker: Chunker) -> None:
        self._chunkers[name] = chunker

    def get_chunker(self, name: str | None) -> Chunker:
        if name is None:
            name = self._default_name
        return self._chunkers.get(name, self._default_chunker)
