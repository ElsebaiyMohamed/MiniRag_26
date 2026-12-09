from unittest.mock import patch

import pytest

from controllers.ProcessController import ProcessController
from ingestion.chunkers import create_default_chunker_factory
from ingestion.loaders import LoadedDocument, create_default_loader_registry


@pytest.fixture
def processor():
    """Instantiate ProcessController without triggering settings/path side effects."""
    with patch('controllers.BaseController.BaseController.__init__', return_value=None), \
         patch('controllers.ProcessController.ProjectController') as mock_pc:
        mock_pc.return_value.get_project_path.return_value = '/tmp/fake_project'
        yield ProcessController(
            project_id=1,
            loader_registry=create_default_loader_registry(),
            chunker_factory=create_default_chunker_factory()
        )

def test_groups_short_lines_into_single_chunk(processor):
    """Lines that fit under chunk_size are accumulated into one chunk."""

    documents = [LoadedDocument(
        text="line one here\nline two here",
        metadata={"page": 1}
    )]
    chunks = processor.process_file_content(documents, chunk_size=1000)

    assert len(chunks) == 1
    assert chunks[0].text == "line one here\nline two here"
    assert chunks[0].metadata == {"page": 1, "page_start": 1, "page_end": 1}


def test_preserves_single_char_lines(processor):

    documents = [LoadedDocument(
        text="a\nbb\nccc",
        metadata={"page": 1}
    )]
    chunks = processor.process_file_content(documents, chunk_size=1000)

    assert len(chunks) == 1
    assert chunks[0].text == "a\nbb\nccc"


def test_oversized_line_is_split_without_losing_text(processor):
    long_line = ("word " * 40).strip()  # ~200 chars, no newline

    documents = [LoadedDocument(
        text=long_line,
        metadata={"page": 1}
    )]
    chunks = processor.process_file_content(
        documents,
        chunk_size=50,
        overlap_size=0,
    )

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 50 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == long_line


def test_flushes_chunk_when_exceeding_size(processor):
    """A chunk is flushed once accumulated text length exceeds chunk_size."""

    documents = [LoadedDocument(
        text="aaaaaaaaaa\nbbbbbbbbbb\ncccccccccc",
        metadata={"page": 1}
    )]
    chunks = processor.process_file_content(
        documents,
        chunk_size=15,
        overlap_size=0,
    )

    assert [chunk.text for chunk in chunks] == [
        "aaaaaaaaaa",
        "bbbbbbbbbb",
        "cccccccccc",
    ]


def test_page_metadata_includes_chunk_page_range(processor):
    documents = [LoadedDocument(
        text="some content here",
        metadata={"page": 3, "source": "file.pdf"}
    )]
    chunks = processor.process_file_content(documents, chunk_size=1000)

    assert len(chunks) == 1
    assert chunks[0].metadata == {
        "page": 3,
        "page_start": 3,
        "page_end": 3,
        "source": "file.pdf",
    }


def test_process_file_content_applies_overlap(processor):
    documents = [LoadedDocument(
        text="alpha beta\ngamma delta\nepsilon zeta",
        metadata={"page": 1}
    )]
    chunks_no_overlap = processor.process_file_content(
        documents, chunk_size=20, overlap_size=0
    )
    chunks_with_overlap = processor.process_file_content(
        documents, chunk_size=20, overlap_size=6
    )

    assert [chunk.text for chunk in chunks_no_overlap] == [
        "alpha beta",
        "gamma delta",
        "epsilon zeta",
    ]
    assert [chunk.text for chunk in chunks_with_overlap] == [
        "alpha beta",
        "beta\ngamma delta",
        "delta\nepsilon zeta",
    ]


def test_flushes_chunks_when_docx_section_metadata_changes(processor):
    documents = [
        LoadedDocument(
            text="First section content",
            metadata={"section": "Operations"},
        ),
        LoadedDocument(
            text="Second section content",
            metadata={"section": "Operations > Controls"},
        ),
    ]

    chunks = processor.process_file_content(documents, chunk_size=1000)

    assert [chunk.text for chunk in chunks] == [
        "First section content",
        "Second section content",
    ]
    assert [chunk.metadata["section"] for chunk in chunks] == [
        "Operations",
        "Operations > Controls",
    ]


def test_flushes_chunks_when_xlsx_sheet_metadata_changes(processor):
    documents = [
        LoadedDocument(
            text="Sheet: Sales\nColumns: Region, Revenue\nNorth: 100",
            metadata={
                "sheet": "Sales",
                "columns": ["Region", "Revenue"],
            },
        ),
        LoadedDocument(
            text="Sheet: Costs\nColumns: Category, Amount\nTravel: 50",
            metadata={
                "sheet": "Costs",
                "columns": ["Category", "Amount"],
            },
        ),
    ]

    chunks = processor.process_file_content(
        documents,
        chunk_size=10_000,
        overlap_size=0,
    )

    assert len(chunks) == 2
    assert [chunk.metadata["sheet"] for chunk in chunks] == [
        "Sales",
        "Costs",
    ]


def test_repeats_xlsx_sheet_and_column_context_in_every_chunk(processor):
    document = LoadedDocument(
        text=(
            "Sheet: Sales\nColumns: Region, Revenue\n"
            "North: 100\nSouth: 200\nWest: 300"
        ),
        metadata={"sheet": "Sales", "columns": ["Region", "Revenue"]},
    )

    chunks = processor.process_file_content(
        [document],
        chunk_size=50,
        overlap_size=0,
    )

    assert len(chunks) > 1
    assert all(
        chunk.text.startswith("Sheet: Sales\nColumns: Region, Revenue")
        for chunk in chunks
    )
    assert all(chunk.metadata["sheet"] == "Sales" for chunk in chunks)


def test_flushes_chunks_when_epub_chapter_metadata_changes(processor):
    documents = [
        LoadedDocument(
            text="First chapter content",
            metadata={
                "source": "book.epub",
                "chapter_index": 0,
                "chapter_title": "First chapter",
            },
        ),
        LoadedDocument(
            text="Second chapter content",
            metadata={
                "source": "book.epub",
                "chapter_index": 1,
                "chapter_title": "Second chapter",
            },
        ),
    ]

    chunks = processor.process_file_content(documents, chunk_size=1000)

    assert [chunk.text for chunk in chunks] == [
        "First chapter content",
        "Second chapter content",
    ]
    assert [chunk.metadata["chapter_title"] for chunk in chunks] == [
        "First chapter",
        "Second chapter",
    ]
