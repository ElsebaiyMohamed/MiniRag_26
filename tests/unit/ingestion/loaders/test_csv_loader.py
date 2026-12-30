
from pathlib import Path

import pytest

from minirag.application.errors import DocumentLoadError
from minirag.ingestion.loaders.csv import CsvLoader


def write_csv(path: Path, content: str, encoding: str = "utf-8") -> Path:
    path.write_text(content, encoding=encoding, newline="")
    return path


@pytest.mark.parametrize(
    ("delimiter", "content"),
    [
        (",", "product,price\nKeyboard,50\nMouse,25\n"),
        (";", "product;price\nKeyboard;50\nMouse;25\n"),
        ("\t", "product\tprice\nKeyboard\t50\nMouse\t25\n"),
    ],
)
def test_detects_csv_delimiter(
    tmp_path: Path,
    delimiter: str,
    content: str,
) -> None:
    path = write_csv(tmp_path / "products.csv", content)

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "product: Keyboard" in documents[0].text
    assert "price: 50" in documents[0].text
    assert "product: Mouse" in documents[0].text


def test_quoted_field_with_newline_is_preserved(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "quoted.csv",
        'id,description\n1,"First line\nSecond line"\n',
    )

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "description: First line\nSecond line" in documents[0].text


def test_utf8_bom_and_arabic_content(tmp_path: Path) -> None:
    path = tmp_path / "arabic.csv"
    path.write_bytes(
        "\ufeffالمنتج,السعر\nلوحة مفاتيح,٥٠\n".encode("utf-8")
    )

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "المنتج: لوحة مفاتيح" in documents[0].text
    assert "السعر: ٥٠" in documents[0].text
    assert documents[0].metadata["columns"] == ["المنتج", "السعر"]


def test_empty_cells_are_skipped(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "empty_cells.csv",
        "name,price,category\nKeyboard,,Hardware\n",
    )

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "name: Keyboard" in documents[0].text
    assert "category: Hardware" in documents[0].text
    assert "price:" not in documents[0].text


def test_header_only_file_returns_no_documents(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "header_only.csv", "name,price\n")

    assert CsvLoader().load(path) == []


def test_ragged_rows_use_available_columns_and_fallback_names(
    tmp_path: Path,
) -> None:
    path = write_csv(
        tmp_path / "ragged.csv",
        "name,price\nKeyboard\nMouse,25,Extra value\n",
    )

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "name: Keyboard" in documents[0].text
    assert "price: 25" in documents[0].text
    assert "column_3: Extra value" in documents[0].text


def test_rows_are_grouped_with_metadata(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "grouped.csv",
        "product,price\nA,10\nB,20\nC,30\nD,40\nE,50\n",
    )

    documents = CsvLoader(rows_per_doc=2).load(path)

    assert len(documents) == 3

    expected = {
        "source": str(path),
        "row_start": 1,
        "row_end": 2,
        "columns": ["product", "price"],
    }
    assert {key: documents[0].metadata[key] for key in expected} == expected
    assert documents[1].metadata["row_start"] == 3
    assert documents[1].metadata["row_end"] == 4
    assert documents[2].metadata["row_start"] == 5
    assert documents[2].metadata["row_end"] == 5


def test_max_rows_limit_raises_clear_error(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "too_large.csv",
        "name\nA\nB\nC\n",
    )

    with pytest.raises(DocumentLoadError, match="maximum.*2 data rows"):
        CsvLoader(max_rows=2).load(path)


def test_malformed_csv_raises_clear_error(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "malformed.csv",
        'name,description\nA,"unterminated field\n',
    )

    with pytest.raises(DocumentLoadError, match="malformed"):
        CsvLoader().load(path)


def test_blank_header_uses_fallback_column_name(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "blank_header.csv",
        ",price\nKeyboard,50\n",
    )

    documents = CsvLoader().load(path)

    assert documents[0].metadata["columns"] == ["column_1", "price"]
    assert "column_1: Keyboard" in documents[0].text

def test_cp1252_encoding_fallback(tmp_path: Path) -> None:
    path = tmp_path / "cp1252.csv"
    path.write_bytes(
        b"name,description\nCafe,Cr\xe8me br\xfbl\xe9e\n"
    )

    documents = CsvLoader().load(path)

    assert len(documents) == 1
    assert "description: Crème brûlée" in documents[0].text
