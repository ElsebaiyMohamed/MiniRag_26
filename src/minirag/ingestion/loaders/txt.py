from pathlib import Path

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
    text_pages,
)


class TxtLoader:
    extensions = (".txt",)
    mime_types = ("text/plain",)

    def __init__(self, page_layout: PageLayout | None = None):
        self.page_layout = page_layout or PageLayout()

    def load(self, path: Path) -> list[LoadedDocument]:
        text = path.read_text(encoding="utf-8")
        layout = self.page_layout
        pages = text_pages(text, layout, {"page_size": layout.metadata()})
        return finalize_pages(path, pages, layout=layout)
