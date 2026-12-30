"""Exact character windows over consecutive pages from one source file."""

from collections.abc import Iterable
from itertools import groupby

from minirag.domain.ingestion.chunking.metadata import chunk_metadata
from minirag.domain.ingestion.models import Chunk, LoadedDocument


class DefaultChunker:
    """Preserve loaded text verbatim; only size and overlap determine cuts."""

    def __init__(self, max_tokens: int = 8192):
        # Retained for callers of the old constructor/factory. It does not affect
        # character windows; provider token limits belong outside this chunker.
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")

    def chunk(
        self,
        documents: Iterable[LoadedDocument],
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[Chunk]:
        if (
            not isinstance(chunk_size, int)
            or isinstance(chunk_size, bool)
            or not isinstance(chunk_overlap, int)
            or isinstance(chunk_overlap, bool)
            or chunk_size <= 0
            or not 0 <= chunk_overlap < chunk_size
        ):
            raise ValueError("chunk_overlap must satisfy 0 <= overlap < chunk_size")

        chunks = []
        for _, group in groupby(documents, key=_source_identity):
            pages = []
            parts = []
            offset = 0
            for document in group:
                text = document.text or ""
                if text:
                    pages.append((offset, offset + len(text), document))
                    parts.append(text)
                    offset += len(text)
            text = "".join(parts)
            first_page = 0
            for start, end in self._windows(text, chunk_size, chunk_overlap):
                while pages[first_page][1] <= start:
                    first_page += 1
                last_page = first_page
                while last_page < len(pages) and pages[last_page][0] < end:
                    last_page += 1
                chunk_text = text[start:end]
                chunks.append(
                    Chunk(
                        text=chunk_text,
                        order=len(chunks) + 1,
                        metadata=chunk_metadata(
                            pages[first_page:last_page], start, end, chunk_text
                        ),
                    )
                )
        return chunks

    def _windows(self, text: str, size: int, overlap: int):
        for start in range(0, len(text), size - overlap):
            end = min(start + size, len(text))
            yield start, end
            # Do not emit an extra chunk containing only overlap.
            if end == len(text):
                break


def _source_identity(document: LoadedDocument):
    metadata = document.metadata or {}
    source = metadata.get("source") or metadata.get("file_path")
    # Without file identity, joining pages could silently merge different files.
    return str(source) if source else object()
