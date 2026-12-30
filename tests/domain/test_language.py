import pytest

from minirag.domain.language import (
    MODES,
    Language,
    NormalizationMode,
    Text,
    contains_arabic_script,
    detect_language,
    normalize_ar,
)


def test_text_selects_requested_language() -> None:
    label = Text(en="Hello", ar="مرحبا")
    assert label.in_language(Language.EN) == "Hello"
    assert label.in_language(Language.AR) == "مرحبا"


@pytest.mark.parametrize(
    ("sample", "expected"),
    [
        ("Brake fluid check", False),
        ("فحص زيت الفرامل", True),
        ("Engine oil زيت المحرك", True),
        ("", False),
        ("12345 !@#", False),
    ],
)
def test_arabic_script_detection(sample: str, expected: bool) -> None:
    assert contains_arabic_script(sample) is expected
    assert detect_language(sample) is (Language.AR if expected else Language.EN)


def test_modes_match_normalization_enum() -> None:
    assert MODES == ("off", "basic", "aggressive")
    assert normalize_ar("أحمدُ", NormalizationMode.OFF) == "أحمدُ"
    assert normalize_ar("أحمدُ", NormalizationMode.BASIC) == "احمد"
    assert normalize_ar("مدرسةٌ على", NormalizationMode.AGGRESSIVE) == "مدرسه علي"


def test_normalize_ar_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="Unknown Arabic normalization mode"):
        normalize_ar("نص", "invalid")
