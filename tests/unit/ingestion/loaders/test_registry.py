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

    if find_spec("pymupdf") is not None:
        expected_supported.add(".pdf")
        assert registry.disabled_extensions() == {}
    else:
        assert registry.disabled_extensions() == {
            ".pdf": "Missing optional dependency: pymupdf"
        }

    assert registry.supported_extensions() == expected_supported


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

    assert registry.supported_mime_types() == expected_mime_types