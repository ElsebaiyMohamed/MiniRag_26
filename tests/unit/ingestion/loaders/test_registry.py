from importlib.util import find_spec
from pathlib import Path

import pytest

from application.errors import UnsupportedUploadType
from ingestion.loaders import (
    LoaderRegistry,
    create_default_loader_registry,
)


class FakeLoader:
    def __init__(self, extensions, mime_types):
        self.extensions = extensions
        self.mime_types = mime_types

    def load(self, path: Path):
        return []


def test_register_and_lookup_loader():
    registry = LoaderRegistry()
    loader = FakeLoader(
        extensions=(".txt",),
        mime_types=("text/plain",),
    )

    registry.register(loader)

    assert registry.for_path(Path("document.txt")) is loader


def test_lookup_is_case_insensitive():
    registry = LoaderRegistry()
    loader = FakeLoader(
        extensions=(".pdf",),
        mime_types=("application/pdf",),
    )

    registry.register(loader)

    assert registry.for_path(Path("document.PDF")) is loader


def test_duplicate_extension_registration_raises_error():
    registry = LoaderRegistry()

    registry.register(
        FakeLoader((".txt",), ("text/plain",))
    )

    with pytest.raises(ValueError):
        registry.register(
            FakeLoader((".TXT",), ("text/plain",))
        )


def test_unknown_extension_raises_unsupported_file_type():
    registry = LoaderRegistry()

    with pytest.raises(UnsupportedUploadType):
        registry.for_path(Path("document.csv"))


def test_default_registry_reports_supported_and_disabled_extensions():
    registry = create_default_loader_registry()

    expected_supported = {".txt", ".md", ".markdown", ".csv"}
    expected_disabled = {
        ".xls": "Legacy XLS workbooks are not supported; convert to .xlsx.",
        ".xlsm": "Macro-enabled workbooks are not supported; save as .xlsx.",
    }

    if find_spec("docx") is not None:
        expected_supported.add(".docx")
    else:
        expected_disabled[".docx"] = (
            "Missing optional dependency: python-docx"
        )

    if find_spec("pymupdf") is not None:
        expected_supported.add(".pdf")
    else:
        expected_disabled[".pdf"] = "Missing optional dependency: pymupdf"

    if find_spec("openpyxl") is not None:
        expected_supported.add(".xlsx")
    else:
        expected_disabled[".xlsx"] = "Missing optional dependency: openpyxl"

    assert registry.supported_extensions() == expected_supported
    assert registry.disabled_extensions() == expected_disabled


def test_supported_mime_types():
    registry = create_default_loader_registry()

    expected_mime_types = {
        "text/plain",
        "text/markdown",
        "text/x-markdown",
        "text/csv",
        "application/vnd.ms-excel",
    }

    if find_spec("pymupdf") is not None:
        expected_mime_types.add("application/pdf")

    if find_spec("docx") is not None:
        expected_mime_types.add(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

    if find_spec("openpyxl") is not None:
        expected_mime_types.add(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    assert registry.supported_mime_types() == expected_mime_types


def test_default_registry_disables_docx_when_optional_dependency_is_missing(
    monkeypatch,
):
    from ingestion import loaders

    monkeypatch.setattr(loaders, "DocxLoader", None)

    registry = loaders.create_default_loader_registry()

    assert ".docx" not in registry.supported_extensions()
    assert registry.disabled_extensions()[".docx"] == (
        "Missing optional dependency: python-docx"
    )


def test_default_registry_disables_xlsx_when_optional_dependency_is_missing(
    monkeypatch,
):
    from ingestion import loaders

    monkeypatch.setattr(loaders, "XlsxLoader", None)

    registry = loaders.create_default_loader_registry()

    assert ".xlsx" not in registry.supported_extensions()
    assert registry.disabled_extensions()[".xlsx"] == (
        "Missing optional dependency: openpyxl"
    )


def test_default_registry_applies_xlsx_specific_settings():
    pytest.importorskip("openpyxl")
    registry = create_default_loader_registry(
        xlsx_rows_per_doc=7,
        xlsx_max_cells=1234,
        xlsx_skip_hidden_sheets=False,
    )

    loader = registry.for_path(Path("workbook.xlsx"))

    assert loader.rows_per_doc == 7
    assert loader.max_cells == 1234
    assert loader.skip_hidden_sheets is False
