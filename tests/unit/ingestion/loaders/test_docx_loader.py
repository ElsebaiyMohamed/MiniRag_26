from pathlib import Path

import pytest

pytest.importorskip(
    "docx",
    reason="DOCX loader tests require the optional 'docx' extra",
)

from minirag.application.errors import DocumentLoadError
from minirag.ingestion.loaders.docx import DocxLoader

DOCX_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "docs"
    / "docx"
)


@pytest.fixture
def loader():
    return DocxLoader()


def test_preserves_paragraph_table_and_heading_order(loader):
    path = DOCX_FIXTURE_ROOT / "small" / "ordered_with_table.docx"

    documents = loader.load(path)

    assert len(documents) == 1
    assert documents[0].metadata["sections"] == [
        "Operations",
        "Operations > Controls",
        "Recovery",
    ]

    operations = controls = recovery = documents[0]
    assert operations.text.index("Operations") < operations.text.index(
        "Overview paragraph"
    )
    assert controls.text.index("First control item") < controls.text.index(
        "Second control item"
    )
    assert controls.text.index("Second control item") < controls.text.index(
        "Control | Owner"
    )
    assert controls.text.index("Control | Owner") < controls.text.index(
        "Access review | Security team"
    )
    assert controls.text.index("Access review | Security team") < controls.text.index(
        "Text after the table"
    )
    assert "Recovery instructions" in recovery.text

    for document in documents:
        assert document.metadata["source"] == str(path.resolve())
        assert document.metadata["file_path"] == str(path.resolve())


def test_preserves_arabic_rtl_text(loader):
    path = DOCX_FIXTURE_ROOT / "multilingual" / "arabic_rtl.docx"

    documents = loader.load(path)
    text = "\n".join(document.text for document in documents)

    assert "سياسة الوصول" in text
    assert "يجب مراجعة صلاحيات المستخدمين بشكل دوري" in text
    assert "يجب توثيق جميع التغييرات والموافقات" in text
    assert documents[0].metadata["section"] == "سياسة الوصول"


def test_empty_docx_returns_no_documents(loader):
    path = DOCX_FIXTURE_ROOT / "edge_cases" / "empty.docx"

    assert loader.load(path) == []


@pytest.mark.parametrize(
    "filename",
    ["password_protected.docx", "legacy_word_renamed.docx"],
)
def test_rejects_encrypted_and_legacy_word_documents(loader, filename):
    path = DOCX_FIXTURE_ROOT / "edge_cases" / filename

    with pytest.raises(
        DocumentLoadError,
        match=r"Encrypted Word documents and legacy \.doc files are not supported",
    ):
        loader.load(path)


def test_rejects_invalid_docx_package(loader):
    path = DOCX_FIXTURE_ROOT / "edge_cases" / "invalid_package.docx"

    with pytest.raises(DocumentLoadError, match="Invalid DOCX file"):
        loader.load(path)


def test_rejects_corrupt_zip_package(loader, tmp_path):
    path = tmp_path / "corrupt.docx"
    path.write_bytes(b"PK\x03\x04not-a-valid-zip-package")

    with pytest.raises(DocumentLoadError, match="Invalid DOCX file"):
        loader.load(path)


def test_native_dimensions_explicit_breaks_and_section_spans(tmp_path):
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.shared import Mm

    from minirag.ingestion.loaders.pagination import PageLayout

    path = tmp_path / "pages.docx"
    document = Document()
    document.sections[0].page_width = Mm(150)
    document.sections[0].page_height = Mm(200)
    document.add_heading("First", 1)
    run = document.add_paragraph("before").add_run()
    run.add_break(WD_BREAK.PAGE)
    run.add_text("after")
    document.add_heading("Second", 1)
    document.add_paragraph("ending")
    document.save(path)
    pages = DocxLoader(PageLayout(90, 100, 10, 2, 5)).load(path)
    assert len(pages) == 2
    assert pages[0].text.endswith("\f")
    assert "after" in pages[1].text
    assert pages[0].metadata["sections"] == ["First"]
    assert pages[1].metadata["sections"] == ["First", "Second"]
    assert all(p.metadata["page_size"]["width"] == pytest.approx(150, abs=0.02) for p in pages)
    assert all(p.metadata["page_size"]["origin"] == "native" for p in pages)
