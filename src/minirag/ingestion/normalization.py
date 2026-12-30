"""Opt-in Arabic normalization for embeddings only; display text is untouched."""

import re

MODES = ("off", "basic", "aggressive")
_MARKS = re.compile(r"[\u0640\u064b-\u0652\u0670]")
_BASIC = str.maketrans("أإآ", "ااا")
_AGGRESSIVE = str.maketrans("أإآىة", "ااايه")


def normalize_ar(text: str, mode: str = "off") -> str:
    if mode not in MODES:
        raise ValueError(f"Unknown Arabic normalization mode: {mode}")
    if mode == "off":
        return text
    return _MARKS.sub("", text).translate(
        _AGGRESSIVE if mode == "aggressive" else _BASIC
    )
