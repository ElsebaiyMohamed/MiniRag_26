from application.use_cases.get_available_formats import (
    AvailableFormatsResult,
    DisabledFormat,
    GetAvailableFormats,
)


class FakeLoaderResolver:
    def supported_extensions(self) -> set[str]:
        return {".txt", ".md", ".markdown"}

    def disabled_extensions(self) -> dict[str, str]:
        return {
            ".pdf": "Missing optional dependency: pymupdf",
        }


def test_get_available_formats():
    use_case = GetAvailableFormats(
        loader_resolver=FakeLoaderResolver(),
    )

    result = use_case.execute()

    assert isinstance(result, AvailableFormatsResult)
    assert result.supported == [".markdown", ".md", ".txt"]
    assert result.disabled == [
        DisabledFormat(
            extension=".pdf",
            reason="Missing optional dependency: pymupdf",
        )
    ]
    assert result.not_implemented == [
        ".csv",
        ".docx",
        ".epub",
        ".xlsx",
    ]