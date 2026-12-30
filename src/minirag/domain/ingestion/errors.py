class IngestionRuleError(Exception):
    """Base exception for pure ingestion domain rule violations."""


class InvalidChunkParamsError(IngestionRuleError):
    """Raised when chunk size or overlap parameters violate invariants."""


class UnsupportedUploadTypeError(IngestionRuleError):
    """Raised when an upload MIME type is unsupported or disallowed."""

    def __init__(self, mime_type: str) -> None:
        self.mime_type = mime_type
        super().__init__(
            f"Unsupported file or MIME type: {mime_type or 'unknown'}"
        )


class UploadTooLargeError(IngestionRuleError):
    """Raised when an uploaded file exceeds the configured size limit."""

    def __init__(self, max_size_bytes: int) -> None:
        self.max_size_bytes = max_size_bytes
        super().__init__(
            f"Uploaded file exceeds the maximum size of {max_size_bytes} bytes."
        )


class UnsafeAssetNameError(IngestionRuleError):
    """Raised when an asset filename is empty or attempts path traversal."""
