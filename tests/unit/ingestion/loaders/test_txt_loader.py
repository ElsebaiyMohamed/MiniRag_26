
from pathlib import Path

import pytest

from minirag.ingestion.loaders.txt import TxtLoader

TXT_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "docs"
    / "txt"
)

TXT_FIXTURES = sorted(TXT_FIXTURE_ROOT.rglob("*.txt"))


@pytest.mark.parametrize(
    "fixture_path",
    TXT_FIXTURES,
    ids=lambda path: path.relative_to(TXT_FIXTURE_ROOT).as_posix(),
)
def test_load_txt_fixture(fixture_path: Path) -> None:
    loader = TxtLoader()

    documents = loader.load(fixture_path)

    assert documents
    assert "".join(document.text for document in documents) == fixture_path.read_text(encoding="utf-8")
    for number, document in enumerate(documents):
        assert document.metadata["source"] == str(fixture_path.resolve())
        assert document.metadata["page"] == number
        assert document.metadata["total_pages"] == len(documents)


def test_empty_fixture_returns_empty_text() -> None:
    document = TxtLoader().load(TXT_FIXTURE_ROOT / "edge_cases" / "empty.txt")[0]

    assert document.text == ""


def test_utf8_bom_fixture_preserves_bom() -> None:
    document = TxtLoader().load(TXT_FIXTURE_ROOT / "edge_cases" / "utf8_bom.txt")[0]

    assert document.text.startswith("\ufeff")


def test_crlf_fixture_normalizes_line_endings() -> None:
    document = TxtLoader().load(
        TXT_FIXTURE_ROOT / "edge_cases" / "crlf_lines.txt"
    )[0]

    assert "CRLF-START\n" in document.text
    assert "First line.\nSecond line.\n" in document.text
    assert "\r" not in document.text


def test_no_trailing_newline_fixture_remains_without_newline() -> None:
    document = TxtLoader().load(
        TXT_FIXTURE_ROOT / "edge_cases" / "no_trailing_newline.txt"
    )[0]

    assert document.text
    assert not document.text.endswith(("\n", "\r"))


def test_long_single_line_fixture_remains_one_line() -> None:
    documents = TxtLoader().load(
        TXT_FIXTURE_ROOT / "edge_cases" / "long_single_line.txt"
    )

    text = "".join(document.text for document in documents)
    assert len(text) > 70_000
    assert "\n" not in text
    assert "\r" not in text
