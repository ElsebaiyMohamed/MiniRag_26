from datetime import date, datetime, time
from pathlib import Path
from zipfile import BadZipFile, is_zipfile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from application.errors import DocumentLoadError

from .base import LoadedDocument


class XlsxLoader:
    """Load XLSX worksheets as independent, row-oriented documents."""

    extensions = (".xlsx",)
    mime_types = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    def __init__(
        self,
        rows_per_doc: int = 20,
        max_cells: int = 1_000_000,
        skip_hidden_sheets: bool = True,
    ):
        if rows_per_doc < 1:
            raise ValueError("rows_per_doc must be greater than zero")
        if max_cells < 1:
            raise ValueError("max_cells must be greater than zero")

        self.rows_per_doc = rows_per_doc
        self.max_cells = max_cells
        self.skip_hidden_sheets = skip_hidden_sheets

    @staticmethod
    def _format_value(value: object) -> str:
        if isinstance(value, (datetime, date, time)):
            return value.isoformat()
        return str(value)

    @classmethod
    def _is_empty_value(cls, value: object) -> bool:
        return value is None or (
            isinstance(value, str) and not value.strip()
        )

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

            column = (
                columns[index]
                if index < len(columns)
                else f"column_{index + 1}"
            )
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
        return all(
            XlsxLoader._is_empty_value(cell.value)
            for cell in row
        )

    @staticmethod
    def _build_document(
        rows: list[tuple[int, tuple]],
        columns: list[str],
        source: str,
        sheet: str,
    ) -> LoadedDocument | None:
        rendered_rows = [
            rendered
            for _, row in rows
            if (rendered := XlsxLoader._render_row(row, columns))
        ]
        if not rendered_rows:
            return None

        context = f"Sheet: {sheet}\nColumns: {', '.join(columns)}"
        return LoadedDocument(
            text=f"{context}\n\n" + "\n\n".join(rendered_rows),
            metadata={
                "source": source,
                "sheet": sheet,
                "row_start": rows[0][0],
                "row_end": rows[-1][0],
                "columns": columns,
            },
        )

    def _load_sheet(
        self,
        worksheet,
        source: str,
        cells_read: int,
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
            if len(batch) >= self.rows_per_doc:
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
            for worksheet in workbook.worksheets:
                if (
                    self.skip_hidden_sheets
                    and worksheet.sheet_state != "visible"
                ):
                    continue

                sheet_documents, cells_read = self._load_sheet(
                    worksheet,
                    source,
                    cells_read,
                )
                documents.extend(sheet_documents)
        except DocumentLoadError:
            raise
        except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
            raise DocumentLoadError(
                f"Unable to read XLSX workbook: {path}"
            ) from exc
        except Exception as exc:
            raise DocumentLoadError(
                f"Unable to read XLSX workbook: {path}"
            ) from exc
        finally:
            if workbook is not None:
                workbook.close()

        return documents
