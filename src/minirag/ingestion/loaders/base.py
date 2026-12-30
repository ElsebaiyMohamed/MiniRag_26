from pathlib import Path
from typing import List, Protocol, Tuple

from minirag.domain.ingestion.models import LoadedDocument


class DocumentLoader(Protocol):
    extensions: Tuple[str, ...]
    mime_types: Tuple[str, ...]

    def load(self, path: Path) -> List[LoadedDocument]:
        ...


__all__ = ["DocumentLoader", "LoadedDocument"]
