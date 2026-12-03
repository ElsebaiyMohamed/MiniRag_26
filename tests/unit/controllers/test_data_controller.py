import os
from unittest.mock import MagicMock, patch

import pytest


from controllers.DataController import DataController
from ingestion.loaders import create_default_loader_registry
from models.enums import ResponseSignal


@pytest.fixture
def controller():
    """Instantiate DataController without triggering BaseController settings loading."""
    with patch('controllers.BaseController.BaseController.__init__', return_value=None):
        ctrl = DataController(
            loader_registry=create_default_loader_registry()
        )        # Settings normally injected by BaseController.__init__
        ctrl.app_settings = MagicMock()
        ctrl.app_settings.FILE_ALLOWED_EXTENTIONS = [
            "application/pdf",
            "text/plain",
            "text/markdown",
            "text/x-markdown",
        ]
        ctrl.app_settings.FILE_MAX_SIZE_IN_MB = 10
        yield ctrl


def _make_upload_file(filename, content_type, size):
    f = MagicMock()
    f.filename = filename
    f.content_type = content_type
    f.size = size
    return f


# ------------------------------------------------------------------- #
# validate()  -> content_type, then extension, then size
# ------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_validate_respects_pdf_extra_availability(controller):
    file = _make_upload_file("doc.pdf", "application/pdf", size=1024)

    is_valid, signal = await controller.validate(file)

    if ".pdf" in controller.loader_registry.supported_extensions():
        assert is_valid is True
        assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value
    else:
        assert is_valid is False
        assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value


@pytest.mark.asyncio
async def test_validate_accepts_allowed_txt(controller):
    file = _make_upload_file("notes.txt", "text/plain", size=512)
    is_valid, signal = await controller.validate(file)
    assert is_valid is True
    assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value

@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("document.md", "text/markdown"),
        ("document.md", "text/x-markdown"),
        ("document.md", "text/plain"),
        ("document.markdown", "text/markdown"),
        ("document.markdown", "text/x-markdown"),
    ],
)
async def test_validate_accepts_markdown(controller, filename, content_type):
    file = _make_upload_file(filename, content_type, size=1024)

    is_valid, signal = await controller.validate(file)

    assert is_valid is True
    assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value


@pytest.mark.asyncio
async def test_validate_rejects_disallowed_content_type(controller):
    file = _make_upload_file("doc.pdf", "application/x-msdownload", size=1024)
    is_valid, signal = await controller.validate(file)
    assert is_valid is False
    assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value


@pytest.mark.asyncio
async def test_validate_rejects_disallowed_extension(controller):
    # content_type is allowed, but extension is not .txt/.pdf -> still rejected
    file = _make_upload_file("malware.exe", "application/pdf", size=1024)
    is_valid, signal = await controller.validate(file)
    assert is_valid is False
    assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value


@pytest.mark.asyncio
async def test_validate_rejects_oversized_file(controller):
    # FILE_MAX_SIZE_IN_MB=10 -> max bytes = 10 * 1048576
    too_big = (10 * 1048576) + 1
    file = _make_upload_file("notes.txt", "text/plain", size=too_big)

    is_valid, signal = await controller.validate(file)

    assert is_valid is False
    assert signal == ResponseSignal.FILE_SIZE_EXCEEDED.value


# ------------------------------------------------------------------- #
# __cleaned_filename()  (private, accessed via name mangling)
# ------------------------------------------------------------------- #
def test_cleaned_filename_removes_special_chars(controller):
    cleaned = controller._DataController__cleaned_filename("my file (v2)!.txt")
    assert cleaned == "myfilev2.txt"


def test_cleaned_filename_keeps_dots_and_word_chars(controller):
    cleaned = controller._DataController__cleaned_filename("report_2024.pdf")
    assert cleaned == "report_2024.pdf"


# ------------------------------------------------------------------- #
# gen_unique_filename()  -> random prefix + '_' + cleaned name
# ------------------------------------------------------------------- #
def test_gen_unique_filename_no_collision(controller):
    controller._gen_rand_str = MagicMock(return_value="abc")
    controller.join_path = MagicMock(side_effect=lambda p, f: os.path.join(p, f))

    with patch("os.path.exists", return_value=False):
        result = controller.gen_unique_filename("mydoc.pdf", "/tmp/proj")

    assert result == "abc_mydoc.pdf"
    controller._gen_rand_str.assert_called_once_with(length=1)


def test_gen_unique_filename_increments_on_collision(controller):
    # first candidate collides -> prefix length grows and a new random string is drawn
    controller._gen_rand_str = MagicMock(side_effect=["a", "bb"])
    controller.join_path = MagicMock(side_effect=lambda p, f: os.path.join(p, f))

    with patch("os.path.exists", side_effect=[True, False]):
        result = controller.gen_unique_filename("doc.pdf", "/tmp/proj")

    assert result == "bb_doc.pdf"
    assert controller._gen_rand_str.call_count == 2

@pytest.mark.asyncio
async def test_validate_rejects_mismatched_pdf_mime_type(controller):
    file = _make_upload_file(
        "document.pdf",
        "text/plain",
        size=1024,
    )

    is_valid, signal = await controller.validate(file)

    assert is_valid is False
    assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value


@pytest.mark.asyncio
async def test_validate_rejects_mismatched_txt_mime_type(controller):
    file = _make_upload_file(
        "document.txt",
        "application/pdf",
        size=1024,
    )

    is_valid, signal = await controller.validate(file)

    assert is_valid is False
    assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value


@pytest.mark.asyncio
async def test_validate_accepts_uppercase_extension(controller):
    file = _make_upload_file(
        "document.TXT",
        "text/plain",
        size=1024,
    )

    is_valid, signal = await controller.validate(file)

    assert is_valid is True
    assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value



@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content_type",
    ["TEXT/PLAIN", "text/plain; charset=utf-8"],
)
async def test_validate_normalizes_mime_type_before_comparison(
    controller,
    content_type,
):
    file = _make_upload_file("notes.txt", content_type, size=1024)

    is_valid, signal = await controller.validate(file)

    assert is_valid is True
    assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value


@pytest.mark.asyncio
async def test_validate_accepts_file_at_exact_size_limit(controller):
    maximum_size = controller.app_settings.FILE_MAX_SIZE_IN_MB * controller.size_scale
    file = _make_upload_file("notes.txt", "text/plain", size=maximum_size)

    is_valid, signal = await controller.validate(file)

    assert is_valid is True
    assert signal == ResponseSignal.FILE_VALIDATED_SUCCESS.value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("notes.txt", None),
        ("", "text/plain"),
        (None, "text/plain"),
    ],
)
async def test_validate_rejects_missing_mime_type_or_filename(
    controller,
    filename,
    content_type,
):
    file = _make_upload_file(filename, content_type, size=1024)

    is_valid, signal = await controller.validate(file)

    assert is_valid is False
    assert signal == ResponseSignal.FILE_TYPE_NOT_SUPPORTED.value
