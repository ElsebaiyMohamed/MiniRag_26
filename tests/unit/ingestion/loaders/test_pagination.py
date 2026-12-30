import json
from pathlib import Path

import pytest

from minirag.ingestion.loaders import create_default_loader_registry
from minirag.ingestion.loaders.csv import CsvLoader
from minirag.ingestion.loaders.markdown import MarkdownLoader
from minirag.ingestion.loaders.pagination import (
    METADATA_DEFAULTS,
    PageLayout,
    finalize_pages,
    paginate_spans,
    text_pages,
)
from minirag.ingestion.loaders.txt import TxtLoader


@pytest.mark.parametrize(
    "text", ["", "abcde", "abcdef", "abcde\nZ", "a\r\nb\r\n", "أبجد\t\fآخر", " \n\n "]
)
def test_pagination_preserves_every_character(text):
    layout = PageLayout(5, 1, 0, 1, 1)
    pages = text_pages(text, layout)
    assert "".join(page.text for page in pages) == text
    assert pages
    assert all(page.metadata["pagination"] == "logical" for page in pages)


def test_grid_and_form_feed_boundaries_are_deterministic():
    layout = PageLayout(5, 2, 0, 1, 1)
    assert [p.text for p in text_pages("1234567890X", layout)] == ["1234567890", "X"]
    assert [p.text for p in text_pages("12345\n67890\nX", layout)] == [
        "12345\n67890\n",
        "X",
    ]
    assert [p.text for p in text_pages("ab\fcd\fef", layout)] == ["ab\f", "cd\f", "ef"]
    assert PageLayout().columns == 80
    assert PageLayout().lines == 50


@pytest.mark.parametrize(
    "kwargs",
    [
        {"width_mm": float("nan")},
        {"line_height_mm": 0},
        {"margin_mm": -1},
        {"width_mm": 40},
        {"height_mm": float("inf")},
    ],
)
def test_invalid_layout_is_rejected(kwargs):
    with pytest.raises(ValueError):
        PageLayout(**kwargs)


def test_global_facts_and_independent_metadata(tmp_path):
    path = tmp_path / "text.txt"
    path.write_text("abcdefghij", encoding="utf-8")
    pages = TxtLoader(PageLayout(5, 1, 0, 1, 1)).load(path)
    assert [page.text for page in pages] == ["abcde", "fghij"]
    for number, page in enumerate(pages):
        metadata = page.metadata
        assert set(metadata) == set(METADATA_DEFAULTS)
        assert metadata["file_name"] == path.name
        assert metadata["file_size_bytes"] == 10
        assert metadata["total_pages"] == 2
        assert metadata["total_lines"] == 1
        assert metadata["total_characters"] == 10
        assert metadata["page"] == number
        assert metadata["char_start"] == number * 5
        assert metadata["char_end"] == (number + 1) * 5
        assert metadata["row_start"] is None
        json.dumps(metadata, allow_nan=False)
    pages[0].metadata["columns"].append("changed")
    pages[0].metadata["page_size"]["width"] = 999
    assert pages[1].metadata["columns"] == []
    assert pages[1].metadata["page_size"]["width"] == 5


def test_section_spans_are_clipped_to_the_actual_page():
    pages = paginate_spans(
        "abcdefghij",
        PageLayout(5, 1, 0, 1, 1),
        [
            {"start": 0, "end": 3, "section": "First"},
            {"start": 3, "end": 10, "section": "Second"},
        ],
    )
    assert pages[0].metadata["sections"] == ["First", "Second"]
    assert pages[0].metadata["section"] is None
    assert pages[1].metadata["section"] == "Second"
    assert pages[1].metadata["content_spans"] == [
        {"start": 0, "end": 5, "section": "Second"}
    ]


def test_markdown_headings_and_code_fences(tmp_path):
    path = tmp_path / "sections.md"
    path.write_text(
        "# One\nbody\n```\n# Not a heading\n```\n## Two\nlast", encoding="utf-8"
    )
    pages = MarkdownLoader().load(path)
    assert pages[0].metadata["sections"] == ["One", "One > Two"]


def test_csv_page_limit_overrides_legacy_grouping_and_preserves_rows(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text(
        'name,value\nA,1\nB,"two\nlines"\nC,3\n', encoding="utf-8", newline=""
    )
    pages = CsvLoader(rows_per_doc=1, rows_per_page=2).load(path)
    assert [p.metadata["row_count"] for p in pages] == [2, 1]
    assert pages[0].metadata["rows"] == [["A", "1"], ["B", "two\nlines"]]
    assert all(p.metadata["total_rows"] == 3 for p in pages)
    span = pages[0].metadata["content_spans"][1]
    assert span["row"] == 2
    assert "value: two\nlines" in pages[0].text[span["start"] : span["end"]]


def test_registry_passes_layout_and_page_limits(tmp_path):
    registry = create_default_loader_registry(
        page_layout=PageLayout(5, 1, 0, 1, 1), csv_rows_per_page=1
    )
    path = tmp_path / "text.txt"
    path.write_text("123456", encoding="utf-8")
    assert len(registry.for_path(path).load(path)) == 2
    assert registry.for_path(Path("x.csv")).rows_per_page == 1


def test_unrecognized_native_metadata_is_preserved_without_changing_schema(tmp_path):
    path = tmp_path / "text.txt"
    path.write_text("text", encoding="utf-8")
    pages = text_pages("text", PageLayout(), {"custom_native_field": "value"})
    result = finalize_pages(path, pages)
    assert set(result[0].metadata) == set(METADATA_DEFAULTS)
    assert result[0].metadata["format_metadata"]["custom_native_field"] == "value"


@pytest.mark.parametrize(
    "relative",
    [
        "txt/small/english_utf8.txt",
        "markdown/small/basic_document.md",
        "pdf/small/single_page_report.pdf",
        "docx/small/ordered_with_table.docx",
        "epub/small/alice_public_domain.epub",
    ],
)
def test_common_metadata_contract_across_formats(relative):
    path = Path(__file__).resolve().parents[3] / "fixtures/docs" / relative
    registry = create_default_loader_registry()
    if path.suffix not in registry.supported_extensions():
        pytest.skip("Optional format dependency is not installed")
    pages = registry.for_path(path).load(path)
    assert pages
    for page in pages:
        assert set(page.metadata) == set(METADATA_DEFAULTS)
        assert page.metadata["file_size_bytes"] == path.stat().st_size
        assert page.metadata["total_pages"] == len(pages)
        assert page.metadata["char_end"] - page.metadata["char_start"] == len(page.text)
        json.dumps(page.metadata, allow_nan=False)
