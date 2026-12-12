from typing import Iterable, List

from .base import Chunk
from ..loaders import LoadedDocument


class DefaultChunker:
    """Apply newline-based splitting while preserving document context."""

    def __init__(self, max_tokens: int = 8192):
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        self.max_tokens = max_tokens

    def chunk(
        self,
        documents: Iterable[LoadedDocument],
        chunk_size: int,
        chunk_overlap: int,
    ) -> List[Chunk]:
        if chunk_size <= 0 or not 0 <= chunk_overlap < chunk_size:
            raise ValueError("chunk_overlap must satisfy 0 <= overlap < chunk_size")

        chunks: List[Chunk] = []
        current_text = ""
        current_pages: list[int | None] = []
        current_metadata = {}
        prefix_length = 0
        pending_overlap = ""
        pending_pages: list[int | None] = []
        current_row_start: int | None = None
        current_row_end: int | None = None
        pending_row_start: int | None = None
        pending_row_end: int | None = None
        order = 1
        last_document_metadata: dict = {}

        def chunk_metadata() -> dict:
            metadata = dict(current_metadata)
            pages = [page for page in current_pages if page is not None]
            if pages:
                metadata.update(
                    page_start=pages[0],
                    page_end=pages[-1],
                    page=pages[0],
                )
            if current_row_start is not None and current_row_end is not None:
                metadata.update(
                    row_start=current_row_start,
                    row_end=current_row_end,
                )
            return metadata

        def flush(*, keep_overlap: bool) -> None:
            nonlocal current_text, current_pages, current_metadata, prefix_length
            nonlocal pending_overlap, pending_pages, order
            nonlocal current_row_start, current_row_end
            nonlocal pending_row_start, pending_row_end

            if current_text:
                chunks.append(
                    Chunk(
                        text=current_text,
                        order=order,
                        metadata=chunk_metadata(),
                    )
                )
                order += 1

                if keep_overlap:
                    start = _overlap_start(current_text, chunk_overlap)
                    pending_overlap = current_text[start:]
                    pending_pages = current_pages[start : start + len(pending_overlap)]
                    pending_row_start = current_row_start
                    pending_row_end = current_row_end
                else:
                    pending_overlap = ""
                    pending_pages = []
                    pending_row_start = None
                    pending_row_end = None

            current_text = ""
            current_pages = []
            current_metadata = {}
            prefix_length = 0
            current_row_start = pending_row_start
            current_row_end = pending_row_end
            if not keep_overlap:
                current_row_start = None
                current_row_end = None

        def start_chunk(
            metadata: dict,
            sheet_context: list[str],
            first_line: str,
        ) -> None:
            nonlocal current_text, current_pages, current_metadata, prefix_length
            nonlocal pending_overlap, pending_pages
            nonlocal current_row_start, current_row_end
            nonlocal pending_row_start, pending_row_end

            current_metadata = dict(metadata)
            if current_row_start is None:
                row_start = metadata.get("row_start")
                current_row_start = row_start if isinstance(row_start, int) else None
            row_end = metadata.get("row_end")
            if isinstance(row_end, int):
                current_row_end = max(current_row_end or row_end, row_end)
            context_text = "\n".join(sheet_context)
            context_separator = "\n" if context_text else ""
            if context_text and _max_fitting_prefix(
                context_text,
                context_separator,
                first_line,
                chunk_size,
                self.max_tokens,
            ) == 0:
                raise ValueError("chunk context exceeds configured limits")

            overlap = pending_overlap
            if overlap and _max_fitting_prefix(
                "\n".join(part for part in (context_text, overlap) if part),
                "\n" if context_text and overlap else "",
                first_line,
                chunk_size,
                self.max_tokens,
            ) == 0:
                overlap = ""

            prefix_parts = [part for part in (context_text, overlap) if part]
            current_text = "\n".join(prefix_parts)
            prefix_length = len(current_text)
            context_length = len(context_text)
            current_pages = [None] * len(current_text)
            if overlap:
                separator_length = 1 if context_length else 0
                overlap_start = context_length + separator_length
                current_pages[overlap_start:] = pending_pages
            pending_overlap = ""
            pending_pages = []
            pending_row_start = None
            pending_row_end = None

        def append_line(line: str, page: int | None, metadata: dict, sheet_context: list[str]) -> None:
            nonlocal current_text, current_pages, prefix_length, current_row_end

            remaining = line
            while remaining:
                if not current_text:
                    start_chunk(metadata, sheet_context, remaining)

                row_end = metadata.get("row_end")
                if isinstance(row_end, int):
                    current_row_end = max(current_row_end or row_end, row_end)

                separator = "\n" if current_text else ""
                fit = _max_fitting_prefix(
                    current_text,
                    separator,
                    remaining,
                    chunk_size,
                    self.max_tokens,
                )
                if fit == len(remaining):
                    current_text += separator + remaining
                    current_pages.extend([page] * (len(separator) + len(remaining)))
                    return

                if (
                    current_text
                    and prefix_length < len(current_text)
                    and _max_fitting_prefix(
                        "", "", remaining, chunk_size, self.max_tokens
                    )
                    == len(remaining)
                ):
                    flush(keep_overlap=True)
                    continue

                if fit == 0:
                    if not current_text or prefix_length == len(current_text):
                        raise ValueError("chunk context exceeds configured limits")
                    flush(keep_overlap=True)
                    continue

                prefix = remaining[:fit]
                boundary = max(
                    (index for index, character in enumerate(prefix) if character.isspace()),
                    default=-1,
                )
                if boundary > 0:
                    prefix = remaining[: boundary + 1]
                    remaining = remaining[boundary + 1 :]
                else:
                    remaining = remaining[fit:]

                current_text += separator + prefix
                current_pages.extend([page] * (len(separator) + len(prefix)))
                prefix_length = min(prefix_length, len(current_text) - len(prefix))
                flush(keep_overlap=True)

        for doc in documents:
            doc_text = doc.text or ""
            doc_metadata = doc.metadata or {}
            source_changed = (
                ("source" in doc_metadata or "source" in last_document_metadata)
                and doc_metadata.get("source")
                != last_document_metadata.get("source")
            )

            section_changed = (
                "section" in doc_metadata
                and doc_metadata.get("section")
                != last_document_metadata.get("section")
            )
            sheet_context_changed = (
                "sheet" in doc_metadata or "sheet" in last_document_metadata
            ) and (
                doc_metadata.get("sheet") != last_document_metadata.get("sheet")
                or doc_metadata.get("columns")
                != last_document_metadata.get("columns")
            )
            chapter_context_changed = (
                "chapter_index" in doc_metadata
                or "chapter_index" in last_document_metadata
            ) and (
                doc_metadata.get("chapter_index")
                != last_document_metadata.get("chapter_index")
            )
            if (
                source_changed
                or section_changed
                or sheet_context_changed
                or chapter_context_changed
            ) and (
                current_text or pending_overlap
            ):
                flush(keep_overlap=False)

            lines = doc_text.split("\n")
            sheet_context = []
            if doc_metadata.get("sheet") is not None:
                sheet_context = [
                    f"Sheet: {doc_metadata['sheet']}",
                    f"Columns: {', '.join(doc_metadata.get('columns', []))}",
                ]
                if lines[:2] == sheet_context:
                    lines = lines[2:]

            page = doc_metadata.get("page")
            if not isinstance(page, int) or isinstance(page, bool):
                page = None

            for line in lines:
                cleaned_line = line.strip()
                if not cleaned_line:
                    continue
                append_line(cleaned_line, page, doc_metadata, sheet_context)

            last_document_metadata = dict(doc_metadata)

        flush(keep_overlap=False)
        return chunks


def _overlap_start(text: str, overlap: int) -> int:
    if overlap == 0 or len(text) <= overlap:
        return len(text)

    suffix_start = len(text) - overlap
    separator = next(
        (
            index
            for index, character in enumerate(text[suffix_start:])
            if character.isspace()
        ),
        None,
    )
    if separator is None:
        return len(text)
    return suffix_start + separator + 1


def _estimated_tokens(text: str) -> int:
    return (len(text.encode("utf-8")) + 3) // 4


def _max_fitting_prefix(
    current: str,
    separator: str,
    candidate: str,
    chunk_size: int,
    max_tokens: int,
) -> int:
    low = 0
    high = min(len(candidate), max(0, chunk_size - len(current) - len(separator)))
    while low < high:
        middle = (low + high + 1) // 2
        combined = current + separator + candidate[:middle]
        if _estimated_tokens(combined) <= max_tokens:
            low = middle
        else:
            high = middle - 1
    return low
