from pathlib import Path

import pytest

from ingestion.chunkers import DefaultChunker
from ingestion.loaders import LoadedDocument

FIXTURE_ROOT = Path(__file__).resolve().parents[3] / "fixtures" / "docs" / "txt" / "chunking"


@pytest.fixture
def chunker() -> DefaultChunker:
    return DefaultChunker()


def _document(text: str, **metadata) -> LoadedDocument:
    return LoadedDocument(text=text, metadata=metadata)


def _fixture_document(name: str, **metadata) -> LoadedDocument:
    return _document((FIXTURE_ROOT / name).read_text(encoding="utf-8"), **metadata)


def test_empty_document_collection_returns_no_chunks(chunker: DefaultChunker) -> None:
    assert chunker.chunk([], chunk_size=100, chunk_overlap=0) == []


def test_empty_and_whitespace_documents_return_no_chunks(chunker: DefaultChunker) -> None:
    documents = [
        _document(""),
        _document("   \n\t\n  "),
    ]

    assert chunker.chunk(documents, chunk_size=100, chunk_overlap=0) == []


def test_short_lines_are_grouped_and_blank_lines_are_ignored(
    chunker: DefaultChunker,
) -> None:
    document = _fixture_document("short_lines.txt", source="short-lines.txt")

    chunks = chunker.chunk([document], chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "First short line.\nSecond short line.\nThird short line."
    ]
    assert chunks[0].metadata == {"source": "short-lines.txt"}


