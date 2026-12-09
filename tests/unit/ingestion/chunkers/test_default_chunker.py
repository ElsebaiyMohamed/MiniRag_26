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


def test_lines_with_one_or_zero_characters_are_discarded(
    chunker: DefaultChunker,
) -> None:
    document = _fixture_document("single_character_lines.txt")

    chunks = chunker.chunk([document], chunk_size=1000, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == ["keep this line\nkeep this too"]


def test_a_single_long_line_is_not_split_and_can_exceed_chunk_size(
    chunker: DefaultChunker,
) -> None:
    document = _fixture_document("long_single_line.txt")

    chunks = chunker.chunk([document], chunk_size=50, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].text == document.text.strip()
    assert len(chunks[0].text) > 50


def test_a_single_long_word_is_not_split(chunker: DefaultChunker) -> None:
    document = _fixture_document("long_word.txt")

    chunks = chunker.chunk([document], chunk_size=20, chunk_overlap=0)

    assert len(chunks) == 1
    assert chunks[0].text == document.text.strip()


def test_chunk_flushes_after_adding_a_line_that_exceeds_the_limit(
    chunker: DefaultChunker,
) -> None:
    document = _document("aaaaaaaaaa\nbbbbbbbbbb\ncccccccccc")

    chunks = chunker.chunk([document], chunk_size=15, chunk_overlap=0)

    assert [chunk.text for chunk in chunks] == [
        "aaaaaaaaaa\nbbbbbbbbbb",
        "cccccccccc",
    ]
    assert [chunk.order for chunk in chunks] == [1, 2]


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
    assert chunks[0].metadata == metadata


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

    chunks = chunker.chunk([document], chunk_size=45, chunk_overlap=0)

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
        "alpha beta\ngamma delta",
        "epsilon zeta",
    ]
    assert [chunk.text for chunk in with_overlap] == [
        "alpha beta\ngamma delta",
        "delta\nepsilon zeta",
    ]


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
        "alpha beta gamma",
        "new section content",
    ]
