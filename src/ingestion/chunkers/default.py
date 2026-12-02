from typing import Iterable, List

from .base import Chunk
from ..loaders import LoadedDocument


class DefaultChunker:
    """Apply newline-based splitting while preserving document context."""

    def chunk(
        self,
        documents: Iterable[LoadedDocument],
        chunk_size: int,
        chunk_overlap: int,
    ) -> List[Chunk]:
        # Note: chunk_overlap is accepted per protocol contract but ignored
        # per legacy rules.
        chunks: List[Chunk] = []
        current_chunk_text = ""
        current_metadata = {}
        order = 1

        for doc in documents:
            doc_text = doc.text or ""
            doc_metadata = doc.metadata or {}

            # Keep DOCX sections, XLSX worksheets, and EPUB chapters in
            # separate chunks so metadata remains aligned with the content.
            section_changed = (
                "section" in doc_metadata
                and doc_metadata.get("section")
                != current_metadata.get("section")
            )
            sheet_context_changed = (
                "sheet" in doc_metadata or "sheet" in current_metadata
            ) and (
                doc_metadata.get("sheet") != current_metadata.get("sheet")
                or doc_metadata.get("columns") != current_metadata.get("columns")
                or doc_metadata.get("source") != current_metadata.get("source")
            )
            chapter_context_changed = (
                "chapter_index" in doc_metadata
                or "chapter_index" in current_metadata
            ) and (
                doc_metadata.get("chapter_index")
                != current_metadata.get("chapter_index")
                or doc_metadata.get("source") != current_metadata.get("source")
            )
            if current_chunk_text and (
                section_changed
                or sheet_context_changed
                or chapter_context_changed
            ):
                chunks.append(
                    Chunk(
                        text=current_chunk_text.strip(),
                        order=order,
                        metadata=current_metadata,
                    )
                )
                order += 1
                current_chunk_text = ""

            lines = doc_text.split("\n")
            sheet_context = []
            if "sheet" in doc_metadata:
                sheet_context = [
                    f"Sheet: {doc_metadata['sheet']}",
                    f"Columns: {', '.join(doc_metadata.get('columns', []))}",
                ]
                if lines[:2] == sheet_context:
                    lines = lines[2:]

            for line in lines:
                cleaned_line = line.strip()
                # Discard lines of length <= 1
                if len(cleaned_line) <= 1:
                    continue

                # Repeat XLSX sheet context at the start of each resulting chunk.
                if not current_chunk_text:
                    current_chunk_text = "\n".join(sheet_context)
                    current_metadata = doc_metadata

                current_chunk_text += (
                    "\n" if current_chunk_text else ""
                ) + cleaned_line

                # If adding this line exceeds chunk_size, flush the current chunk.
                if len(current_chunk_text) > chunk_size:
                    chunks.append(
                        Chunk(
                            text=current_chunk_text.strip(),
                            order=order,
                            metadata=current_metadata,
                        )
                    )
                    order += 1
                    current_chunk_text = ""



        # Flush any remaining text in the buffer
        if current_chunk_text:
            chunks.append(
                Chunk(
                    text=current_chunk_text.strip(),
                    order=order,
                    metadata=current_metadata,
                )
            )

        return chunks