import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.ingestion.loaders import (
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


def test_multi_extension_registration_is_atomic_on_existing_extension():
    registry = LoaderRegistry()
    existing_loader = FakeLoader((".txt",), ("text/plain",))
    registry.register(existing_loader)

    candidate = FakeLoader((".md", ".TXT"), ("text/markdown",))

    with pytest.raises(ValueError, match="already registered"):
        registry.register(candidate)

    assert registry.supported_extensions() == {".txt"}
    with pytest.raises(ApplicationError) as exc_info:
        registry.for_path(Path("document.md"))
    assert exc_info.value.code is ErrorCode.UNSUPPORTED_UPLOAD_TYPE


def test_registration_rejects_duplicate_extensions_within_one_loader():
    registry = LoaderRegistry()
    candidate = FakeLoader((".md", ".MD"), ("text/markdown",))

    with pytest.raises(ValueError, match="same extension twice"):
        registry.register(candidate)

    assert registry.supported_extensions() == set()


def test_registration_rejects_an_extension_marked_disabled():
    registry = LoaderRegistry()
    registry.mark_disabled(".pdf", "optional dependency missing")

    with pytest.raises(ValueError, match="disabled extension"):
        registry.register(FakeLoader((".PDF",), ("application/pdf",)))

    assert registry.supported_extensions() == set()


def test_unknown_extension_raises_unsupported_file_type():
    registry = LoaderRegistry()

    with pytest.raises(ApplicationError) as exc_info:
        registry.for_path(Path("document.csv"))
    assert exc_info.value.code is ErrorCode.UNSUPPORTED_UPLOAD_TYPE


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

    epub_dependencies = (
        ("bs4", "beautifulsoup4"),
        ("ebooklib", "ebooklib"),
        ("lxml", "lxml"),
    )
    missing_epub_dependencies = {
        package for module, package in epub_dependencies if find_spec(module) is None
    }
    if not missing_epub_dependencies:
        expected_supported.add(".epub")
    else:
        # Any missing dependency may be encountered first during import.
        reason = registry.disabled_extensions()[".epub"]
        assert reason in {
            f"Missing optional dependency: {package}"
            for package in missing_epub_dependencies
        }
        expected_disabled[".epub"] = reason

    assert registry.supported_extensions() == expected_supported
    assert registry.disabled_extensions() == expected_disabled


@pytest.mark.parametrize(
    "blocked_modules",
    [("lxml",), ("bs4",), ("ebooklib",), ("lxml", "bs4", "ebooklib")],
)
def test_epub_missing_dependencies_disable_loader_in_fresh_process(blocked_modules):
    dependencies = {"lxml": "lxml", "bs4": "beautifulsoup4", "ebooklib": "ebooklib"}
    missing_packages = {
        package
        for module, package in dependencies.items()
        if module in blocked_modules or find_spec(module) is None
    }
    # A fresh interpreter exercises import-time handling even when the parent
    # process has already imported the optional loaders with all extras installed.
    script = """
import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
# DOCX also requires lxml; isolate the EPUB dependency check from that loader.
sys.modules['docx'] = None
for module in json.loads(sys.argv[2]):
    sys.modules[module] = None

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.ingestion.loaders import create_default_loader_registry

registry = create_default_loader_registry()
assert {'.txt', '.csv', '.md', '.markdown'} <= registry.supported_extensions()
assert '.epub' not in registry.supported_extensions()
try:
    registry.for_path(Path('book.epub'))
except ApplicationError as exc:
    assert exc.code is ErrorCode.UNSUPPORTED_UPLOAD_TYPE
else:
    raise AssertionError('Disabled EPUB loader must reject lookup')
print(json.dumps(registry.disabled_extensions()['.epub']))
"""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(Path(__file__).resolve().parents[4] / "src"),
            json.dumps(blocked_modules),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) in {
        f"Missing optional dependency: {package}" for package in missing_packages
    }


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

    if all(find_spec(module) is not None for module in ("ebooklib", "bs4", "lxml")):
        expected_mime_types.add("application/epub+zip")

    assert registry.supported_mime_types() == expected_mime_types


def test_default_registry_disables_docx_when_optional_dependency_is_missing(
    monkeypatch,
):
    from minirag.ingestion import loaders

    monkeypatch.setattr(loaders, "DocxLoader", None)

    registry = loaders.create_default_loader_registry()

    assert ".docx" not in registry.supported_extensions()
    assert registry.disabled_extensions()[".docx"] == (
        "Missing optional dependency: python-docx"
    )


def test_default_registry_disables_xlsx_when_optional_dependency_is_missing(
    monkeypatch,
):
    from minirag.ingestion import loaders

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


def test_default_registry_disables_epub_when_optional_loader_is_unavailable(
    monkeypatch,
):
    from minirag.ingestion import loaders

    monkeypatch.setattr(loaders, "EpubLoader", None)

    registry = loaders.create_default_loader_registry()

    assert ".epub" not in registry.supported_extensions()
    assert registry.disabled_extensions()[".epub"].startswith(
        "Missing optional dependency:"
    )


def test_default_registry_applies_epub_character_limit():
    from minirag.ingestion import loaders

    if loaders.EpubLoader is None:
        pytest.skip("EPUB loader optional dependencies are not installed")

    registry = loaders.create_default_loader_registry(epub_max_chars=1234)

    assert registry.for_path(Path("book.epub")).max_chars == 1234
