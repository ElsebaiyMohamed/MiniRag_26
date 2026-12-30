from datetime import date, datetime, time
from pathlib import Path
from xml.etree.ElementTree import iterparse
from zipfile import BadZipFile, is_zipfile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from minirag.application.errors import DocumentLoadError

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
)


def _print_metadata(workbook, worksheet, fallback, remaining_cells):
    """Read print settings omitted by openpyxl's streaming worksheet API."""
    settings = {}
    breaks = []
    cells = 0
    with workbook._archive.open(worksheet._worksheet_path) as stream:
        for _, element in iterparse(stream, events=("end",)):
            tag = element.tag.rsplit("}", 1)[-1]
            if tag == "c":
                cells += 1
                if cells > remaining_cells:
                    raise DocumentLoadError(
                        f"XLSX workbook exceeds the configured maximum of {remaining_cells} cells."
                    )
            if tag in {"pageSetup", "pageMargins"}:
                settings[tag] = dict(element.attrib)
            elif tag == "rowBreaks":
                breaks = [int(child.get("id")) for child in element if child.get("id")]
            # Keep break attributes until their parent has been consumed.
            if tag != "brk":
                element.clear()
    setup = settings.get("pageSetup", {})
    # ISO/ANSI codes from OOXML ST_PaperSize. Preserve unknown codes as native
    # values rather than inventing dimensions or silently replacing with A4.
    sizes = {
        "1": (215.9, 279.4),
        "5": (215.9, 355.6),
        "8": (297, 420),
        "9": (210, 297),
        "11": (148, 210),
    }
    code = setup.get("paperSize")
    size = fallback.metadata()
    if code:
        width, height = sizes.get(code, (None, None))
        if setup.get("orientation") == "landscape":
            width, height = height, width
        size = {"width": width, "height": height, "unit": "mm", "origin": "native"}
    return size, settings, set(breaks)


