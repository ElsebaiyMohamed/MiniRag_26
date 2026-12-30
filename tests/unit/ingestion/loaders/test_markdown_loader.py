from importlib.util import find_spec
from pathlib import Path

import pytest

from minirag.ingestion.loaders import (
    MarkdownLoader,
    create_default_loader_registry,
)

MARKDOWN_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "docs"
    / "markdown"
)

MARKDOWN_FIXTURES = sorted(MARKDOWN_FIXTURE_ROOT.rglob("*.md"))

@pytest.fixture
def loader():
    return MarkdownLoader()


@pytest.mark.parametrize("extension", [".md", ".markdown"])
def test_loads_markdown_extensions(loader, tmp_path, extension):
    path = tmp_path / f"document{extension}"
    path.write_text("# Heading\n\nMarkdown body.", encoding="utf-8")

    documents = loader.load(path)

    assert len(documents) == 1
    assert documents[0].text == "# Heading\n\nMarkdown body."
    assert documents[0].metadata["source"] == str(path.resolve())


@pytest.mark.parametrize(
    "fixture_path",
    MARKDOWN_FIXTURES,
    ids=lambda path: path.relative_to(MARKDOWN_FIXTURE_ROOT).as_posix(),
)
def test_loads_every_markdown_fixture(loader, fixture_path: Path):
    documents = loader.load(fixture_path)

    assert documents
    for number, document in enumerate(documents):
        assert isinstance(document.text, str)
        assert document.metadata["source"] == str(fixture_path.resolve())
        assert document.metadata["page"] == number
        assert document.metadata["total_pages"] == len(documents)

    if fixture_path.name != "empty.md":
        assert "".join(document.text for document in documents).strip()


def test_empty_markdown_fixture_returns_empty_text(loader):
    path = MARKDOWN_FIXTURE_ROOT / "edge_cases" / "empty.md"

    documents = loader.load(path)

    assert len(documents) == 1
    assert documents[0].text == ""


def test_html_comments_fixture_removes_comments(loader):
    path = (
        MARKDOWN_FIXTURE_ROOT
        / "edge_cases"
        / "html_comments_and_raw_html.md"
    )

    document = loader.load(path)[0]

    assert "<!--" not in document.text
    assert "-->" not in document.text
    assert document.text.strip()


def test_unclosed_fence_fixture_preserves_fence(loader):
    path = MARKDOWN_FIXTURE_ROOT / "edge_cases" / "unclosed_fence.md"

    document = loader.load(path)[0]

    assert "```" in document.text


def test_multilingual_fixture_preserves_arabic_and_english(loader):
    path = (
        MARKDOWN_FIXTURE_ROOT
        / "multilingual"
        / "arabic_and_english.md"
    )

    document = loader.load(path)[0]

    assert any("\u0600" <= char <= "\u06ff" for char in document.text)
    assert any("a" <= char.lower() <= "z" for char in document.text)


def test_tables_and_code_fixture_preserves_structure(loader):
    path = MARKDOWN_FIXTURE_ROOT / "small" / "tables_and_code.md"

    document = loader.load(path)[0]

    assert "|" in document.text
    assert "```" in document.text


def test_removes_yaml_front_matter(loader, tmp_path):
    content = (
        "---\n"
        "title: Example\n"
        "author: Test\n"
        "---\n"
        "# Actual content\n\n"
        "Keep this body unchanged.\n"
    )

    path = tmp_path / "frontmatter.md"
    path.write_text(content, encoding="utf-8")

    documents = loader.load(path)

    assert documents[0].text == (
        "# Actual content\n\n"
        "Keep this body unchanged.\n"
    )


def test_removes_yaml_front_matter_with_crlf(loader, tmp_path):
    content = (
        "---\r\n"
        "title: Example\r\n"
        "---\r\n"
        "# Body\r\n"
    )

    path = tmp_path / "windows.md"
    path.write_bytes(content.encode("utf-8"))

    documents = loader.load(path)

    assert documents[0].text == "# Body\n"

def test_does_not_remove_unclosed_front_matter(loader, tmp_path):
    content = "---\ntitle: Example\n# Body\n"

    path = tmp_path / "unclosed.md"
    path.write_text(content, encoding="utf-8")

    documents = loader.load(path)

    assert documents[0].text == content



def test_preserves_horizontal_rule_without_front_matter(loader, tmp_path):
    content = "# Heading\n\n---\n\nBody.\n"

    path = tmp_path / "horizontal-rule.md"
    path.write_text(content, encoding="utf-8")

    documents = loader.load(path)

    assert documents[0].text == content


def test_default_registry_registers_markdown_loader():
    registry = create_default_loader_registry()

    expected_extensions = {".txt", ".md", ".markdown", ".csv"}

    if find_spec("pymupdf") is not None:
        expected_extensions.add(".pdf")

    if find_spec("docx") is not None:
        expected_extensions.add(".docx")

    if find_spec("openpyxl") is not None:
        expected_extensions.add(".xlsx")

    if all(find_spec(module) is not None for module in ("ebooklib", "bs4", "lxml")):
        expected_extensions.add(".epub")

    assert registry.supported_extensions() == expected_extensions

    assert isinstance(
        registry.for_path(Path("document.md")),
        MarkdownLoader,
    )

    assert isinstance(
        registry.for_path(Path("document.markdown")),
        MarkdownLoader,
    )

def test_loads_utf8_with_bom(loader, tmp_path):
    content = "# UTF-8 Document\n\nContent with BOM."

    path = tmp_path / "utf8-bom.md"
    path.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))

    documents = loader.load(path)

    assert documents[0].text == content


def test_loads_windows_1252(loader, tmp_path):
    content = (
        "# Café Documentation\n\n"
        "The price is 10 € — déjà vu."
    )

    path = tmp_path / "windows-1252.md"
    path.write_bytes(content.encode("cp1252"))

    documents = loader.load(path)

    assert documents[0].text == content


def test_loads_latin1_compatible_content(loader, tmp_path):
    content = (
        "# Documentation\n\n"
        "Café, naïve, résumé, and jalapeño."
    )

    path = tmp_path / "latin1.md"
    path.write_bytes(content.encode("iso-8859-1"))

    documents = loader.load(path)

    assert documents[0].text == content


def test_loads_arabic_windows_1256(loader, tmp_path):
    content = (
        "# توثيق المشروع\n\n"
        "هذا مستند باللغة العربية يحتوي على معلومات "
        "حول المشروع وطريقة استخدامه والميزات المتاحة."
    )

    path = tmp_path / "arabic-1256.md"
    path.write_bytes(content.encode("cp1256"))

    documents = loader.load(path)

    assert documents[0].text == content
