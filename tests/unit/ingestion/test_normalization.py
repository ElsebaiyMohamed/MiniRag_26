import pytest

from minirag.ingestion.normalization import normalize_ar


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("off", "إِنَّ آلـةً أُخرىٰ"),
        ("basic", "ان الة اخرى"),
        ("aggressive", "ان اله اخري"),
    ],
)
def test_normalization_table(mode, expected):
    assert normalize_ar("إِنَّ آلـةً أُخرىٰ", mode) == expected
    assert normalize_ar(expected, mode) == expected
    assert normalize_ar("Engine P0300: 3.5 V\n🙂", mode) == "Engine P0300: 3.5 V\n🙂"


def test_normalization_rejects_unknown_mode():
    with pytest.raises(ValueError):
        normalize_ar("", "unknown")
