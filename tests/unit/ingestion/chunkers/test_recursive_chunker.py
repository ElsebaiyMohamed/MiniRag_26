from itertools import pairwise

import pytest

from minirag.domain.ingestion.chunking.recursive import sentence_ends
from minirag.ingestion.chunkers import (
    DefaultChunker,
    RecursiveChunker,
    create_default_chunker_factory,
)
from minirag.ingestion.loaders import LoadedDocument


@pytest.mark.parametrize(
    "text",
    [
        "",
        " \r\n\t",
        "x" * 503,
        "First paragraph. More words!\n\nSecond paragraph? Yes.\nEnd " * 5,
        "افحص المحرك؟ قِس الضغط؛ ثم افحص الزيت، ولا تغير القطع۔\n\n" * 5,
        "🙂e\u0301中" * 90,
    ],
)
@pytest.mark.parametrize("size,overlap", [(1, 0), (13, 0), (31, 5), (31, 30)])
def test_recursive_windows_reconstruct_exact_text(text, size, overlap):
    chunks = RecursiveChunker().chunk(
        [LoadedDocument(text, {"source": "one"})], size, overlap
    )
    assert all(0 < len(c.text) <= size for c in chunks)
    assert [c.order for c in chunks] == list(range(1, len(chunks) + 1))
    if not text:
        assert chunks == []
        return
    assert chunks[0].text + "".join(c.text[overlap:] for c in chunks[1:]) == text
    for a, b in pairwise(chunks):
        if overlap:
            assert a.text[-overlap:] == b.text[:overlap]
        assert b.metadata["char_end"] > a.metadata["char_end"]


@pytest.mark.parametrize(
    "text,size,expected",
    [
        ("AAA\n\nBBBB. CCC DDD EEE", 15, "AAA\n\n"),
        ("AAA\nBBBB. CCC DDD EEE", 15, "AAA\n"),
        ("AAA. BBB, CCC DDD EEE", 15, "AAA. "),
        ("AAA, BBB CCC DDD EEE", 13, "AAA, "),
        ("AAA BBB CCCCCCCCCCC", 10, "AAA BBB "),
        ("ABCDEFGHIJKLMNOP", 5, "ABCDE"),
        ("افحص الزيت؟ ثم الضغط؛ ثم المحرك", 20, "افحص الزيت؟ "),
    ],
)
def test_separator_priority(text, size, expected):
    assert (
        RecursiveChunker().chunk([LoadedDocument(text, {})], size, 0)[0].text
        == expected
    )


def test_sentence_rules_preserve_abbreviations_decimals_and_arabic_punctuation():
    text = "Dr. Smith checks 3.5 volts, e.g. at pin 2. Check U.S. wiring! هل يعمل؟ نعم۔"
    ends = sentence_ends(text)
    assert [text[a:b] for a, b in zip([0] + ends, ends)] == [
        "Dr. Smith checks 3.5 volts, e.g. at pin 2. ",
        "Check U.S. wiring! ",
        "هل يعمل؟ ",
        "نعم۔",
    ]


def test_page_ranges_and_overlap_follow_recursive_cuts_without_crossing_files():
    pages = [
        LoadedDocument("AAA\n\n", {"source": "a", "page": 0}),
        LoadedDocument("BBBB CCCC DDDD", {"source": "a", "page": 1}),
        LoadedDocument("other", {"source": "b", "page": 0}),
    ]
    chunks = RecursiveChunker().chunk(pages, 10, 2)
    assert chunks[0].text == "AAA\n\n"
    assert chunks[1].text == "\n\nBBBB "
    assert [r["page"] for r in chunks[1].metadata["page_ranges"]] == [0, 1]
    assert chunks[-1].text == "other"
    for chunk in chunks[:-1]:
        for r in chunk.metadata["page_ranges"]:
            assert (
                chunk.text[r["start"] : r["end"]]
                == pages[r["page"]].text[r["page_char_start"] : r["page_char_end"]]
            )


def test_factory_setting_and_explicit_override():
    factory = create_default_chunker_factory(default_name="recursive")
    assert type(factory.get_chunker(None)) is RecursiveChunker
    assert type(factory.get_chunker("default")) is DefaultChunker
    assert type(factory.get_chunker("recursive")) is RecursiveChunker
    assert type(create_default_chunker_factory().get_chunker(None)) is DefaultChunker


@pytest.mark.parametrize("size,overlap", [(0, 0), (10, 10), (10, -1), (True, 0)])
def test_recursive_validation(size, overlap):
    with pytest.raises(ValueError):
        RecursiveChunker().chunk([], size, overlap)