class XlsxLoader:
    """Load XLSX worksheets as independent, row-oriented documents."""

    extensions = (".xlsx",)
    mime_types = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",)

    def __init__(
        self,
        rows_per_doc: int = 20,
        max_cells: int = 1_000_000,
        skip_hidden_sheets: bool = True,
        rows_per_page: int | None = None,
        page_layout: PageLayout | None = None,
    ):
        if rows_per_doc < 1:
            raise ValueError("rows_per_doc must be greater than zero")
        if max_cells < 1:
            raise ValueError("max_cells must be greater than zero")

        self.rows_per_doc = rows_per_doc
        self.rows_per_page = rows_per_doc if rows_per_page is None else rows_per_page
        if self.rows_per_page < 1:
            raise ValueError("rows_per_page must be greater than zero")
        self.page_layout = page_layout or PageLayout()
        self.max_cells = max_cells
        self.skip_hidden_sheets = skip_hidden_sheets

    @staticmethod
    def _format_value(value: object) -> str:
        if isinstance(value, (datetime, date, time)):
            return value.isoformat()
        return str(value)

    @classmethod
    def _is_empty_value(cls, value: object) -> bool:
        return value is None or (isinstance(value, str) and not value.strip())

    @classmethod
    def _render_row(
        cls,
        row: tuple,
        columns: list[str],
    ) -> str:
        lines = []

        for index, cell in enumerate(row):
            value = cell.value
            if cls._is_empty_value(value):
                continue

            column = columns[index] if index < len(columns) else f"column_{index + 1}"
            lines.append(f"{column}: {cls._format_value(value)}")

        return "\n".join(lines)

    @classmethod
    def _columns_from_header(cls, header: tuple) -> list[str]:
        columns = []
        for index, cell in enumerate(header, start=1):
            value = cell.value
            if cls._is_empty_value(value):
                columns.append(f"column_{index}")
            else:
                columns.append(cls._format_value(value).strip())
        return columns

    @staticmethod
    def _is_empty_row(row: tuple) -> bool:
        return all(XlsxLoader._is_empty_value(cell.value) for cell in row)

    @staticmethod
    def _build_document(
        rows: list[tuple[int, tuple]],
        columns: list[str],
        source: str,
        sheet: str,
    ) -> LoadedDocument | None:
        context = f"Sheet: {sheet}\nColumns: {', '.join(columns)}"
        rendered_rows = []
        spans = [{"start": 0, "end": len(context), "sheet": sheet, "columns": columns}]
        offset = len(context)
        for number, row in rows:
            rendered = XlsxLoader._render_row(row, columns)
            if not rendered:
                continue
            rendered_rows.append("\n\n" + rendered)
            spans.append(
                {
                    "start": offset,
                    "end": offset + 2 + len(rendered),
                    "row": number,
                    "sheet": sheet,
                    "columns": columns,
                }
            )
            offset += 2 + len(rendered)
        if not rendered_rows:
            return None

        return LoadedDocument(
            text=context + "".join(rendered_rows),
            metadata={
                "source": source,
                "sheet": sheet,
                "row_start": rows[0][0],
                "row_end": rows[-1][0],
                "columns": columns,
                "row_count": len(rows),
                "rows": [
                    [
                        cell.value
                        if isinstance(cell.value, (str, int, float, bool))
                        or cell.value is None
                        else XlsxLoader._format_value(cell.value)
                        for cell in row
                    ]
                    for _, row in rows
                ],
                "content_spans": spans,
            },
        )

    def _load_sheet(
        self,
        worksheet,
        source: str,
        cells_read: int,
        row_breaks: set[int] | None = None,
    ) -> tuple[list[LoadedDocument], int]:
        documents: list[LoadedDocument] = []
        columns: list[str] | None = None
        batch: list[tuple[int, tuple]] = []

        def flush_batch() -> None:
            if not batch or columns is None:
                return
            document = self._build_document(
                batch,
                columns,
                source,
                worksheet.title,
            )
            if document is not None:
                documents.append(document)
            batch.clear()

        for row_number, row in enumerate(worksheet.iter_rows(), start=1):
            if row_breaks and row_number - 1 in row_breaks:
                flush_batch()
            cells_read += len(row)
            if cells_read > self.max_cells:
                raise DocumentLoadError(
                    "XLSX workbook exceeds the configured maximum of "
                    f"{self.max_cells} cells."
                )

            if columns is None:
                if self._is_empty_row(row):
                    continue
                columns = self._columns_from_header(row)
                continue

            if self._is_empty_row(row):
                continue

            batch.append((row_number, row))
            if len(batch) >= self.rows_per_page:
                flush_batch()

        flush_batch()
        return documents, cells_read

    def load(self, path: Path) -> list[LoadedDocument]:
        extension = path.suffix.lower()
        if extension in {".xls", ".xlsm"}:
            raise DocumentLoadError(
                f"Unsupported Excel format '{extension}'. "
                "Only non-macro-enabled .xlsx workbooks are supported."
            )
        if extension != ".xlsx":
            raise DocumentLoadError(
                f"Unsupported spreadsheet extension: {extension or '<none>'}. "
                "Only .xlsx workbooks are supported."
            )

        if not is_zipfile(path):
            raise DocumentLoadError(
                f"Invalid XLSX workbook or unsupported Excel format: {path}"
            )

        workbook = None
        documents: list[LoadedDocument] = []
        cells_read = 0
        source = str(path.resolve())

        try:
            workbook = load_workbook(
                path,
                read_only=True,
                data_only=True,
            )
            props = workbook.properties
            file_metadata = {
                "total_sheets": len(workbook.worksheets),
                "title": props.title,
                "author": props.creator,
                "subject": props.subject,
                "keywords": props.keywords,
                "language": props.language,
                "creationdate": props.created.isoformat() if props.created else None,
                "moddate": props.modified.isoformat() if props.modified else None,
            }
            for sheet_index, worksheet in enumerate(workbook.worksheets):
                if self.skip_hidden_sheets and worksheet.sheet_state != "visible":
                    continue

                page_size, print_settings, row_breaks = _print_metadata(
                    workbook, worksheet, self.page_layout, self.max_cells - cells_read
                )
                sheet_documents, cells_read = self._load_sheet(
                    worksheet,
                    source,
                    cells_read,
                    row_breaks,
                )
                for page in sheet_documents:
                    page.metadata.update(
                        sheet_index=sheet_index,
                        pagination="rows",
                        page_size=page_size,
                        format_metadata={
                            "print_settings": print_settings,
                            "row_breaks": sorted(row_breaks),
                        },
                    )
                documents.extend(sheet_documents)
        except DocumentLoadError:
            raise
        except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
            raise DocumentLoadError(f"Unable to read XLSX workbook: {path}") from exc
        except Exception as exc:
            raise DocumentLoadError(f"Unable to read XLSX workbook: {path}") from exc
        finally:
            if workbook is not None:
                workbook.close()

        return finalize_pages(
            path,
            documents,
            layout=self.page_layout,
            file_metadata={
                **file_metadata,
                "total_rows": sum(p.metadata["row_count"] for p in documents),
            },
        )
