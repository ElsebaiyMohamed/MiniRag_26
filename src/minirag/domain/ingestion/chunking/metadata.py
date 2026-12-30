"""Intersect loader page/content ranges with an exact character window."""

from minirag.domain.ingestion.pagination import METADATA_DEFAULTS


def _copy(value):
    """Copy JSON-shaped metadata without shared mutable containers."""
    if isinstance(value, dict):
        return {key: _copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copy(item) for item in value]
    return value


def _unique(values):
    result = []
    for value in values:
        if value is not None and value not in result:
            result.append(value)
    return result


def _common(metadata, key):
    values = [item.get(key) for item in metadata]
    if all(value == values[0] for value in values):
        return _copy(values[0])
    return _copy(METADATA_DEFAULTS.get(key))


def _clip_page(document, local_start, local_end, file_start):
    original = document.metadata or {}
    spans = original.get("content_spans") or []
    # Copy only retained context. Entire page row/span lists can be large and
    # are replaced below by their intersections with this fragment.
    replaced = {"content_spans"}
    if spans or local_start != 0 or local_end != len(document.text):
        replaced.add("rows")
    metadata = _copy(METADATA_DEFAULTS)
    metadata.update(
        {key: _copy(value) for key, value in original.items() if key not in replaced}
    )
    clipped = []
    row_numbers = []
    selected_rows = []
    all_rows = original.get("rows") or []
    row_spans = [span for span in spans if span.get("row") is not None]
    # CSV retains blank records in rows; XLSX retains only rendered records.
    if original.get("sheet") is not None:
        row_values = dict(zip((span["row"] for span in row_spans), all_rows))
    else:
        first_row = original.get("row_start")
        row_values = (
            {first_row + index: row for index, row in enumerate(all_rows)}
            if isinstance(first_row, int)
            else {}
        )
    for span in spans:
        start, end = max(span["start"], local_start), min(span["end"], local_end)
        if start >= end:
            continue
        clipped.append(
            {**_copy(span), "start": start - local_start, "end": end - local_start}
        )
        row = span.get("row")
        if row is not None and row not in row_numbers:
            row_numbers.append(row)
            if row in row_values:
                selected_rows.append(_copy(row_values[row]))
    if spans:
        sections = _unique(span.get("section") for span in clipped)
        metadata.update(
            sections=sections,
            section=sections[0] if len(sections) == 1 else None,
            rows=selected_rows,
            row_start=min(row_numbers) if row_numbers else None,
            row_end=max(row_numbers) if row_numbers else None,
            row_count=len(row_numbers),
        )
    elif local_start != 0 or local_end != len(document.text):
        # Legacy/custom loaders without row spans cannot attribute partial rows.
        metadata.update(rows=[], row_start=None, row_end=None, row_count=None)
    fragment = document.text[local_start:local_end]
    metadata.update(
        content_spans=clipped,
        char_start=file_start,
        char_end=file_start + len(fragment),
        character_count=len(fragment),
        line_count=len(fragment.splitlines()),
    )
    return metadata


def chunk_metadata(pages, start, end, text):
    ranges = []
    content_spans = []
    for page_start, page_end, document in pages:
        left, right = max(start, page_start), min(end, page_end)
        local_start, local_end = left - page_start, right - page_start
        original = document.metadata or {}
        native_start = original.get("char_start")
        file_start = (
            native_start if isinstance(native_start, int) else page_start
        ) + local_start
        metadata = _clip_page(document, local_start, local_end, file_start)
        ranges.append(
            {
                "page": metadata["page"],
                "start": left - start,
                "end": right - start,
                "page_char_start": local_start,
                "page_char_end": local_end,
                "file_char_start": file_start,
                "file_char_end": file_start + right - left,
                "metadata": metadata,
            }
        )
        for span in metadata["content_spans"]:
            content_spans.append(
                {
                    "page": metadata["page"],
                    "sheet": metadata["sheet"],
                    "sheet_index": metadata["sheet_index"],
                    "chapter_index": metadata["chapter_index"],
                    "chapter_title": metadata["chapter_title"],
                    **_copy(span),
                    "start": span["start"] + left - start,
                    "end": span["end"] + left - start,
                }
            )
    fragments = [item["metadata"] for item in ranges]
    keys = dict.fromkeys(key for metadata in fragments for key in metadata)
    aggregated = {
        "page",
        "page_start",
        "page_end",
        "char_start",
        "char_end",
        "character_count",
        "line_count",
        "section",
        "sections",
        "rows",
        "row_start",
        "row_end",
        "row_count",
        "content_spans",
    }
    result = {key: _common(fragments, key) for key in keys if key not in aggregated}
    sections = _unique(
        section
        for metadata in fragments
        for section in (metadata["sections"] or [metadata["section"]])
    )
    page_numbers = [item["page"] for item in ranges if item["page"] is not None]
    result.update(
        page=page_numbers[0] if page_numbers else None,
        page_start=page_numbers[0] if page_numbers else None,
        page_end=page_numbers[-1] if page_numbers else None,
        char_start=ranges[0]["file_char_start"],
        char_end=ranges[-1]["file_char_end"],
        character_count=len(text),
        line_count=len(text.splitlines()),
        sections=sections,
        section=sections[0] if len(sections) == 1 else None,
        content_spans=content_spans,
        page_ranges=ranges,
        rows=[_copy(row) for metadata in fragments for row in metadata["rows"]],
    )
    # Row numbers are only comparable within one worksheet/column context.
    same_table = all(
        (item["sheet"], item["sheet_index"], item["columns"])
        == (fragments[0]["sheet"], fragments[0]["sheet_index"], fragments[0]["columns"])
        for item in fragments
    )
    starts = [item["row_start"] for item in fragments if item["row_start"] is not None]
    ends = [item["row_end"] for item in fragments if item["row_end"] is not None]
    result["row_start"] = min(starts) if starts and same_table else None
    result["row_end"] = max(ends) if ends and same_table else None
    counts = [item["row_count"] for item in fragments if item["row_count"] is not None]
    result["row_count"] = sum(counts) if counts else None
    if not same_table:
        result["rows"] = []  # Read each page range for rows from different tables.
    return result
