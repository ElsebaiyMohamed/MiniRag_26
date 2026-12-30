"""Deterministic logical pages and a shared, JSON-safe metadata contract."""

import math
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from minirag.domain.ingestion.models import LoadedDocument


@dataclass(frozen=True)
class PageLayout:
    width_mm: float = 210
    height_mm: float = 297
    margin_mm: float = 20
    character_width_mm: float = 2.125
    line_height_mm: float = 5.14

    def __post_init__(self):
        values = (
            self.width_mm,
            self.height_mm,
            self.margin_mm,
            self.character_width_mm,
            self.line_height_mm,
        )
        if not all(math.isfinite(v) for v in values):
            raise ValueError("Page layout values must be finite")
        if self.margin_mm < 0 or min(self.character_width_mm, self.line_height_mm) <= 0:
            raise ValueError("Invalid page layout spacing")
        if self.width_mm <= 2 * self.margin_mm or self.height_mm <= 2 * self.margin_mm:
            raise ValueError("Page dimensions must exceed margins")

    @property
    def columns(self):
        return max(
            1, int((self.width_mm - 2 * self.margin_mm) / self.character_width_mm)
        )

    @property
    def lines(self):
        return max(
            1,
            math.floor(
                (self.height_mm - 2 * self.margin_mm) / self.line_height_mm + 1e-9
            ),
        )

    def metadata(self, origin="fallback"):
        return {
            "width": self.width_mm,
            "height": self.height_mm,
            "unit": "mm",
            "origin": origin,
        }


# Every loader emits these keys, even when the format cannot supply a value.
METADATA_DEFAULTS = dict.fromkeys(
    (
        "source",
        "file_path",
        "file_name",
        "file_size_bytes",
        "file_type",
        "created_at",
        "modified_at",
        "title",
        "author",
        "language",
        "subject",
        "creator",
        "producer",
        "keywords",
        "creationdate",
        "moddate",
        "total_pages",
        "total_lines",
        "total_characters",
        "total_rows",
        "total_sheets",
        "page",
        "page_start",
        "page_end",
        "page_size",
        "pagination",
        "line_count",
        "character_count",
        "char_start",
        "char_end",
        "section",
        "sheet",
        "sheet_index",
        "row_start",
        "row_end",
        "row_count",
        "chapter_index",
        "chapter_title",
        "book_title",
    )
)
METADATA_DEFAULTS.update(
    sections=[], columns=[], rows=[], content_spans=[], format_metadata={}
)


def text_pages(text: str, layout: PageLayout, metadata: dict | None = None):
    """Slice without rewriting text. Form feeds end a page and remain in its text."""
    start = column = line = 0
    columns, lines = layout.columns, layout.lines
    result = []
    for index, char in enumerate(text):
        column += 1
        if (
            char == "\n"
            or (char == "\r" and text[index : index + 2] != "\r\n")
            or column >= columns
            and (index + 1 == len(text) or text[index + 1] not in "\r\n")
        ):
            line += 1
            column = 0
        if char == "\f" or line >= lines:
            result.append(
                LoadedDocument(text[start : index + 1], deepcopy(metadata or {}))
            )
            start, column, line = index + 1, 0, 0
    if start < len(text) or not result:
        result.append(LoadedDocument(text[start:], deepcopy(metadata or {})))
    for doc in result:
        doc.metadata.setdefault("page_size", layout.metadata())
        doc.metadata.setdefault("pagination", "logical")
    return result


def paginate_spans(text: str, layout: PageLayout, spans: list[dict], metadata=None):
    """Carry exact half-open character ranges into each generated page."""
    pages = text_pages(text, layout, metadata)
    offset = 0
    first_span = 0
    for page in pages:
        end = offset + len(page.text)
        while first_span < len(spans) and spans[first_span]["end"] <= offset:
            first_span += 1
        last_span = first_span
        while last_span < len(spans) and spans[last_span]["start"] < end:
            last_span += 1
        page.metadata["content_spans"] = [
            {
                **deepcopy(span),
                "start": max(span["start"], offset) - offset,
                "end": min(span["end"], end) - offset,
            }
            for span in spans[first_span:last_span]
        ]
        sections = list(
            dict.fromkeys(
                span["section"]
                for span in page.metadata["content_spans"]
                if span.get("section")
            )
        )
        page.metadata["sections"] = sections
        page.metadata["section"] = sections[0] if len(sections) == 1 else None
        offset = end
    return pages


def finalize_pages(
    path: Path,
    pages: list[LoadedDocument],
    *,
    file_metadata=None,
    layout: PageLayout | None = None,
):
    """Attach independent file/page metadata and source offsets to each page."""
    layout = layout or PageLayout()
    stat = path.stat()
    created = getattr(stat, "st_birthtime", None)
    global_info = {
        "source": str(path.resolve()),
        "file_path": str(path.resolve()),
        "file_name": path.name,
        "file_size_bytes": stat.st_size,
        "file_type": path.suffix.lower().lstrip("."),
        "created_at": datetime.fromtimestamp(created, UTC).isoformat()
        if created
        else None,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        "total_pages": len(pages),
        "total_lines": len("".join(p.text for p in pages).splitlines()),
        "total_characters": sum(len(p.text) for p in pages),
        **(file_metadata or {}),
    }
    offset = 0
    for number, page in enumerate(pages):
        metadata = deepcopy(METADATA_DEFAULTS)
        extras = {k: v for k, v in page.metadata.items() if k not in metadata}
        metadata.update(
            {k: deepcopy(v) for k, v in page.metadata.items() if k in metadata}
        )
        metadata["format_metadata"].update(extras)
        metadata.update(deepcopy(global_info))
        metadata.update(
            page=number,
            page_start=number,
            page_end=number,
            line_count=len(page.text.splitlines()),
            character_count=len(page.text),
            char_start=offset,
            char_end=offset + len(page.text),
        )
        metadata["page_size"] = metadata["page_size"] or layout.metadata()
        metadata["pagination"] = metadata["pagination"] or "logical"
        page.metadata = metadata
        offset += len(page.text)
    return pages
