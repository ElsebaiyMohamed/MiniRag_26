import re
from collections.abc import Set as AbstractSet

from minirag.domain.ingestion.errors import (
    InvalidChunkParamsError,
    UnsafeAssetNameError,
    UnsupportedUploadTypeError,
    UploadTooLargeError,
)


def validate_chunk_params(
    chunk_size: int | None,
    overlap_size: int | None,
) -> tuple[int, int]:
    """Validate chunk size and overlap invariants and return normalized integers."""
    if (
        chunk_size is None
        or overlap_size is None
        or isinstance(chunk_size, bool)
        or isinstance(overlap_size, bool)
        or chunk_size <= 0
        or overlap_size < 0
        or overlap_size >= chunk_size
    ):
        raise InvalidChunkParamsError(
            "Chunk size must be positive and overlap size must be between 0 and chunk size."
        )
    return chunk_size, overlap_size


def normalize_mime_type(content_type: str | None) -> str:
    """Strip parameters and normalize a MIME content-type string."""
    return (content_type or "").split(";")[0].strip().lower()


def validate_upload_type(
    content_type: str | None,
    loader_mime_types: AbstractSet[str],
    allowed_mime_types: AbstractSet[str],
) -> str:
    """Ensure the upload MIME type is supported by both the loader and policy."""
    mime_type = normalize_mime_type(content_type)
    normalized_loader = {value.lower() for value in loader_mime_types}
    normalized_allowed = {value.lower() for value in allowed_mime_types}
    if mime_type not in normalized_loader or mime_type not in normalized_allowed:
        raise UnsupportedUploadTypeError(mime_type)
    return mime_type


def validate_upload_size(size_bytes: int, max_size_bytes: int) -> None:
    """Ensure the uploaded file size does not exceed the configured maximum."""
    if size_bytes > max_size_bytes:
        raise UploadTooLargeError(max_size_bytes)


def sanitize_filename(original_filename: str) -> str:
    """Strip unsupported characters while keeping word characters and dots."""
    return re.sub(
        r"[^\w.]",
        "",
        original_filename.strip(),
    ).replace(" ", "_")


def ensure_safe_asset_name(filename: str) -> str:
    """Reject empty names, null bytes, traversal segments, and path separators."""
    if (
        not filename
        or "\x00" in filename
        or filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
    ):
        raise UnsafeAssetNameError(f"Unsafe asset filename: {filename!r}")
    return filename
