import math
import posixpath
import re
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import lxml  # noqa: F401 - required explicitly as BeautifulSoup's parser backend
from bs4 import BeautifulSoup
from ebooklib import ITEM_DOCUMENT, ITEM_NAVIGATION, epub

from minirag.application.errors import DocumentLoadError

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
    text_pages,
)

_CONTAINER_PATH = "META-INF/container.xml"
_ENCRYPTION_PATH = "META-INF/encryption.xml"
_BLOCK_TAGS = (
    "address",
    "article",
    "blockquote",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tr",
    "ul",
)
_BYTES_PER_CHAR_DECOMPRESSION_BUDGET = 16
_READ_CHUNK_SIZE = 64 * 1024


def _first_metadata_value(book, name: str) -> str | None:
    values = book.get_metadata("DC", name)
    if not values:
        return None

    value = values[0][0]
    return str(value).strip() or None


def _opf_directory(archive: zipfile.ZipFile) -> str:
    try:
        container = ElementTree.fromstring(archive.read(_CONTAINER_PATH))
    except (KeyError, ElementTree.ParseError) as exc:
        raise DocumentLoadError(
            "Invalid EPUB package: missing or invalid container.xml"
        ) from exc

    rootfile = next(
        (
            element
            for element in container.iter()
            if element.tag.rsplit("}", 1)[-1] == "rootfile"
        ),
        None,
    )
    package_path = rootfile.get("full-path") if rootfile is not None else None
    if not package_path:
        raise DocumentLoadError(
            "Invalid EPUB package: container.xml has no package path"
        )

    return posixpath.dirname(package_path)


def _archive_path(href: str, opf_directory: str) -> str:
    href_path = unquote(urlsplit(href).path)
    return posixpath.normpath(posixpath.join(opf_directory, href_path))


def _toc_titles(entries, opf_directory: str) -> dict[str, str]:
    titles: dict[str, str] = {}

    def visit(entry) -> None:
        if isinstance(entry, (list, tuple)):
            for child in entry:
                visit(child)
            return

        href = getattr(entry, "href", None)
        title = getattr(entry, "title", None)
        if href and title:
            titles.setdefault(
                _archive_path(str(href), opf_directory),
                str(title).strip(),
            )

        for child in getattr(entry, "subitems", ()) or ():
            visit(child)

    visit(entries)
    return titles


def _resolve_item_path(archive: zipfile.ZipFile, item, opf_directory: str) -> str:
    item_name = unquote(urlsplit(item.get_name()).path)
    candidates = (
        posixpath.normpath(item_name),
        posixpath.normpath(posixpath.join(opf_directory, item_name)),
    )
    for candidate in candidates:
        try:
            archive.getinfo(candidate)
        except KeyError:
            continue
        return candidate
    return candidates[-1]


def _validate_archive_uncompressed_size(
    archive: zipfile.ZipFile,
    max_decompressed_bytes: int,
) -> None:
    declared_size = sum(info.file_size for info in archive.infolist())
    if declared_size > max_decompressed_bytes:
        raise DocumentLoadError(
            "EPUB decompressed content exceeds the configured safety limit."
        )


def _parse_markup(content: bytes) -> BeautifulSoup:
    """Use the XML parser for XML/XHTML documents to avoid HTML-parser warnings."""
    parser = "xml" if content.lstrip().startswith(b"<?xml") else "lxml"
    return BeautifulSoup(content, parser)


def _nav_toc_titles(
    archive: zipfile.ZipFile,
    book,
    opf_directory: str,
    max_decompressed_bytes: int,
) -> tuple[dict[str, str], int]:
    titles: dict[str, str] = {}
    decompressed_bytes = 0

    for item in book.get_items():
        if item.get_type() != ITEM_NAVIGATION:
            continue

        item_path = _resolve_item_path(archive, item, opf_directory)
        content = _read_chapter(
            archive,
            item_path,
            max_decompressed_bytes - decompressed_bytes,
        )
        decompressed_bytes += len(content)
        soup = _parse_markup(content)
        for nav in soup.find_all("nav"):
            nav_type = nav.get("epub:type") or nav.get("type") or ""
            if "toc" not in str(nav_type).split():
                continue
            for link in nav.find_all("a", href=True):
                title = link.get_text(" ", strip=True)
                if title:
                    titles.setdefault(
                        _archive_path(link["href"], opf_directory),
                        title,
                    )

    return titles, decompressed_bytes


def _read_chapter(
    archive: zipfile.ZipFile,
    archive_path: str,
    remaining_bytes: int,
) -> bytes:
    try:
        info = archive.getinfo(archive_path)
    except KeyError as exc:
        raise DocumentLoadError(
            f"Invalid EPUB package: spine resource is missing ({archive_path})"
        ) from exc

    if info.file_size > remaining_bytes:
        raise DocumentLoadError(
            "EPUB decompressed content exceeds the configured safety limit."
        )

    content = bytearray()
    try:
        with archive.open(info, "r") as chapter_file:
            while True:
                chunk = chapter_file.read(
                    min(_READ_CHUNK_SIZE, remaining_bytes - len(content) + 1)
                )
                if not chunk:
                    break
                content.extend(chunk)
                if len(content) > remaining_bytes:
                    raise DocumentLoadError(
                        "EPUB decompressed content exceeds the configured safety limit."
                    )
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise DocumentLoadError(
            f"Unable to decompress EPUB chapter: {archive_path}"
        ) from exc

    return bytes(content)


