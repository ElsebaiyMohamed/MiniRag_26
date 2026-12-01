import logging

from .base import DocumentLoader, LoadedDocument
from .csv import CsvLoader
from .markdown import MarkdownLoader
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


def create_default_loader_registry(
    *,
    csv_rows_per_doc: int = 20,
    csv_max_rows: int = 100_000,
) -> LoaderRegistry:
    loader_registry = LoaderRegistry()
    loader_registry.register(TxtLoader())
    loader_registry.register(MarkdownLoader())
    loader_registry.register(
        CsvLoader(
            rows_per_doc=csv_rows_per_doc,
            max_rows=csv_max_rows,
        )
    )
    if PdfLoader is not None:
        loader_registry.register(PdfLoader())
    else:
        loader_registry.mark_disabled(".pdf", "Missing optional dependency: pymupdf")

    if DocxLoader is not None:
        loader_registry.register(DocxLoader())
    else:
        loader_registry.mark_disabled(
            ".docx", "Missing optional dependency: python-docx"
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
