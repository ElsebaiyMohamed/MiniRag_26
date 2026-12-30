import minirag.ingestion.chunkers as chunkers_package
from minirag.ingestion.chunkers import (
    Chunk,
    Chunker,
    ChunkerFactory,
    DefaultChunker,
    create_default_chunker_factory,
)


def test_default_factory_registers_a_usable_default_chunker() -> None:
    factory = create_default_chunker_factory()

    assert isinstance(factory, ChunkerFactory)
    assert isinstance(factory.get_chunker("default"), DefaultChunker)


def test_public_exports_support_star_import() -> None:
    namespace = {}
    exec("from minirag.ingestion.chunkers import *", namespace)  # noqa: S102

    assert set(chunkers_package.__all__).issubset(namespace)
    assert all(isinstance(name, str) for name in chunkers_package.__all__)


def test_chunk_is_available_from_package() -> None:
    chunk = Chunk(text="content", order=1, metadata={"source": "sample.txt"})

    assert chunk.text == "content"
    assert chunk.order == 1
    assert chunk.metadata == {"source": "sample.txt"}


def test_chunker_protocol_is_exported() -> None:
    assert Chunker is not None
