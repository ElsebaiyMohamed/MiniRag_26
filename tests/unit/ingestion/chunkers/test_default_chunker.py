from copy import deepcopy
from itertools import pairwise
from pathlib import Path

import pytest

from minirag.ingestion.chunkers import DefaultChunker, create_default_chunker_factory
from minirag.ingestion.loaders import LoadedDocument, create_default_loader_registry
from minirag.ingestion.loaders.pagination import METADATA_DEFAULTS


def document(text, **metadata):
    return LoadedDocument(text, metadata)


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "\n\t\r\n\f ",
        "alpha beta\n\nend ",
        "أبجد\u064e🙂中e\u0301" * 7,
        "x" * 10001,
    ],
)
@pytest.mark.parametrize(("size", "overlap"), [(1, 0), (5, 0), (5, 4), (100, 20)])
def test_exact_windows_preserve_every_character(text, size, overlap):
    chunks = DefaultChunker().chunk([document(text)], size, overlap)
    if not text:
        assert chunks == []
        return
    assert chunks[0].text + "".join(c.text[overlap:] for c in chunks[1:]) == text
    assert all(0 < len(c.text) <= size for c in chunks)
    assert all(len(c.text) == size for c in chunks[:-1])
    assert [c.order for c in chunks] == list(range(1, len(chunks) + 1))
    for previous, current in pairwise(chunks):
        if overlap:
            assert previous.text[-overlap:] == current.text[:overlap]
    assert chunks[-1].metadata["char_end"] == len(text)


def test_hard_cuts_ignore_words_lines_and_token_budget():
    chunks = DefaultChunker(max_tokens=1).chunk(
        [document("alpha beta gamma\nend")], 10, 0
    )
    assert [c.text for c in chunks] == ["alpha beta", " gamma\nend"]
    factory = create_default_chunker_factory(max_tokens=1)
    assert (
        factory.get_chunker("default").chunk([document("🙂" * 10)], 10, 0)[0].text
        == "🙂" * 10
    )


@pytest.mark.parametrize(
    ("size", "overlap"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
        (10, 10),
        (10, 11),
        (True, 0),
        (5.5, 0),
        (10, False),
        (10, 1.5),
    ],
)
def test_invalid_parameters_are_rejected_even_for_empty_input(size, overlap):
    with pytest.raises(ValueError, match="0 <= overlap < chunk_size"):
        DefaultChunker().chunk([], size, overlap)


def test_empty_iterable_and_exact_final_window_have_no_overlap_only_tail():
    chunker = DefaultChunker()
    assert chunker.chunk([], 5, 4) == []
    assert [c.text for c in chunker.chunk([document("abcde")], 5, 4)] == ["abcde"]
    with pytest.raises(ValueError, match="max_tokens"):
        DefaultChunker(max_tokens=0)


def test_overlap_tracks_only_contributing_pages_and_empty_pages_are_excluded():
    pages = [
        document("abc", source="a", page=0, char_start=0),
        document("", source="a", page=1, char_start=3),
        document("def", source="a", page=2, char_start=3),
        document("ghi", source="a", page=3, char_start=6),
    ]
    chunks = DefaultChunker().chunk(iter(pages), 5, 2)
    assert [c.text for c in chunks] == ["abcde", "defgh", "ghi"]
    assert [(c.metadata["page_start"], c.metadata["page_end"]) for c in chunks] == [
        (0, 2),
        (2, 3),
        (3, 3),
    ]
    for chunk in chunks:
        ranges = chunk.metadata["page_ranges"]
        assert (
            "".join(
                pages[r["page"]].text[r["page_char_start"] : r["page_char_end"]]
                for r in ranges
            )
            == chunk.text
        )
        assert ranges[0]["start"] == 0
        assert ranges[-1]["end"] == len(chunk.text)
        for left, right in pairwise(ranges):
            assert left["end"] == right["start"]
        for r in ranges:
            assert (
                chunk.text[r["start"] : r["end"]]
                == pages[r["page"]].text[r["page_char_start"] : r["page_char_end"]]
            )


def test_source_changes_and_unknown_identity_never_merge_or_overlap():
    pages = [
        document("abcdef", source="a"),
        document("", source="b"),
        document("XYZ", source="a"),
        document("123", file_path="c"),
        document("456", file_path="c"),
        document("unknown"),
        LoadedDocument("another", None),
    ]
    chunks = DefaultChunker().chunk(iter(pages), 100, 20)
    assert [c.text for c in chunks] == ["abcdef", "XYZ", "123456", "unknown", "another"]
    assert [c.order for c in chunks] == [1, 2, 3, 4, 5]


