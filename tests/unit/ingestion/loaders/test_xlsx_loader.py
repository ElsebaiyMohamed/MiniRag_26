import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

pytest.importorskip(
    "openpyxl",
    reason="XLSX loader tests require the optional 'xlsx' extra",
)

from openpyxl import Workbook

from minirag.application.errors import DocumentLoadError
from minirag.ingestion.loaders.xlsx import XlsxLoader


@pytest.fixture
def workbook_path(tmp_path: Path) -> Path:
    path = tmp_path / "workbook.xlsx"
    workbook = Workbook()

    first = workbook.active
    first.title = "Sales"
    first.append([None, None, None])
    first.append(["Region", "Revenue", "Report date"])
    first.append(["North", 125.5, date(2026, 1, 2)])
    first.append([None, None, None])
    first.append(["South", 200, datetime(2026, 2, 3, 14, 30)])

    second = workbook.create_sheet("Arabic")
    second.append(["الاسم", "الحالة"])
    second.append(["محمد", "مكتمل"])

    hidden = workbook.create_sheet("Hidden")
    hidden.append(["Secret"])
    hidden.append(["not indexed"])
    hidden.sheet_state = "hidden"

    merged = workbook.create_sheet("Merged")
    merged.append(["Title", "Detail"])
    merged.merge_cells("A2:B2")
    merged["A2"] = "Merged value"

    formulas = workbook.create_sheet("Formulas")
    formulas.append(["Input", "Calculated"])
    formulas.append([4, "=A2*2"])

    workbook.create_sheet("Empty")
    workbook.save(path)
    workbook.close()
    return path


def test_loads_each_sheet_with_header_and_row_metadata(workbook_path):
    documents = XlsxLoader(rows_per_doc=1).load(workbook_path)

    assert [document.metadata["sheet"] for document in documents] == [
        "Sales",
        "Sales",
        "Arabic",
        "Merged",
        "Formulas",
    ]

    sales_first, sales_second = documents[:2]
    expected = {
        "source": str(workbook_path.resolve()),
        "sheet": "Sales",
        "row_start": 3,
        "row_end": 3,
        "columns": ["Region", "Revenue", "Report date"],
    }
    assert {key: sales_first.metadata[key] for key in expected} == expected
    assert "Sheet: Sales" in sales_first.text
    assert "Columns: Region, Revenue, Report date" in sales_first.text
    assert "Region: North" in sales_first.text
    assert "Report date: 2026-01-02" in sales_first.text
    assert sales_second.metadata["row_start"] == 5
    assert sales_second.metadata["row_end"] == 5
    assert "Report date: 2026-02-03T14:30:00" in sales_second.text


def test_skips_hidden_sheets_by_default_and_can_include_them(workbook_path):
    default_documents = XlsxLoader().load(workbook_path)
    include_hidden_documents = XlsxLoader(
        skip_hidden_sheets=False
    ).load(workbook_path)

    assert "Hidden" not in {
        document.metadata["sheet"] for document in default_documents
    }
    assert "Hidden" in {
        document.metadata["sheet"] for document in include_hidden_documents
    }


def test_reads_arabic_content(workbook_path):
    documents = XlsxLoader().load(workbook_path)
    arabic = next(
        document for document in documents
        if document.metadata["sheet"] == "Arabic"
    )

    assert "الاسم: محمد" in arabic.text
    assert "الحالة: مكتمل" in arabic.text


def test_merged_cells_are_not_duplicated(workbook_path):
    documents = XlsxLoader().load(workbook_path)
    merged = next(
        document for document in documents
        if document.metadata["sheet"] == "Merged"
    )

    assert merged.text.count("Merged value") == 1
    assert "Detail:" not in merged.text


def test_formula_without_cached_value_is_empty_with_data_only_mode(workbook_path):
    documents = XlsxLoader().load(workbook_path)
    formula = next(
        document for document in documents
        if document.metadata["sheet"] == "Formulas"
    )

    assert "Input: 4" in formula.text
    assert "Calculated:" not in formula.text


def test_skips_empty_sheets_and_fully_empty_rows(workbook_path):
    documents = XlsxLoader(rows_per_doc=20).load(workbook_path)

    assert "Empty" not in {
        document.metadata["sheet"] for document in documents
    }
    sales = [
        document for document in documents
        if document.metadata["sheet"] == "Sales"
    ]
    assert len(sales) == 1
    assert "row_start" in sales[0].metadata
    assert sales[0].metadata["row_start"] == 3
    assert sales[0].metadata["row_end"] == 5
    assert "South" in sales[0].text


