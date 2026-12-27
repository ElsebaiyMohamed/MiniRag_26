from itertools import pairwise
from unittest.mock import patch

import pytest

from controllers.ProcessController import ProcessController
from ingestion.chunkers import create_default_chunker_factory
from ingestion.loaders import LoadedDocument, create_default_loader_registry


@pytest.fixture
def processor():
    with (
        patch("controllers.BaseController.BaseController.__init__", return_value=None),
        patch("controllers.ProcessController.ProjectController") as mock_pc,
    ):
        mock_pc.return_value.get_project_path.return_value = "/tmp/fake_project"
        yield ProcessController(
            project_id=1,
            loader_registry=create_default_loader_registry(),
            chunker_factory=create_default_chunker_factory(),
        )


def test_process_file_content_preserves_whitespace_and_exact_overlap(processor):
    text = "  alpha\n\nbeta\tgamma\r\nend "
    chunks = processor.process_file_content(
        [LoadedDocument(text, {"source": "a", "page": 0})],
        chunk_size=10,
        overlap_size=3,
    )
    assert chunks[0].text + "".join(c.text[3:] for c in chunks[1:]) == text
    assert all(len(c.text) <= 10 for c in chunks)
    for previous, current in pairwise(chunks):
        assert previous.text[-3:] == current.text[:3]


def test_process_file_content_crosses_pages_with_precise_metadata(processor):
    documents = [
        LoadedDocument("abc", {"source": "a", "page": 0, "section": "First"}),
        LoadedDocument("def", {"source": "a", "page": 1, "section": "Second"}),
    ]
    chunks = processor.process_file_content(documents, chunk_size=5, overlap_size=2)
    assert [c.text for c in chunks] == ["abcde", "def"]
    assert chunks[0].metadata["sections"] == ["First", "Second"]
    assert chunks[1].metadata["section"] == "Second"
    assert chunks[1].metadata["page_start"] == 1


def test_process_file_content_does_not_repeat_sheet_headers(processor):
    text = "Sheet: Sales\nColumns: Region, Revenue\nNorth: 100\nSouth: 200"
    chunks = processor.process_file_content(
        [LoadedDocument(text, {"source": "a", "sheet": "Sales"})],
        chunk_size=10,
        overlap_size=0,
    )
    assert "".join(c.text for c in chunks) == text
    assert all(c.metadata["sheet"] == "Sales" for c in chunks)