def test_sections_are_clipped_at_cuts_including_overlap():
    page = document(
        "AAABBBCCC",
        source="a",
        page=0,
        section=None,
        sections=["A", "B", "C"],
        content_spans=[
            {"start": 0, "end": 3, "section": "A"},
            {"start": 3, "end": 6, "section": "B"},
            {"start": 6, "end": 9, "section": "C"},
        ],
    )
    chunks = DefaultChunker().chunk([page], 4, 1)
    assert [c.text for c in chunks] == ["AAAB", "BBBC", "CCC"]
    assert [c.metadata["sections"] for c in chunks] == [["A", "B"], ["B", "C"], ["C"]]
    assert chunks[2].metadata["section"] == "C"
    assert [
        (s["start"], s["end"], s["section"])
        for s in chunks[1].metadata["content_spans"]
    ] == [(0, 3, "B"), (3, 4, "C")]


def test_sheet_chapter_and_section_changes_do_not_change_text_boundaries():
    pages = [
        document(
            "abc",
            source="a",
            page=0,
            section="First",
            sheet="One",
            columns=["a"],
            chapter_index=0,
            chapter_title="Start",
            page_size={"width": 10},
        ),
        document(
            "def",
            source="a",
            page=1,
            section="Last",
            sheet="Two",
            columns=["b"],
            chapter_index=1,
            chapter_title="End",
            page_size={"width": 20},
        ),
    ]
    chunk = DefaultChunker().chunk(pages, 10, 0)[0]
    assert chunk.text == "abcdef"
    assert chunk.metadata["section"] is None
    assert chunk.metadata["sections"] == ["First", "Last"]
    assert chunk.metadata["sheet"] is None
    assert chunk.metadata["columns"] == []
    assert chunk.metadata["chapter_title"] is None
    assert chunk.metadata["page_size"] is None
    assert [r["metadata"]["sheet"] for r in chunk.metadata["page_ranges"]] == [
        "One",
        "Two",
    ]
    assert [r["metadata"]["chapter_title"] for r in chunk.metadata["page_ranges"]] == [
        "Start",
        "End",
    ]


def test_rows_are_filtered_to_intersecting_spans_with_original_row_numbers():
    page = document(
        "HEADaaaBBB",
        source="table",
        page=0,
        sheet="Sheet",
        columns=["value"],
        rows=[["aaa"], ["BBB"]],
        row_start=2,
        row_end=7,
        row_count=2,
        content_spans=[
            {"start": 0, "end": 4, "sheet": "Sheet"},
            {"start": 4, "end": 7, "row": 2},
            {"start": 7, "end": 10, "row": 7},
        ],
    )
    chunks = DefaultChunker().chunk([page], 4, 0)
    assert [c.text for c in chunks] == ["HEAD", "aaaB", "BB"]
    assert [c.metadata["rows"] for c in chunks] == [[], [["aaa"], ["BBB"]], [["BBB"]]]
    assert [c.metadata["row_start"] for c in chunks] == [None, 2, 7]
    assert [c.metadata["row_count"] for c in chunks] == [0, 2, 1]


def test_csv_blank_rows_do_not_shift_row_value_attribution():
    page = document(
        "aaaBBB",
        source="table",
        rows=[["aaa"], [""], ["BBB"]],
        row_start=1,
        content_spans=[
            {"start": 0, "end": 3, "row": 1},
            {"start": 3, "end": 6, "row": 3},
        ],
    )
    chunks = DefaultChunker().chunk([page], 3, 0)
    assert [c.metadata["rows"] for c in chunks] == [[["aaa"]], [["BBB"]]]
    assert [c.metadata["row_start"] for c in chunks] == [1, 3]


def test_multi_sheet_rows_remain_in_their_own_page_ranges():
    pages = [
        document(
            "aaa",
            source="a",
            sheet=sheet,
            rows=[[sheet]],
            row_start=1,
            content_spans=[{"start": 0, "end": 3, "row": 1}],
        )
        for sheet in ("One", "Two")
    ]
    chunk = DefaultChunker().chunk(pages, 10, 0)[0]
    assert chunk.metadata["rows"] == []
    assert chunk.metadata["row_start"] is None
    assert chunk.metadata["row_count"] == 2
    assert [r["metadata"]["rows"] for r in chunk.metadata["page_ranges"]] == [
        [["One"]],
        [["Two"]],
    ]


