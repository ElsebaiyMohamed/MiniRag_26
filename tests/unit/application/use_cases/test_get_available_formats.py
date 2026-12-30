from minirag.application.use_cases.get_available_formats import (
    AvailableFormatsResult,
    DisabledFormat,
    GetAvailableFormats,
)


class FakeLoaderResolver:
    def supported_extensions(self) -> set[str]:
        return {".txt", ".md", ".markdown"}

    def disabled_extensions(self) -> dict[str, str]:
        return {
            ".docx": "Missing optional dependency: python-docx",
            ".epub": "Missing optional dependency: ebooklib",
            ".pdf": "Missing optional dependency: pymupdf",
            ".xls": "Legacy XLS workbooks are not supported; convert to .xlsx.",
            ".xlsm": "Macro-enabled workbooks are not supported; save as .xlsx.",
        }


def test_get_available_formats():
    use_case = GetAvailableFormats(
        loader_resolver=FakeLoaderResolver(),
    )

    result = use_case.execute()

    assert isinstance(result, AvailableFormatsResult)
    assert result.supported == (".markdown", ".md", ".txt")
    assert result.disabled == (
        DisabledFormat(
            extension=".docx",
            reason="Missing optional dependency: python-docx",
        ),
        DisabledFormat(
            extension=".epub",
            reason="Missing optional dependency: ebooklib",
        ),
        DisabledFormat(
            extension=".pdf",
            reason="Missing optional dependency: pymupdf",
        ),
        DisabledFormat(
            extension=".xls",
            reason="Legacy XLS workbooks are not supported; convert to .xlsx.",
        ),
        DisabledFormat(
            extension=".xlsm",
            reason="Macro-enabled workbooks are not supported; save as .xlsx.",
        ),
    )
    assert result.not_implemented == ()
