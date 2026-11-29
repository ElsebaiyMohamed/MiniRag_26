from pathlib import Path

import pytest

pymupdf = pytest.importorskip(
    "pymupdf",
    reason="PDF loader tests require the optional 'pdf' extra",
)

from ingestion.exceptions import UnsupportedFile
from ingestion.loaders.pdf import PdfLoader

PDF_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "docs"
    / "pdf"
)

PDF_INVALID_FIXTURES = [
    (
        PDF_FIXTURE_ROOT / "edge_cases" / "corrupted.pdf",
        "Corrupted PDF contains no recoverable pages",
    ),
    (
        PDF_FIXTURE_ROOT / "edge_cases" / "encrypted_password_fixture.pdf",
        "Encrypted PDF",
    ),
]

PDF_INVALID_PATHS = {
    path.resolve()
    for path, _ in PDF_INVALID_FIXTURES
}

PDF_VALID_FIXTURES = sorted(
    path
    for path in PDF_FIXTURE_ROOT.rglob("*.pdf")
    if path.resolve() not in PDF_INVALID_PATHS
)


@pytest.mark.parametrize(
    "fixture_path",
    PDF_VALID_FIXTURES,
    ids=lambda path: path.relative_to(PDF_FIXTURE_ROOT).as_posix(),
)
def test_loads_every_valid_pdf_fixture(fixture_path: Path):
    documents = PdfLoader().load(fixture_path)

    assert documents

    expected_total_pages = len(documents)
    resolved_path = str(fixture_path.resolve())

    for page_number, document in enumerate(documents):
        assert isinstance(document.text, str)
        assert document.metadata["page"] == page_number
        assert document.metadata["total_pages"] == expected_total_pages
        assert document.metadata["source"] == resolved_path
        assert document.metadata["file_path"] == resolved_path


@pytest.mark.parametrize(
    ("fixture_path", "expected_error"),
    PDF_INVALID_FIXTURES,
    ids=lambda value: (
        value.relative_to(PDF_FIXTURE_ROOT).as_posix()
        if isinstance(value, Path)
        else value
    ),
)
def test_rejects_invalid_pdf_fixtures(
    fixture_path: Path,
    expected_error: str,
):
    with pytest.raises(UnsupportedFile, match=expected_error):
        PdfLoader().load(fixture_path)


def test_multipage_pdf_extracts_expected_text():
    path = (
        PDF_FIXTURE_ROOT
        / "multipage"
        / "multipage_extractable_text.pdf"
    )

    documents = PdfLoader().load(path)

    assert len(documents) == 8
    assert "PDF-MULTI-001" in documents[0].text


def test_image_only_pdf_returns_empty_text_without_ocr():
    path = (
        PDF_FIXTURE_ROOT
        / "edge_cases"
        / "image_only_no_ocr.pdf"
    )

    documents = PdfLoader().load(path)

    assert documents
    assert all(document.text == "" for document in documents)
