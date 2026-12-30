import re
import zipfile
from collections.abc import Iterator
from pathlib import Path

from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from minirag.application.errors import DocumentLoadError

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
    paginate_spans,
)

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

    def __init__(self, page_layout: PageLayout | None = None):
        self.page_layout = page_layout or PageLayout()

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
            raise DocumentLoadError(f"Unable to read DOCX document: {path}") from exc

        section_path: dict[int, str] = {}
        pages: list[LoadedDocument] = []
        sections = list(document.sections)
        section_index = 0
        parts: list[str] = []
        spans: list[dict] = []
        offset = 0

        def flush_section() -> None:
            nonlocal offset
            section = sections[min(section_index, len(sections) - 1)]
            fallback = self.page_layout
            width = section.page_width.mm if section.page_width else fallback.width_mm
            height = (
                section.page_height.mm if section.page_height else fallback.height_mm
            )
            layout = PageLayout(
                width,
                height,
                min(fallback.margin_mm, width / 4, height / 4),
                fallback.character_width_mm,
                fallback.line_height_mm,
            )
            origin = (
                "native" if section.page_width and section.page_height else "fallback"
            )
            if parts:
                pages.extend(
                    paginate_spans(
                        "".join(parts),
                        layout,
                        spans,
                        {
                            "page_size": layout.metadata(origin),
                            "format_metadata": {
                                "section_index": section_index,
                                "margins_mm": {
                                    name: getattr(section, name).mm
                                    if getattr(section, name) is not None
                                    else None
                                    for name in (
                                        "top_margin",
                                        "bottom_margin",
                                        "left_margin",
                                        "right_margin",
                                    )
                                },
                            },
                        },
                    )
                )
            parts.clear()
            spans.clear()
            offset = 0

        for block in _iter_body_blocks(document):
            if isinstance(block, Paragraph):
                level = _heading_level(block)
                if level is not None:
                    section_path = {
                        current_level: heading
                        for current_level, heading in section_path.items()
                        if current_level < level
                    }
                    section_path[level] = block.text.strip()
                # Paragraph.text omits page breaks; retain them from the run XML.
                pieces = []
                if block.paragraph_format.page_break_before and (parts or pages):
                    pieces.append("\f")
                for node in block._p.iter():
                    tag = node.tag.rsplit("}", 1)[-1]
                    if tag == "t":
                        pieces.append(node.text or "")
                    elif tag == "tab":
                        pieces.append("\t")
                    elif tag == "br":
                        kind = node.get(
                            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type"
                        )
                        pieces.append("\f" if kind == "page" else "\n")
                    elif tag == "cr":
                        pieces.append("\n")
                text = "".join(pieces)
                has_section_break = (
                    block._p.pPr is not None and block._p.pPr.sectPr is not None
                )
            else:
                text = _render_table(block)
                has_section_break = False
            if text or parts:
                text += "\n"
                heading = (
                    " > ".join(section_path[key] for key in sorted(section_path))
                    or None
                )
                spans.append(
                    {"start": offset, "end": offset + len(text), "section": heading}
                )
                parts.append(text)
                offset += len(text)
            if has_section_break:
                flush_section()
                section_index += 1

        flush_section()
        props = document.core_properties
        return finalize_pages(
            path,
            pages,
            layout=self.page_layout,
            file_metadata={
                "title": props.title or None,
                "author": props.author or None,
                "subject": props.subject or None,
                "keywords": props.keywords or None,
                "language": props.language or None,
                "creationdate": props.created.isoformat() if props.created else None,
                "moddate": props.modified.isoformat() if props.modified else None,
            },
        )
