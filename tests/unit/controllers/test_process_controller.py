import importlib
import os
from unittest.mock import Mock

from controllers.ProcessController import ProcessController
from ingestion.chunkers import Chunk, create_default_chunker_factory
from ingestion.loaders import LoadedDocument, create_default_loader_registry

process_controller_module = importlib.import_module("controllers.ProcessController")


def make_controller(project_path):
    controller = ProcessController.__new__(ProcessController)
    controller.project_path = str(project_path)
    controller.loader_registry = create_default_loader_registry()
    controller.chunker_factory = create_default_chunker_factory()
    return controller




def test_process_file_content_maps_documents_to_chunks(tmp_path):
    controller = make_controller(tmp_path)
    documents = [
        LoadedDocument(text="first line\nsecond line", metadata={"page": 1}),
    ]

    chunks = controller.process_file_content(documents, chunk_size=100)

    assert len(chunks) == 1
    assert chunks[0].text == "first line\nsecond line"
    assert chunks[0].order == 1
    assert chunks[0].metadata["page_start"] == chunks[0].metadata["page_end"] == 1
    assert chunks[0].metadata["page_ranges"][0]["page_char_start"] == 0
    assert chunks[0].metadata["page_ranges"][0]["page_char_end"] == len(documents[0].text)


def test_get_file_content_loads_text_and_returns_none_for_missing_or_unsupported(
    tmp_path,
):
    controller = make_controller(tmp_path)
    text_file = tmp_path / "source.txt"
    text_file.write_text("first line\nsecond line", encoding="utf-8")
    (tmp_path / "unsupported.csv").write_text("value", encoding="utf-8")

    documents = controller.get_file_content("source.txt")

    assert [document.text for document in documents] == [
        "first line\nsecond line"
    ]
    assert controller.get_file_content("missing.txt") is None
    assert controller.get_file_content("unsupported.csv") == []

def test_get_file_content_uses_pdf_loader(tmp_path):
    controller = make_controller(tmp_path)

    pdf_file = tmp_path / "source.pdf"
    pdf_file.write_bytes(b"placeholder")

    loaded_documents = [LoadedDocument(text="pdf text", metadata={})]

    loader = Mock()
    loader.load.return_value = loaded_documents

    controller.loader_registry._loaders[".pdf"] = loader

    result = controller.get_file_content("source.pdf")

    assert result == loaded_documents
    loader.load.assert_called_once_with(pdf_file)



def test_process_file_delegates_loading_and_chunking_with_requested_options(tmp_path):
    controller = make_controller(tmp_path)
    documents = [LoadedDocument(text="source", metadata={"page": 1})]
    expected_chunks = [Chunk(text="chunk", metadata={}, order=1)]
    controller.get_file_content = Mock(return_value=documents)
    controller.process_file_content = Mock(return_value=expected_chunks)

    result = controller.process_file(
        "report.txt",
        chunker="default",
        chunk_size=64,
        overlap_size=8,
    )

    assert result == expected_chunks
    controller.get_file_content.assert_called_once_with("report.txt")
    controller.process_file_content.assert_called_once_with(
        documents=documents,
        chunker="default",
        chunk_size=64,
        overlap_size=8,
    )


def test_process_file_returns_none_when_file_cannot_be_loaded(tmp_path):
    controller = make_controller(tmp_path)
    controller.get_file_content = Mock(return_value=None)
    controller.process_file_content = Mock()

    result = controller.process_file("missing.txt")

    assert result is None
    controller.get_file_content.assert_called_once_with("missing.txt")
    controller.process_file_content.assert_not_called()


def test_process_file_content_uses_requested_chunker_and_parameters(tmp_path):
    controller = make_controller(tmp_path)
    documents = [LoadedDocument(text="source", metadata={})]
    chunks = [Chunk(text="chunk", metadata={}, order=1)]
    chunker = Mock()
    chunker.chunk.return_value = chunks
    controller.chunker_factory.get_chunker = Mock(return_value=chunker)

    result = controller.process_file_content(
        documents,
        chunker="custom",
        chunk_size=80,
        overlap_size=12,
    )

    assert result == chunks
    controller.chunker_factory.get_chunker.assert_called_once_with(name="custom")
    chunker.chunk.assert_called_once_with(
        documents,
        chunk_size=80,
        chunk_overlap=12,
    )



def test_document_legacy_record_preserves_content_and_metadata():
    from controllers.ProcessController import Document

    document = Document(page_content="legacy content", metadata={"source": "test"})

    assert document.page_content == "legacy content"
    assert document.metadata == {"source": "test"}


def test_process_controller_initializes_project_and_dependencies(
    monkeypatch,
    settings_stub,
    tmp_path,
):
    base_controller_module = importlib.import_module("controllers.BaseController")

    monkeypatch.setattr(
        base_controller_module.os,
        "makedirs",
        lambda *_args, **_kwargs: None,
    )
    loader_registry = object()
    chunker_factory = object()

    controller = ProcessController(
        project_id=73,
        loader_registry=loader_registry,
        chunker_factory=chunker_factory,
    )

    assert controller.project_id == "73"
    assert controller.project_path.endswith(os.path.join("files", "73"))
    assert controller.loader_registry is loader_registry
    assert controller.chunker_factory is chunker_factory



def test_get_file_content_returns_none_for_unregistered_extension(tmp_path):
    controller = make_controller(tmp_path)
    unsupported_file = tmp_path / "unsupported.exe"
    unsupported_file.write_bytes(b"not a supported document")

    assert controller.get_file_content("unsupported.exe") is None