def _extract_html(content: bytes) -> tuple[str, str | None]:
    try:
        soup = _parse_markup(content)
    except Exception as exc:
        raise DocumentLoadError("Unable to parse EPUB chapter XHTML.") from exc

    for element in soup.find_all(attrs={"epub:type": "pagebreak"}):
        element.insert_before("\f")
    for element in soup.find_all(("script", "style", "nav", "head")):
        element.decompose()

    heading = soup.find(["h1", "h2", "h3", "h4", "h5", "h6"])
    heading_text = heading.get_text(" ", strip=True) if heading else None

    for element in soup.find_all("br"):
        element.replace_with("\n")
    for element in soup.find_all(_BLOCK_TAGS):
        element.insert_before("\n")
        element.insert_after("\n")

    lines = []
    for line in soup.get_text().replace("\r", "").split("\n"):
        normalized = re.sub(r"[^\S\f]+", " ", line).strip(" \t\r")
        if normalized:
            lines.append(normalized)
        elif lines and lines[-1] != "":
            lines.append("")

    text = "\n".join(lines).strip(" \t\r\n")
    return text, heading_text or None


class EpubLoader:
    extensions = (".epub",)
    mime_types = ("application/epub+zip",)

    def __init__(
        self, max_chars: int = 5_000_000, page_layout: PageLayout | None = None
    ):
        if max_chars < 1:
            raise ValueError("max_chars must be greater than zero")

        self.max_chars = max_chars
        self.page_layout = page_layout or PageLayout()
        self.max_decompressed_bytes = max_chars * _BYTES_PER_CHAR_DECOMPRESSION_BUDGET

    def load(self, path: Path) -> list[LoadedDocument]:
        path = path.resolve()

        try:
            if not zipfile.is_zipfile(path):
                raise DocumentLoadError(f"Invalid EPUB file: {path}")

            with zipfile.ZipFile(path, "r") as archive:
                names = set(archive.namelist())
                if _ENCRYPTION_PATH in names:
                    raise DocumentLoadError(
                        f"DRM-protected EPUB files are not supported: {path}"
                    )

                _validate_archive_uncompressed_size(
                    archive,
                    self.max_decompressed_bytes,
                )
                opf_directory = _opf_directory(archive)
                book = epub.read_epub(str(path))
                toc_titles = _toc_titles(book.toc, opf_directory)
                nav_titles, total_decompressed_bytes = _nav_toc_titles(
                    archive,
                    book,
                    opf_directory,
                    self.max_decompressed_bytes,
                )
                toc_titles.update(nav_titles)

                title = _first_metadata_value(book, "title")
                language = _first_metadata_value(book, "language")
                source = str(path)
                total_chars = 0
                documents = []
                chapter_index = 0

                for item_id, _linear in book.spine:
                    item = book.get_item_with_id(item_id)
                    if item is None or item.get_type() != ITEM_DOCUMENT:
                        continue

                    current_chapter_index = chapter_index
                    chapter_index += 1
                    item_path = _resolve_item_path(archive, item, opf_directory)
                    remaining_bytes = (
                        self.max_decompressed_bytes - total_decompressed_bytes
                    )
                    content = _read_chapter(
                        archive,
                        item_path,
                        remaining_bytes,
                    )
                    total_decompressed_bytes += len(content)

                    text, heading_title = _extract_html(content)
                    # Neutralize CDATA terminator to prevent prompt-wrapper breakout
                    # when this untrusted content is embedded downstream.
                    text = text.replace("]]>", "]]&gt;")
                    total_chars += len(text)
                    if total_chars > self.max_chars:
                        raise DocumentLoadError(
                            "EPUB extracted text exceeds the configured maximum "
                            f"of {self.max_chars} characters."
                        )

                    metadata = {
                        "source": source,
                        "chapter_index": current_chapter_index,
                        "chapter_title": toc_titles.get(item_path) or heading_title,
                        "book_title": title,
                        "language": language,
                    }
                    soup = _parse_markup(content)
                    viewport = soup.find("meta", attrs={"name": "viewport"})
                    size = dict(
                        re.findall(
                            r"(width|height)\s*=\s*([0-9]+(?:\.[0-9]+)?)(?=\s*[,;]|\s*$)",
                            viewport.get("content", "") if viewport else "",
                        )
                    )
                    if set(size) == {"width", "height"} and all(
                        math.isfinite(float(v)) and float(v) > 0 for v in size.values()
                    ):
                        metadata.update(
                            pagination="native",
                            page_size={
                                "width": float(size["width"]),
                                "height": float(size["height"]),
                                "unit": "px",
                                "origin": "native",
                            },
                        )
                        documents.append(LoadedDocument(text, metadata))
                    else:
                        documents.extend(text_pages(text, self.page_layout, metadata))

                return finalize_pages(
                    path,
                    documents,
                    layout=self.page_layout,
                    file_metadata={
                        "title": title,
                        "book_title": title,
                        "language": language,
                        "author": _first_metadata_value(book, "creator"),
                    },
                )
        except DocumentLoadError:
            raise
        except Exception as exc:
            raise DocumentLoadError(f"Unable to read EPUB document: {path}") from exc
