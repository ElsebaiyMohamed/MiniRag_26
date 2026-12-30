import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip(
    "ebooklib",
    reason="EPUB loader tests require the optional 'epub' extra",
)
pytest.importorskip(
    "bs4",
    reason="EPUB loader tests require the optional 'epub' extra",
)
pytest.importorskip(
    "lxml",
    reason="EPUB loader tests require the optional 'epub' extra",
)

from ebooklib import ITEM_DOCUMENT

from minirag.application.errors import DocumentLoadError
from minirag.ingestion.loaders.epub import EpubLoader, epub

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "docs" / "epub"


def test_loads_chapters_in_spine_order_with_toc_and_book_metadata():
    path = FIXTURES / "small" / "alice_public_domain.epub"

    documents = EpubLoader().load(path)

    assert len(documents) == 2
    assert [document.metadata["chapter_index"] for document in documents] == [0, 1]
    assert [document.metadata["chapter_title"] for document in documents] == [
        "Down the Rabbit-Hole",
        "The Pool of Tears",
    ]
    expected = {
        "source": str(path.resolve()),
        "chapter_index": 0,
        "chapter_title": "Down the Rabbit-Hole",
        "book_title": "Alice's Adventures in Wonderland (Fixture Edition)",
        "language": "en",
    }
    assert {key: documents[0].metadata[key] for key in expected} == expected
    assert "Alice was beginning" in documents[0].text
    assert "Curiouser and curiouser" in documents[1].text


def test_removes_scripts_styles_navigation_and_html_markup():
    path = FIXTURES / "small" / "alice_public_domain.epub"

    documents = EpubLoader().load(path)
    combined_text = "\n".join(document.text for document in documents)

    assert "doNotIndex" not in combined_text
    assert "Navigation must be removed" not in combined_text
    assert "hidden" not in combined_text
    assert "<" not in combined_text
    assert ">" not in combined_text
    assert "\n\n" in documents[0].text


def test_preserves_arabic_rtl_text_and_language_metadata():
    path = FIXTURES / "multilingual" / "arabic_rtl.epub"

    documents = EpubLoader().load(path)

    assert len(documents) == 1
    assert documents[0].metadata["language"] == "ar"
    assert documents[0].metadata["chapter_title"] == "الفصل الأول: بداية الرحلة"
    assert "كانت اللغة العربية جزءًا أساسيًا" in documents[0].text
    assert "يجب الحفاظ على ترتيب الحروف" in documents[0].text


def test_image_only_chapter_returns_an_empty_text_document():
    path = FIXTURES / "edge_cases" / "image_only.epub"

    documents = EpubLoader().load(path)

    assert len(documents) == 1
    assert documents[0].text == ""
    assert documents[0].metadata["chapter_index"] == 0
    assert documents[0].metadata["book_title"] == "Image-only fixture"


def test_rejects_epub_with_encryption_xml():
    path = FIXTURES / "edge_cases" / "encrypted.epub"

    with pytest.raises(DocumentLoadError, match="DRM-protected EPUB"):
        EpubLoader().load(path)


def test_enforces_total_extracted_character_limit():
    path = FIXTURES / "small" / "alice_public_domain.epub"

    with pytest.raises(
        DocumentLoadError,
        match="extracted text exceeds the configured maximum of 150 characters",
    ):
        EpubLoader(max_chars=150).load(path)


def test_enforces_decompressed_content_limit_before_html_parsing():
    path = FIXTURES / "small" / "alice_public_domain.epub"

    with pytest.raises(
        DocumentLoadError,
        match="decompressed content exceeds the configured safety limit",
    ):
        EpubLoader(max_chars=1).load(path)


def test_uses_first_heading_when_toc_has_no_chapter_title(
    monkeypatch, tmp_path: Path
):
    path = tmp_path / "heading-fallback.epub"

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr(
            "META-INF/container.xml",
            (
                '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                '<rootfiles><rootfile full-path="OEBPS/content.opf"/>'
                '</rootfiles></container>'
            ),
        )
        archive.writestr(
            "OEBPS/chapter.xhtml",
            '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
            '<h2>Heading-derived title</h2><p>Chapter body text.</p>'
            '</body></html>',
        )

    item = SimpleNamespace(
        get_type=lambda: ITEM_DOCUMENT,
        get_name=lambda: "OEBPS/chapter.xhtml",
    )
    book = SimpleNamespace(
        toc=[],
        spine=[("chapter", "yes")],
        get_item_with_id=lambda _item_id: item,
        get_items=list,
        get_metadata=lambda _namespace, name: {
            "title": [("Fixture title", {})],
            "language": [("en", {})],
        }.get(name, []),
    )
    monkeypatch.setattr(epub, "read_epub", lambda *_args, **_kwargs: book)

    documents = EpubLoader().load(path)

    assert len(documents) == 1
    assert documents[0].metadata["chapter_title"] == "Heading-derived title"


def test_reflowable_chapters_paginate_without_losing_extracted_text():
    from minirag.domain.ingestion.pagination import PageLayout

    path = FIXTURES / "small" / "alice_public_domain.epub"
    original = EpubLoader().load(path)
    pages = EpubLoader(page_layout=PageLayout(10, 2, 0, 1, 1)).load(path)
    assert len(pages) > len(original)
    assert "".join(p.text for p in pages) == "".join(p.text for p in original)
    assert [p.metadata["page"] for p in pages] == list(range(len(pages)))
    assert all(p.metadata["total_pages"] == len(pages) for p in pages)


def test_fixed_layout_viewport_is_preserved(tmp_path):
    from ebooklib import epub as epub_library

    from minirag.domain.ingestion.pagination import PageLayout

    path = tmp_path / "fixed.epub"
    book = epub_library.EpubBook()
    book.set_identifier("fixed-test")
    book.set_title("Fixed book")
    book.set_language("en")
    chapter = epub_library.EpubHtml(title="Page", file_name="page.xhtml")
    chapter.content = '<html><head><meta name="viewport" content="width=600,height=800"/></head><body><p>Native page</p></body></html>'
    # Ebooklib rebuilds the head on serialization; add viewport through its API.
    chapter.add_meta(name="viewport", content="width=600,height=800")
    book.add_item(chapter)
    book.add_item(epub_library.EpubNcx())
    book.add_item(epub_library.EpubNav())
    book.spine = [chapter]
    epub_library.write_epub(str(path), book)
    pages = EpubLoader(page_layout=PageLayout(2, 2, 0, 1, 1)).load(path)
    assert len(pages) == 1
    assert pages[0].metadata["page_size"] == {
        "width": 600, "height": 800, "unit": "px", "origin": "native",
    }


def test_epub_page_break_survives_html_extraction():
    from minirag.domain.ingestion.pagination import (
        PageLayout,
        text_pages,
    )
    from minirag.ingestion.loaders.epub import _extract_html

    text, _ = _extract_html(b'<html><body><p>Before</p><span epub:type="pagebreak"/><p>After</p></body></html>')
    pages = text_pages(text, PageLayout())
    assert len(pages) == 2
    assert "Before" in pages[0].text
    assert "After" in pages[1].text


def test_epub_loader_emits_no_xml_parsed_as_html_warning():
    import warnings

    from bs4 import XMLParsedAsHTMLWarning

    fixtures = (
        FIXTURES / "small" / "alice_public_domain.epub",
        FIXTURES / "multilingual" / "arabic_rtl.epub",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", XMLParsedAsHTMLWarning)
        for fixture in fixtures:
            EpubLoader().load(fixture)

    assert not [w for w in caught if issubclass(w.category, XMLParsedAsHTMLWarning)]
