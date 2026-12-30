import logging

from minirag.domain.ingestion.models import LoadedDocument
from minirag.ingestion.loaders.base import DocumentLoader
from .csv import CsvLoader
from .markdown import MarkdownLoader
from minirag.domain.ingestion.pagination import PageLayout
from .registry import LoaderRegistry
from .txt import TxtLoader

logger = logging.getLogger(__name__)

try:
    from .pdf import PdfLoader
except ModuleNotFoundError as exc:
    if exc.name != "pymupdf":
        raise

    PdfLoader = None

    logger.info(
        "PDF format disabled: optional dependency 'pymupdf' "
        "is not installed."
    )

try:
    from .docx import DocxLoader
except ModuleNotFoundError as exc:
    if exc.name != "docx":
        raise

    DocxLoader = None

    logger.info(
        "DOCX format disabled: optional dependency 'python-docx' "
        "is not installed."
    )

try:
    from .xlsx import XlsxLoader
except ModuleNotFoundError as exc:
    if exc.name != "openpyxl":
        raise

    XlsxLoader = None

    logger.info(
        "XLSX format disabled: optional dependency 'openpyxl' "
        "is not installed."
    )

try:
    from .epub import EpubLoader
except ModuleNotFoundError as exc:
    _EPUB_DEPENDENCIES = {
        "ebooklib": "ebooklib",
        "bs4": "beautifulsoup4",
        "lxml": "lxml",
    }
    if exc.name not in _EPUB_DEPENDENCIES:
        raise

    EpubLoader = None
    _EPUB_DISABLED_REASON = (
        "Missing optional dependency: " + _EPUB_DEPENDENCIES[exc.name]
    )
    logger.info("EPUB format disabled: %s.", _EPUB_DISABLED_REASON)
else:
    _EPUB_DISABLED_REASON = "Missing optional dependency: EPUB dependencies"


def create_default_loader_registry(
    *,
    csv_rows_per_doc: int = 20,
    csv_max_rows: int = 100_000,
    xlsx_rows_per_doc: int = 20,
    xlsx_max_cells: int = 1_000_000,
    xlsx_skip_hidden_sheets: bool = True,
    epub_max_chars: int = 5_000_000,
    csv_rows_per_page: int | None = None,
    xlsx_rows_per_page: int | None = None,
    page_layout: PageLayout | None = None,
) -> LoaderRegistry:
    page_layout = page_layout or PageLayout()
    loader_registry = LoaderRegistry()
    loader_registry.register(TxtLoader(page_layout=page_layout))
    loader_registry.register(MarkdownLoader(page_layout=page_layout))
    loader_registry.register(
        CsvLoader(
            rows_per_doc=csv_rows_per_doc,
            max_rows=csv_max_rows,
            page_layout=page_layout,
            rows_per_page=csv_rows_per_page,
        )
    )
    if PdfLoader is not None:
        loader_registry.register(PdfLoader(page_layout=page_layout))
    else:
        loader_registry.mark_disabled(".pdf", "Missing optional dependency: pymupdf")

    if DocxLoader is not None:
        loader_registry.register(DocxLoader(page_layout=page_layout))
    else:
        loader_registry.mark_disabled(
            ".docx", "Missing optional dependency: python-docx"
        )

    if XlsxLoader is not None:
        loader_registry.register(
            XlsxLoader(
                rows_per_doc=xlsx_rows_per_doc,
                rows_per_page=xlsx_rows_per_page,
                max_cells=xlsx_max_cells,
                skip_hidden_sheets=xlsx_skip_hidden_sheets,
                page_layout=page_layout,
            )
        )
    else:
        loader_registry.mark_disabled(
            ".xlsx", "Missing optional dependency: openpyxl"
        )

    if EpubLoader is not None:
        loader_registry.register(EpubLoader(max_chars=epub_max_chars, page_layout=page_layout))
    else:
        loader_registry.mark_disabled(".epub", _EPUB_DISABLED_REASON)

    loader_registry.mark_disabled(
        ".xls", "Legacy XLS workbooks are not supported; convert to .xlsx."
    )
    loader_registry.mark_disabled(
        ".xlsm", "Macro-enabled workbooks are not supported; save as .xlsx."
    )

    return loader_registry


__all__ = [
    "CsvLoader",
    "DocumentLoader",
    "LoadedDocument",
    "LoaderRegistry",
    "MarkdownLoader",
    "TxtLoader",
    "create_default_loader_registry",
]

if PdfLoader is not None:
    __all__.append("PdfLoader")
if DocxLoader is not None:
    __all__.append("DocxLoader")
if XlsxLoader is not None:
    __all__.append("XlsxLoader")
if EpubLoader is not None:
    __all__.append("EpubLoader")