def test_enforces_maximum_cells(workbook_path):
    with pytest.raises(DocumentLoadError, match="maximum of 5 cells"):
        XlsxLoader(max_cells=5).load(workbook_path)


def test_rejects_legacy_and_macro_enabled_workbooks(tmp_path):
    for extension in (".xls", ".xlsm"):
        path = tmp_path / f"workbook{extension}"
        path.write_bytes(b"not an xlsx")

        with pytest.raises(
            DocumentLoadError,
            match=r"Only non-macro-enabled \.xlsx workbooks are supported",
        ):
            XlsxLoader().load(path)


def test_rejects_invalid_xlsx_package(tmp_path):
    path = tmp_path / "invalid.xlsx"
    path.write_bytes(b"not a workbook")

    with pytest.raises(DocumentLoadError, match="Invalid XLSX workbook"):
        XlsxLoader().load(path)


def test_rejects_invalid_configuration():
    with pytest.raises(ValueError, match="rows_per_doc"):
        XlsxLoader(rows_per_doc=0)
    with pytest.raises(ValueError, match="max_cells"):
        XlsxLoader(max_cells=0)


def test_uses_cached_formula_results_when_present(tmp_path):
    path = tmp_path / "cached_formula.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["Input", "Calculated"])
    worksheet.append([4, "=A2*2"])
    workbook.save(path)
    workbook.close()

    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", namespace)
    temporary_path = tmp_path / "cached_formula_rewritten.xlsx"
    with ZipFile(path, "r") as source, ZipFile(
        temporary_path, "w", ZIP_DEFLATED
    ) as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                root = ET.fromstring(content)
                value = root.find(f".//{{{namespace}}}c[@r='B2']/{{{namespace}}}v")
                assert value is not None
                value.text = "8"
                content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            target.writestr(item, content)

    documents = XlsxLoader().load(temporary_path)

    assert "Calculated: 8" in documents[0].text


def test_groups_rows_into_documents_at_configured_batch_size(tmp_path: Path):
    path = tmp_path / "batched_rows.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Records"
    worksheet.append(["ID", "Value"])
    worksheet.append([1, "one"])
    worksheet.append([2, "two"])
    worksheet.append([None, None])
    worksheet.append([3, "three"])
    worksheet.append([4, "four"])
    worksheet.append([5, "five"])
    workbook.save(path)
    workbook.close()

    documents = XlsxLoader(rows_per_doc=2).load(path)

    assert [document.metadata["row_start"] for document in documents] == [
        2,
        5,
        7,
    ]
    assert [document.metadata["row_end"] for document in documents] == [
        3,
        6,
        7,
    ]
    assert [document.text.count("ID:") for document in documents] == [2, 2, 1]
    assert "ID: 1" in documents[0].text
    assert "ID: 2" in documents[0].text
    assert "ID: 3" in documents[1].text
    assert "ID: 4" in documents[1].text
    assert "ID: 5" in documents[2].text


def test_preserves_print_size_breaks_and_exact_row_spans(tmp_path):
    from openpyxl.worksheet.pagebreak import Break

    from minirag.ingestion.loaders.pagination import PageLayout

    path = tmp_path / "printed.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.page_setup.paperSize = sheet.PAPERSIZE_LETTER
    sheet.page_setup.orientation = "landscape"
    sheet.append(["Name"])
    sheet.append(["First"])
    sheet.append(["Second"])
    sheet.append(["Third"])
    sheet.row_breaks.append(Break(id=2))
    workbook.save(path)
    workbook.close()
    pages = XlsxLoader(rows_per_page=20, page_layout=PageLayout(100, 120, 0)).load(path)
    assert [p.metadata["row_start"] for p in pages] == [2, 3]
    assert pages[0].metadata["page_size"] == {
        "width": 279.4, "height": 215.9, "unit": "mm", "origin": "native",
    }
    span = pages[1].metadata["content_spans"][1]
    assert span["row"] == 3
    assert pages[1].text[span["start"]:span["end"]] == "\n\nName: Second"
    assert pages[0].metadata["total_rows"] == 3
