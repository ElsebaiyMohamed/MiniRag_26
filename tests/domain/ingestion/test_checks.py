import pytest

from minirag.domain.ingestion import (
    InvalidChunkParamsError,
    UnsafeAssetNameError,
    UnsupportedUploadTypeError,
    UploadTooLargeError,
    ensure_safe_asset_name,
    normalize_mime_type,
    sanitize_filename,
    validate_chunk_params,
    validate_upload_size,
    validate_upload_type,
)


@pytest.mark.parametrize(
    ("chunk_size", "overlap_size"),
    [(100, 0), (100, 20), (1, 0), (500, 499)],
)
def test_validate_chunk_params_accepts_valid_ranges(chunk_size, overlap_size):
    assert validate_chunk_params(chunk_size, overlap_size) == (chunk_size, overlap_size)


@pytest.mark.parametrize(
    ("chunk_size", "overlap_size"),
    [
        (None, 0),
        (10, None),
        (True, 0),
        (10, False),
        (0, 0),
        (-5, 0),
        (10, -1),
        (10, 10),
        (10, 11),
    ],
)
def test_validate_chunk_params_rejects_invalid_ranges(chunk_size, overlap_size):
    with pytest.raises(InvalidChunkParamsError):
        validate_chunk_params(chunk_size, overlap_size)


def test_normalize_mime_type_strips_parameters_and_lowercases():
    assert normalize_mime_type(" Text/Plain; charset=utf-8 ") == "text/plain"
    assert normalize_mime_type(None) == ""


@pytest.mark.parametrize(
    ("content_type", "loader_mimes", "allowed_mimes", "expected"),
    [
        ("text/plain", {"text/plain"}, {"text/plain"}, "text/plain"),
        (
            "TEXT/PLAIN; charset=utf-8",
            {"text/plain"},
            {"text/plain", "application/pdf"},
            "text/plain",
        ),
    ],
)
def test_validate_upload_type_accepts_allowed_mime(
    content_type, loader_mimes, allowed_mimes, expected
):
    assert validate_upload_type(content_type, loader_mimes, allowed_mimes) == expected


@pytest.mark.parametrize(
    ("content_type", "loader_mimes", "allowed_mimes"),
    [
        (None, {"text/plain"}, {"text/plain"}),
        ("application/pdf", {"text/plain"}, {"text/plain", "application/pdf"}),
        ("text/plain", {"text/plain"}, {"application/pdf"}),
    ],
)
def test_validate_upload_type_rejects_disallowed_mime(
    content_type, loader_mimes, allowed_mimes
):
    with pytest.raises(UnsupportedUploadTypeError):
        validate_upload_type(content_type, loader_mimes, allowed_mimes)


def test_validate_upload_size():
    validate_upload_size(1024, 1024)
    validate_upload_size(0, 1024)
    with pytest.raises(UploadTooLargeError):
        validate_upload_size(1025, 1024)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" report 2026.pdf ", "report2026.pdf"),
        ("../../secret!.txt", "....secret.txt"),
        ("ملف عربي.txt", "ملفعربي.txt"),
        ("a_b-c.md", "a_bc.md"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


@pytest.mark.parametrize("name", ["report.pdf", "a1_b2.txt", "ملف.md"])
def test_ensure_safe_asset_name_accepts_plain_names(name):
    assert ensure_safe_asset_name(name) == name


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "../secret.txt", "dir/file.txt", "dir\\file.txt", "a\x00b.txt"],
)
def test_ensure_safe_asset_name_rejects_unsafe_names(name):
    with pytest.raises(UnsafeAssetNameError):
        ensure_safe_asset_name(name)
