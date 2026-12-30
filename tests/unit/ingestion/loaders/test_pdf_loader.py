from pathlib import Path

import pytest

pymupdf = pytest.importorskip(
    "pymupdf",
    reason="PDF loader tests require the optional 'pdf' extra",
)

from minirag.ingestion.exceptions import UnsupportedFile
from minirag.ingestion.loaders.pdf import PdfLoader, _normalize_pdf_date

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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "D:20261116051340+05'30'",
            "2026-11-16T05:13:40+05:30",
        ),
        (
            "D:20261116051340-08'00'",
            "2026-11-16T05:13:40-08:00",
        ),
        (
            "D:20261116051340",
            "2026-11-16T05:13:40+00:00",
        ),
        ("not-a-pdf-date", "not-a-pdf-date"),
        ("D:invalid", "D:invalid"),
    ],
)
def test_normalizes_pdf_metadata_dates(value: str, expected: str):
    assert _normalize_pdf_date(value) == expected


def test_exposes_normalized_creation_and_modification_dates(tmp_path: Path):
    path = tmp_path / "metadata_dates.pdf"
    document = pymupdf.open()
    document.new_page()
    document.set_metadata(
        {
            "creationDate": "D:20261116051340+05'30'",
            "modDate": "D:20261117091500-04'00'",
        }
    )
    document.save(path)
    document.close()

    loaded = PdfLoader().load(path)

    assert len(loaded) == 1
    assert loaded[0].metadata["creationdate"] == (
        "2026-11-16T05:13:40+05:30"
    )
    assert loaded[0].metadata["moddate"] == "2026-11-17T09:15:00-04:00"


def test_native_sizes_and_empty_pages_override_fallback(tmp_path):
    from minirag.ingestion.loaders.pagination import PageLayout

    path = tmp_path / "sizes.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=300, height=400)
        page.insert_text((20, 30), "First page")
        pdf.new_page(width=500, height=600)
        pdf.save(path)
    pages = PdfLoader(PageLayout(50, 60, 0, 1, 1)).load(path)
    assert len(pages) == 2
    assert pages[0].metadata["page_size"]["width"] == pytest.approx(300 * 25.4 / 72)
    assert pages[1].metadata["page_size"]["height"] == pytest.approx(600 * 25.4 / 72)
    assert all(p.metadata["pagination"] == "native" for p in pages)
    assert pages[1].text == ""
    assert pages[0].text.endswith("\n")
