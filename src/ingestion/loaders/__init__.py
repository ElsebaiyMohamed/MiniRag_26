import logging

from .base import DocumentLoader, LoadedDocument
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


def create_default_loader_registry() -> LoaderRegistry:
    registry = LoaderRegistry()
    registry.register(TxtLoader())
    registry.register(MarkdownLoader())

    if PdfLoader is not None:
        registry.register(PdfLoader())
    else:
        registry.mark_disabled(".pdf", "Missing optional dependency: pymupdf")

    return registry


__all__ = [
    "DocumentLoader",
    "LoadedDocument",
    "LoaderRegistry",
    "TxtLoader",
    "MarkdownLoader",
    "create_default_loader_registry",
]

if PdfLoader is not None:
    __all__.append("PdfLoader")