import csv
import io
from pathlib import Path

from charset_normalizer import from_bytes

from minirag.application.errors import DocumentLoadError

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
)


class CsvLoader:
    extensions = (".csv",)
    mime_types = (
        "text/csv",
        "application/vnd.ms-excel",
        "text/plain",
    )

    SAMPLE_SIZE = 64 * 1024

    def __init__(
        self,
        rows_per_doc: int = 20,
        max_rows: int = 100_000,
        rows_per_page: int | None = None,
        page_layout: PageLayout | None = None,
    ):
        if rows_per_doc < 1:
            raise ValueError("rows_per_doc must be greater than zero")
        if max_rows < 1:
            raise ValueError("max_rows must be greater than zero")

        self.rows_per_doc = rows_per_doc
        self.rows_per_page = rows_per_doc if rows_per_page is None else rows_per_page
        if self.rows_per_page < 1:
            raise ValueError("rows_per_page must be greater than zero")
        self.max_rows = max_rows
        self.page_layout = page_layout or PageLayout()

    @staticmethod
    def _detect_encoding(sample: bytes) -> str:
        if not sample:
            return "utf-8-sig"

        # UTF-8 may end in the middle of a multibyte character because
        # encoding detection reads only a bounded sample.
        for trailing_bytes in range(min(4, len(sample)) + 1):
            candidate = (
                sample if trailing_bytes == 0 else sample[:-trailing_bytes]
            )
            try:
                candidate.decode("utf-8-sig")
                return "utf-8-sig"
            except UnicodeDecodeError:
                continue

        matches = list(from_bytes(sample))
        if not matches:
            raise DocumentLoadError(
                "Could not detect a supported encoding for the CSV file."
            )

        detected = matches[0]

        # Keep the Markdown loader's existing Windows-1252 preference.
        windows_1252 = next(
            (match for match in matches if match.encoding == "cp1252"),
            None,
        )

        if (
            windows_1252 is not None
            and windows_1252.chaos <= detected.chaos + 0.01
            and windows_1252.coherence >= detected.coherence - 0.10
        ):
            detected = windows_1252

        return detected.encoding

    @staticmethod
    def _render_row(row: list[str], columns: list[str]) -> str:
        lines = []

        for index, value in enumerate(row):
            if not value.strip():
                continue

            column = (
                columns[index]
                if index < len(columns)
                else f"column_{index + 1}"
            )
            lines.append(f"{column}: {value}")

        return "\n".join(lines)

    def _build_document(
        self,
        rows: list[tuple[int, list[str]]],
        columns: list[str],
        source: str,
    ) -> LoadedDocument | None:
        rendered_rows = []
        spans = []
        offset = 0
        for number, row in rows:
            rendered = self._render_row(row, columns)
            if not rendered:
                continue
            prefix = "\n\n" if rendered_rows else ""
            rendered_rows.append(prefix + rendered)
            spans.append({"start": offset, "end": offset + len(prefix + rendered),
                          "row": number, "columns": columns})
            offset += len(prefix + rendered)

        if not rendered_rows:
            return None

        return LoadedDocument(
            text="".join(rendered_rows),
            metadata={
                "source": source,
                "row_start": rows[0][0],
                "row_end": rows[-1][0],
                "columns": columns,
                "rows": [row for _, row in rows],
                "row_count": len(rows),
                "content_spans": spans,
                "pagination": "rows",
                "page_size": self.page_layout.metadata(),
            },
        )

    def load(self, path: Path) -> list[LoadedDocument]:
        documents = []
        columns = []
        row_number = 0

        try:
            with path.open("rb") as raw_file:
                sample = raw_file.read(self.SAMPLE_SIZE)
                encoding = self._detect_encoding(sample)

                # Ignore only a possible incomplete character at the
                # sample boundary. The actual stream remains strict.
                sample_text = sample.decode(encoding, errors="ignore")

                try:
                    dialect = csv.Sniffer().sniff(
                        sample_text,
                        delimiters=",;\t",
                    )
                except csv.Error:
                    dialect = csv.excel

                raw_file.seek(0)

                with io.TextIOWrapper(
                    raw_file,
                    encoding=encoding,
                    errors="strict",
                    newline="",
                ) as stream:
                    reader = csv.reader(
                        stream,
                        dialect=dialect,
                        strict=True,
                    )

                    header = next(reader, None)
                    if header is None:
                        return []

                    columns = [
                        name if name.strip() else f"column_{index + 1}"
                        for index, name in enumerate(header)
                    ]

                    batch: list[tuple[int, list[str]]] = []
                    for row_number, row in enumerate(reader, start=1):
                        if row_number > self.max_rows:
                            raise DocumentLoadError(
                                "CSV file exceeds the configured maximum "
                                f"of {self.max_rows} data rows."
                            )

                        batch.append((row_number, row))

                        if len(batch) == self.rows_per_page:
                            document = self._build_document(
                                batch,
                                columns,
                                str(path),
                            )
                            if document is not None:
                                documents.append(document)
                            batch = []

                    if batch:
                        document = self._build_document(
                            batch,
                            columns,
                            str(path),
                        )
                        if document is not None:
                            documents.append(document)

        except DocumentLoadError:
            raise
        except UnicodeDecodeError as exc:
            raise DocumentLoadError(
                f"CSV file contains invalid data for encoding '{encoding}'."
            ) from exc
        except csv.Error as exc:
            raise DocumentLoadError(
                f"CSV file is malformed: {exc}"
            ) from exc

        return finalize_pages(
            path, documents,
            file_metadata={"columns": columns, "total_rows": row_number},
            layout=self.page_layout,
        )
