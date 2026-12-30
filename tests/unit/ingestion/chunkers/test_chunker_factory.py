from minirag.ingestion.chunkers import ChunkerFactory, DefaultChunker


class StubChunker:
    def chunk(self, documents, chunk_size, chunk_overlap):
        return []


def test_registered_chunker_is_returned_by_name() -> None:
    factory = ChunkerFactory()
    chunker = StubChunker()
    factory.register("custom", chunker)

    assert factory.get_chunker("custom") is chunker


def test_unknown_name_returns_a_default_chunker_instance() -> None:
    factory = ChunkerFactory()

    chunker = factory.get_chunker("not-registered")

    assert isinstance(chunker, DefaultChunker)
    assert callable(chunker.chunk)


def test_default_chunker_is_reused_for_unknown_names() -> None:
    factory = ChunkerFactory()

    assert factory.get_chunker("first-unknown") is factory.get_chunker("second-unknown")


def test_registering_same_name_replaces_previous_chunker() -> None:
    factory = ChunkerFactory()
    first = StubChunker()
    second = StubChunker()
    factory.register("custom", first)
    factory.register("custom", second)

    assert factory.get_chunker("custom") is second
