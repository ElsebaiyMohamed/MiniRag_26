"""Structure-aware EN/AR cuts without modifying the loaded text."""

import re
from bisect import bisect_right

from minirag.domain.ingestion.chunking.default import DefaultChunker

_PARAGRAPH = re.compile(r"(?:\r?\n)[ \t]*(?:\r?\n)+")
_LINE = re.compile(r"\r\n|[\n\r]")
_SENTENCE = re.compile(r"[.!?؟۔]+[\"'”’»)]*(?:[ \t]+|(?=\r|\n|$))")
_CLAUSE = re.compile(r"[,;:؛،]+[ \t]*")
_SPACE = re.compile(r"[ \t]+")
_ABBREVIATIONS = {
    "mr.",
    "mrs.",
    "ms.",
    "dr.",
    "prof.",
    "sr.",
    "jr.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "fig.",
    "no.",
}


def sentence_ends(text: str) -> list[int]:
    """Return half-open EN/AR sentence ends, preserving following whitespace.

    A deliberately small abbreviation rule list protects common titles, dotted
    acronyms and decimals. This is a deterministic heuristic, not a language model.
    """
    ends = []
    for match in _SENTENCE.finditer(text):
        if text[match.start()] == ".":
            left = match.start()
            while left > 0 and (text[left - 1].isalnum() or text[left - 1] in "_."):
                left -= 1
            token = text[left : match.start() + 1]
            if token.casefold() in _ABBREVIATIONS or re.fullmatch(
                r"(?:[A-Za-z]\.)+", token
            ):
                continue
        ends.append(match.end())
    return ends


def _boundary(boundaries, minimum: int, limit: int, level: int = 0) -> int:
    """Recursively fall back only when this separator cannot advance a window."""
    if level == 5:
        return limit
    ends = boundaries[level]
    index = bisect_right(ends, limit) - 1
    if index >= 0 and ends[index] > minimum:
        return ends[index]
    return _boundary(boundaries, minimum, limit, level + 1)


class RecursiveChunker(DefaultChunker):
    """Pack text through paragraph, line, sentence, clause, space, then hard cuts.

    Exact character overlap may begin mid-word. Boundaries must extend beyond the
    previous window so large overlap cannot create duplicate or stalled windows.
    All page/range attribution is shared with the exact-character strategy.
    """

    def _windows(self, text: str, size: int, overlap: int):
        boundaries = [
            [match.end() for match in _PARAGRAPH.finditer(text)],
            [match.end() for match in _LINE.finditer(text)],
            sentence_ends(text),
            [match.end() for match in _CLAUSE.finditer(text)],
            [match.end() for match in _SPACE.finditer(text)],
        ]
        start = 0
        while start < len(text):
            limit = min(start + size, len(text))
            end = (
                limit
                if limit == len(text)
                else _boundary(boundaries, start + overlap, limit)
            )
            yield start, end
            if end == len(text):
                break
            start = end - overlap
