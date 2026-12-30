"""Language primitives, Arabic script detection, and embedding normalization.

Pure Python standard library only — no framework or provider imports.
"""

import re
from dataclasses import dataclass
from enum import StrEnum


class Language(StrEnum):
    EN = "en"
    AR = "ar"


class NormalizationMode(StrEnum):
    OFF = "off"
    BASIC = "basic"
    AGGRESSIVE = "aggressive"


MODES: tuple[str, ...] = tuple(mode.value for mode in NormalizationMode)

_ARABIC_MARKS = re.compile(r"[\u0640\u064b-\u0652\u0670]")
_BASIC_TABLE = str.maketrans("أإآ", "ااا")
_AGGRESSIVE_TABLE = str.maketrans("أإآىة", "ااايه")


@dataclass(frozen=True)
class Text:
    """Bilingual customer-facing text in English and Arabic."""

    en: str
    ar: str

    def in_language(self, language: Language) -> str:
        return self.ar if language is Language.AR else self.en


def contains_arabic_script(text: str) -> bool:
    """Return True if text contains any Arabic Unicode block character."""
    return any(
        "\u0600" <= character <= "\u06ff"
        or "\u0750" <= character <= "\u077f"
        or "\u08a0" <= character <= "\u08ff"
        or "\ufb50" <= character <= "\ufdff"
        or "\ufe70" <= character <= "\ufeff"
        for character in text
    )


def detect_language(text: str) -> Language:
    """Classify text as Arabic when it contains Arabic script, else English."""
    return Language.AR if contains_arabic_script(text) else Language.EN


def normalize_ar(text: str, mode: str | NormalizationMode = NormalizationMode.OFF) -> str:
    """Opt-in Arabic normalization for embeddings only; display text stays untouched."""
    normalized_mode = mode.value if isinstance(mode, NormalizationMode) else mode
    if normalized_mode not in MODES:
        raise ValueError(f"Unknown Arabic normalization mode: {normalized_mode}")
    if normalized_mode == NormalizationMode.OFF.value:
        return text
    table = (
        _AGGRESSIVE_TABLE
        if normalized_mode == NormalizationMode.AGGRESSIVE.value
        else _BASIC_TABLE
    )
    return _ARABIC_MARKS.sub("", text).translate(table)