def test_single_character_lines_are_preserved_and_blank_lines_are_discarded(
    chunker: DefaultChunker,
) -> None:
    document = _document("و\n1\nx\n \t \nkeep this line")

    chunks = chunker.chunk([document], chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == ["و\n1\nx\nkeep this line"]


def test_oversized_line_is_split_without_losing_text(
    chunker: DefaultChunker,
) -> None:
    text = "x" * 10_000
    document = _document(text)

    chunks = chunker.chunk([document], chunk_size=1000, chunk_overlap=0)

    assert len(chunks) == 10
    assert all(len(chunk.text) <= 1000 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == text


def test_oversized_word_is_hard_split_at_the_character_limit(
    chunker: DefaultChunker,
) -> None:
    document = _fixture_document("long_word.txt")

    chunks = chunker.chunk([document], chunk_size=20, chunk_overlap=0)

    assert all(len(chunk.text) <= 20 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == document.text.strip()


def test_oversized_line_preserves_whitespace_at_split_boundaries(
    chunker: DefaultChunker,
) -> None:
    text = "alpha beta gamma delta"

    chunks = chunker.chunk([_document(text)], chunk_size=10, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == ["alpha ", "beta ", "gamma ", "delta"]
    assert "".join(chunk.text for chunk in chunks) == text


def test_xlsx_context_larger_than_chunk_limit_fails_without_looping() -> None:
    document = _document(
        "Sheet: A very long sheet title\nColumns: a very long set of columns\nvalue",
        sheet="A very long sheet title",
        columns=["a very long set of columns"],
    )

    with pytest.raises(ValueError, match="chunk context exceeds configured limits"):
        DefaultChunker().chunk([document], chunk_size=10, chunk_overlap=0)


def test_estimated_token_cap_splits_chunks_even_when_character_limit_allows_more():
    chunker = DefaultChunker(max_tokens=2)
    text = "abcdefghijkl"

    chunks = chunker.chunk([_document(text)], chunk_size=100, chunk_overlap=0)

    assert all((len(chunk.text.encode("utf-8")) + 3) // 4 <= 2 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == text


def test_chunk_flushes_after_adding_a_line_that_exceeds_the_limit(
    chunker: DefaultChunker,
) -> None:
    document = _document("aaaaaaaaaa\nbbbbbbbbbb\ncccccccccc")

    chunks = chunker.chunk([document], chunk_size=15, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "aaaaaaaaaa",
        "bbbbbbbbbb",
        "cccccccccc",
    ]
    assert [chunk.order for chunk in chunks] == [1, 2, 3]


def test_exact_chunk_size_boundary_does_not_flush_early(
    chunker: DefaultChunker,
) -> None:
    document = _document("1234567890\n123456789")

    chunks = chunker.chunk([document], chunk_size=20, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].text == "1234567890\n123456789"


def test_chunk_order_is_sequential_across_documents(chunker: DefaultChunker) -> None:
    documents = [
        _document("first document"),
        _document("second document", section="next"),
        _document("third document", section="last"),
    ]

    chunks = chunker.chunk(documents, chunk_size=100, chunk_overlap=0)

    assert [chunk.order for chunk in chunks] == [1, 2, 3]
    assert [chunk.text for chunk in chunks] == [
        "first document",
        "second document",
        "third document",
    ]


def test_metadata_is_preserved_for_each_chunk(chunker: DefaultChunker) -> None:
    metadata = {"source": "report.pdf", "page": 3, "language": "ar"}

    chunks = chunker.chunk(
        [_document("Arabic content goes here", **metadata)],
        chunk_size=100,
        chunk_overlap=0,
    )

    assert len(chunks) == 1
    assert chunks[0].metadata == {
        **metadata,
        "page_start": 3,
        "page_end": 3,
    }


def test_page_range_metadata_spans_all_pages_used_by_a_chunk(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("The sentence starts on this page", page=0, source="report.pdf"),
        _document("and continues on the next page.", page=1, source="report.pdf"),
    ]

    chunks = chunker.chunk(documents, chunk_size=1000, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].text == (
        "The sentence starts on this page\nand continues on the next page."
    )
    assert chunks[0].metadata == {
        "page": 0,
        "page_start": 0,
        "page_end": 1,
        "source": "report.pdf",
    }


def test_missing_metadata_is_normalized_to_an_empty_mapping(
    chunker: DefaultChunker,
) -> None:
    document = LoadedDocument(text="content without metadata", metadata=None)

    chunks = chunker.chunk([document], chunk_size=100, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].metadata == {}


def test_document_iterables_are_consumed_once(chunker: DefaultChunker) -> None:
    documents = (_document(f"document number {number}") for number in range(3))

    chunks = chunker.chunk(documents, chunk_size=100, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "document number 0\ndocument number 1\ndocument number 2"
    ]


def test_docx_section_change_flushes_the_previous_chunk(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("First section content", section="Operations"),
        _document("Second section content", section="Operations > Controls"),
    ]

    chunks = chunker.chunk(documents, chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "First section content",
        "Second section content",
    ]
    assert [chunk.metadata["section"] for chunk in chunks] == [
        "Operations",
        "Operations > Controls",
    ]


def test_xlsx_sheet_change_flushes_and_preserves_sheet_metadata(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document(
            "Sheet: Sales\nColumns: Region, Revenue\nNorth: 100",
            sheet="Sales",
            columns=["Region", "Revenue"],
        ),
        _document(
            "Sheet: Costs\nColumns: Category, Amount\nTravel: 50",
            sheet="Costs",
            columns=["Category", "Amount"],
        ),
    ]

    chunks = chunker.chunk(documents, chunk_size=10_000, chunk_overlap=0)

    assert len(chunks) == 2
    assert [chunk.metadata["sheet"] for chunk in chunks] == ["Sales", "Costs"]
    assert chunks[0].text == "Sheet: Sales\nColumns: Region, Revenue\nNorth: 100"
    assert chunks[1].text == "Sheet: Costs\nColumns: Category, Amount\nTravel: 50"


def test_xlsx_context_is_repeated_when_one_sheet_produces_multiple_chunks(
    chunker: DefaultChunker,
) -> None:
    document = _document(
        "Sheet: Sales\nColumns: Region, Revenue\nNorth: 100\nSouth: 200",
        sheet="Sales",
        columns=["Region", "Revenue"],
    )

    chunks = chunker.chunk([document], chunk_size=50, chunk_overlap=0)

    assert len(chunks) == 2
    assert all(chunk.text.startswith("Sheet: Sales\nColumns: Region, Revenue") for chunk in chunks)
    assert all(chunk.metadata["sheet"] == "Sales" for chunk in chunks)


def test_xlsx_column_context_change_flushes_even_when_sheet_name_is_unchanged(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("Sheet: Data\nColumns: Name, Age\nAlice: 30", sheet="Data", columns=["Name", "Age"]),
        _document("Sheet: Data\nColumns: Name, City\nBob: Cairo", sheet="Data", columns=["Name", "City"]),
    ]

    chunks = chunker.chunk(documents, chunk_size=1000, chunk_overlap=0)

    assert len(chunks) == 2
    assert [chunk.metadata["columns"] for chunk in chunks] == [
        ["Name", "Age"], ["Name", "City"]
    ]


def test_epub_chapter_change_flushes_the_previous_chunk(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("Chapter one content", chapter_index=1, source="book.epub"),
        _document("Chapter two content", chapter_index=2, source="book.epub"),
    ]

    chunks = chunker.chunk(documents, chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "Chapter one content",
        "Chapter two content",
    ]
    assert [chunk.metadata["chapter_index"] for chunk in chunks] == [1, 2]


def test_chapter_source_change_flushes_the_previous_chunk(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("First book content", chapter_index=1, source="first.epub"),
        _document("Second book content", chapter_index=1, source="second.epub"),
    ]

    chunks = chunker.chunk(documents, chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "First book content",
        "Second book content",
    ]
    assert [chunk.metadata["source"] for chunk in chunks] == [
        "first.epub",
        "second.epub",
    ]


def test_chunk_overlap_repeats_a_whole_word_suffix_at_the_next_chunk_start(
    chunker: DefaultChunker,
) -> None:
    documents = [_document("alpha beta\ngamma delta\nepsilon zeta")]

    without_overlap = chunker.chunk(documents, chunk_size=20, chunk_overlap=0)
    with_overlap = chunker.chunk(documents, chunk_size=20, chunk_overlap=6)

    assert [chunk.text for chunk in without_overlap] == [
        "alpha beta",
        "gamma delta",
        "epsilon zeta",
    ]
    assert [chunk.text for chunk in with_overlap] == [
        "alpha beta",
        "beta\ngamma delta",
        "delta\nepsilon zeta",
    ]
    assert all(len(chunk.text) <= 20 for chunk in with_overlap)


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [(0, 0), (10, -1), (10, 10), (10, 11)],
)
def test_invalid_chunk_size_or_overlap_is_rejected(
    chunker: DefaultChunker,
    chunk_size: int,
    chunk_overlap: int,
) -> None:
    with pytest.raises(ValueError, match="0 <= overlap < chunk_size"):
        chunker.chunk([_document("some text")], chunk_size, chunk_overlap)


def test_overlap_does_not_cross_a_document_section_boundary(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("alpha beta gamma", section="First"),
        _document("new section content", section="Second"),
    ]

    chunks = chunker.chunk(documents, chunk_size=10, chunk_overlap=6)

    assert [chunk.text for chunk in chunks] == [
        "alpha ",
        "beta gamma",
        "new ",
        "section ",
        "content",
    ]
    assert all(chunk.metadata["section"] == "First" for chunk in chunks[:2])
    assert all(chunk.metadata["section"] == "Second" for chunk in chunks[2:])


def test_overlap_preserves_page_ranges_across_pdf_documents(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("The answer starts on page zero", source="report.pdf", page=0),
        _document("and finishes on page one", source="report.pdf", page=1),
    ]

    chunks = chunker.chunk(documents, chunk_size=30, chunk_overlap=8)

    assert len(chunks) > 1
    assert all("page_start" in chunk.metadata for chunk in chunks)
    assert all("page_end" in chunk.metadata for chunk in chunks)
    assert any(
        chunk.metadata["page_start"] == 0 and chunk.metadata["page_end"] == 1
        for chunk in chunks
    )


def test_overlap_does_not_cross_source_files(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("first source content", source="first.txt"),
        _document("second source content", source="second.txt"),
    ]

    chunks = chunker.chunk(documents, chunk_size=12, chunk_overlap=5)

    assert chunks[0].metadata["source"] == "first.txt"
    assert chunks[-1].metadata["source"] == "second.txt"
    second_source_chunks = [
        chunk for chunk in chunks if chunk.metadata["source"] == "second.txt"
    ]
    assert all("first source" not in chunk.text for chunk in second_source_chunks)


def test_row_range_metadata_covers_combined_csv_documents(
    chunker: DefaultChunker,
) -> None:
    documents = [
        _document("Name: Alice", source="people.csv", row_start=2, row_end=2),
        _document("Name: Bob", source="people.csv", row_start=3, row_end=3),
    ]

    chunks = chunker.chunk(documents, chunk_size=100, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].metadata["row_start"] == 2
    assert chunks[0].metadata["row_end"] == 3
