import re
import zipfile
from pathlib import Path
from typing import Iterator

from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from application.errors import DocumentLoadError

from .base import LoadedDocument

_OLE_COMPOUND_FILE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
_HEADING_STYLE = re.compile(r"^Heading\s*([1-6])$", re.IGNORECASE)


def _iter_body_blocks(document) -> Iterator[Paragraph | Table]:
    """Yield paragraphs and tables in their original body order."""
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield Table(child, document)


def _heading_level(paragraph: Paragraph) -> int | None:
    style = paragraph.style
    if style is None:
        return None

    style_name = getattr(style, "name", "") or ""
    match = _HEADING_STYLE.fullmatch(style_name)
    if match:
        return int(match.group(1))

    style_id = getattr(style, "style_id", "") or ""
    match = re.fullmatch(r"Heading([1-6])", style_id, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _render_table(table: Table) -> str:
    rows = []
    for row in table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        rows.append(" | ".join(cells))
    return "\n".join(rows).strip()


class DocxLoader:
    extensions = (".docx",)
    mime_types = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    def load(self, path: Path) -> list[LoadedDocument]:
        path = path.resolve()

        try:
            with path.open("rb") as source_file:
                signature = source_file.read(len(_OLE_COMPOUND_FILE_SIGNATURE))

            if signature == _OLE_COMPOUND_FILE_SIGNATURE:
                raise DocumentLoadError(
                    "Encrypted Word documents and legacy .doc files are not "
                    "supported; provide an unencrypted .docx file."
                )

            if not zipfile.is_zipfile(path):
                raise DocumentLoadError(
                    f"Invalid DOCX file or unsupported Word format: {path}"
                )

            document = Document(path)
        except DocumentLoadError:
            raise
        except Exception as exc:
            raise DocumentLoadError(
                f"Unable to read DOCX document: {path}"
            ) from exc

        source = str(path)
        section_path: dict[int, str] = {}
        section_blocks: list[str] = []
        loaded_documents: list[LoadedDocument] = []

        def flush_section() -> None:
            text = "\n".join(section_blocks).strip()
            if not text:
                section_blocks.clear()
                return

            loaded_documents.append(
                LoadedDocument(
                    text=text,
                    metadata={
                        "source": source,
                        "file_path": source,
                        "section": " > ".join(
                            section_path[level]
                            for level in sorted(section_path)
                        ),
                    },
                )
            )
            section_blocks.clear()

        for block in _iter_body_blocks(document):
            if isinstance(block, Paragraph):
                text = block.text.strip()
                if not text:
                    continue

                level = _heading_level(block)
                if level is not None:
                    flush_section()
                    section_path = {
                        current_level: heading
                        for current_level, heading in section_path.items()
                        if current_level < level
                    }
                    section_path[level] = text

                section_blocks.append(text)
                continue

            table_text = _render_table(block)
            if table_text:
                section_blocks.append(table_text)

        flush_section()
        return loaded_documents