def test_metadata_is_independent_and_file_totals_are_preserved():
    page = document(
        "abcdef",
        source="a",
        page=0,
        total_pages=10,
        total_characters=100,
        format_metadata={"nested": ["original"]},
    )
    original = deepcopy(page)
    chunks = DefaultChunker().chunk([page], 4, 2)
    assert set(METADATA_DEFAULTS) <= chunks[0].metadata.keys()
    assert all(
        c.metadata["total_pages"] == 10 and c.metadata["total_characters"] == 100
        for c in chunks
    )
    chunks[0].metadata["format_metadata"]["nested"].append("changed")
    chunks[0].metadata["page_ranges"][0]["metadata"]["format_metadata"][
        "nested"
    ].append("range")
    assert page == original
    assert chunks[1].metadata["format_metadata"]["nested"] == ["original"]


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
def test_real_loader_text_and_page_ranges_round_trip(relative):
    path = Path(__file__).resolve().parents[3] / "fixtures/docs" / relative
    registry = create_default_loader_registry()
    if path.suffix not in registry.supported_extensions():
        pytest.skip("Optional format dependency is not installed")
    pages = registry.for_path(path).load(path)
    chunks = DefaultChunker().chunk(pages, 31, 7)
    assert chunks[0].text + "".join(c.text[7:] for c in chunks[1:]) == "".join(
        p.text for p in pages
    )
    for chunk in chunks:
        for r in chunk.metadata["page_ranges"]:
            assert (
                chunk.text[r["start"] : r["end"]]
                == pages[r["page"]].text[r["page_char_start"] : r["page_char_end"]]
            )


def test_csv_loader_chunks_preserve_exact_rows_and_text(tmp_path):
    from minirag.ingestion.loaders.csv import CsvLoader

    path = tmp_path / "rows.csv"
    path.write_text("name,value\nAlice,1\n,\nBob,2\nCarol,3\n", encoding="utf-8")
    pages = CsvLoader(rows_per_page=2).load(path)
    chunks = DefaultChunker().chunk(pages, 13, 4)
    assert chunks[0].text + "".join(c.text[4:] for c in chunks[1:]) == "".join(
        p.text for p in pages
    )
    for chunk in chunks:
        for r in chunk.metadata["page_ranges"]:
            page = pages[r["page"]]
            expected_rows = [
                s["row"]
                for s in page.metadata["content_spans"]
                if s["start"] < r["page_char_end"] and s["end"] > r["page_char_start"]
            ]
            assert r["metadata"]["row_count"] == len(expected_rows)
            assert r["metadata"]["rows"] == [
                page.metadata["rows"][row - page.metadata["row_start"]]
                for row in expected_rows
            ]


def test_xlsx_loader_chunks_preserve_sparse_rows_across_sheets(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from minirag.ingestion.loaders.xlsx import XlsxLoader

    path = tmp_path / "sheets.xlsx"
    workbook = openpyxl.Workbook()
    for sheet in (workbook.active, workbook.create_sheet("Other")):
        sheet.append(["Name", "Value"])
        sheet.append(["Alice", 1])
        sheet.append([None, None])
        sheet.append(["Bob", 2])
    workbook.save(path)
    pages = XlsxLoader().load(path)
    chunks = DefaultChunker().chunk(pages, 47, 9)
    assert chunks[0].text + "".join(c.text[9:] for c in chunks[1:]) == "".join(
        p.text for p in pages
    )
    assert any(len(c.metadata["page_ranges"]) == 2 for c in chunks)
    for chunk in chunks:
        for r in chunk.metadata["page_ranges"]:
            expected = [
                s["row"]
                for s in pages[r["page"]].metadata["content_spans"]
                if "row" in s
                and s["start"] < r["page_char_end"]
                and s["end"] > r["page_char_start"]
            ]
            assert r["metadata"]["row_start"] == (min(expected) if expected else None)
            assert r["metadata"]["rows"] == [
                ["Alice", 1] if row == 2 else ["Bob", 2] for row in expected
            ]
