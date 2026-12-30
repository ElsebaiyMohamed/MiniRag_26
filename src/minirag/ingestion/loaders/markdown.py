import re
from pathlib import Path

from charset_normalizer import from_bytes

from minirag.domain.ingestion.models import LoadedDocument
from minirag.domain.ingestion.pagination import (
    PageLayout,
    finalize_pages,
    paginate_spans,
)


class MarkdownLoader:
    extensions = (".md", ".markdown")
    mime_types = (
        "text/markdown",
        "text/x-markdown",
        "text/plain",
    )

    def __init__(self, page_layout: PageLayout | None = None):
        self.page_layout = page_layout or PageLayout()

    @staticmethod
    def _remove_yaml_front_matter(text: str) -> str:
        lines = text.splitlines(keepends=True)

        if not lines or lines[0].rstrip("\r\n") != "---":
            return text

        for index in range(1, len(lines)):
            delimiter = lines[index].rstrip("\r\n")

            if delimiter in ("---", "..."):
                return "".join(lines[index + 1 :])

        # No closing delimiter: preserve the original content.
        return text

    @staticmethod
    def _strip_html_comments(text: str) -> str:
        return re.sub(
            r"<!--.*?(?:-->|$)",
            "",
            text,
            flags=re.DOTALL,
        )

    def load(self, path: Path) -> list[LoadedDocument]:
        raw_content = path.read_bytes()

        if not raw_content:
            text = ""
        else:
            matches = list(from_bytes(raw_content))

            if not matches:
                raise UnicodeError(
                    f"Could not detect the encoding of Markdown file: {path}"
                )

            detected = matches[0]

            # Prefer Windows-1252 when it is a close match.
            # Some single-byte Western encodings are indistinguishable
            # from short samples, and charset-normalizer may rank
            # less common encodings above it.
            windows_1252 = next(
                (match for match in matches if match.encoding == "cp1252"),
                None,
            )

            if (
                windows_1252 is not None
                and windows_1252.chaos <= detected.chaos + 0.01
                and windows_1252.coherence >= detected.coherence - 0.10
            ):
                detected = windows_1252

            text = str(detected)
            text = text.removeprefix("\ufeff")

        # Normalize line endings across operating systems.
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        text = self._remove_yaml_front_matter(text)
        text = self._strip_html_comments(text)

        layout = self.page_layout
        spans = []
        headings = {}
        offset = 0
        fence = None
        for line in text.splitlines(keepends=True):
            fence_match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            if fence_match:
                marker = fence_match.group(1)
                if fence is None:
                    fence = marker
                elif marker[0] == fence[0] and len(marker) >= len(fence):
                    fence = None
            match = (
                re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
                if fence is None
                else None
            )
            if match:
                level = len(match.group(1))
                headings = {
                    key: value for key, value in headings.items() if key < level
                }
                headings[level] = match.group(2)
            section = " > ".join(headings[key] for key in sorted(headings)) or None
            spans.append(
                {"start": offset, "end": offset + len(line), "section": section}
            )
            offset += len(line)
        pages = paginate_spans(text, layout, spans, {"page_size": layout.metadata()})
        return finalize_pages(path, pages, layout=layout)
