# Loader pages and metadata

Every supported loader returns a list of `LoadedDocument(text, metadata)` objects,
one per page. Page numbers are zero-based. A page is either a native PDF/fixed-layout
EPUB page, a deterministic logical text page, or a group of spreadsheet data rows.
Logical pages are not guaranteed to match Word, browser, or printer pagination.

## Page layout

The fallback is A4 (210 × 297 mm), with 20 mm margins, a 2.125 mm character width,
and 5.14 mm line height: 80 characters per visual line and 50 visual lines per page.
`PAGE_WIDTH_MM`, `PAGE_HEIGHT_MM`, `PAGE_MARGIN_MM`, `PAGE_CHARACTER_WIDTH_MM`, and
`PAGE_LINE_HEIGHT_MM` configure this grid. Dimensions must exceed twice the margin;
spacing must be positive and all values finite. A tab counts as one character.
Long lines wrap for capacity counting without inserting line breaks into the text.
Existing newlines count as line endings; form feeds end a page and stay in its text.

- TXT and Markdown use this layout. TXT retains its existing UTF-8 decoding and
  universal newline handling. Markdown retains encoding detection, front-matter
  removal, HTML-comment removal and newline normalization. Pagination itself does
  not clean or rewrite text. Markdown ATX headings are recorded as section spans;
  headings inside fenced code blocks are ignored.
- PDF preserves every native page, including empty/image-only pages, and its
  dimensions. Extracted text is no longer stripped. No OCR is performed.
- DOCX preserves section dimensions, body paragraph/table order, explicit run
  page breaks and paragraph `page_break_before`. Text within each document section
  is paginated using the deterministic grid, with the configured margin and spacing.
  Original section margins are recorded. Heading changes do not force a new page;
  one page may contain several headings. Headers, footers and images remain excluded.
- EPUB follows spine order. XHTML viewport dimensions identify fixed-layout pages
  and are retained in pixels. Reflowable chapters use logical pages, starting a new
  page at each chapter. EPUB `epub:type="pagebreak"` markers become form feeds.
  CSS/font layout and print rendering are not simulated. Existing HTML sanitization,
  encryption rejection and decompression/extracted-text limits remain in place.
- CSV and XLSX use `CSV_ROWS_PER_PAGE` and `XLSX_ROWS_PER_PAGE`. When omitted,
  `CSV_ROWS_PER_DOC` and `XLSX_ROWS_PER_DOC` remain the fallback (20 by default).
  XLSX worksheets remain separate and explicit row print breaks are respected.
  Print settings and paper codes are retained; common paper sizes have dimensions,
  while unknown native codes have null dimensions instead of being replaced by A4.
  Spreadsheet pagination is by data rows, not by a printer's font or column scaling.
  Existing blank-cell/blank-worksheet handling and cached-formula behavior remain.

## Shared metadata schema

All formats emit the same top-level keys. Unavailable scalar values are `null`;
collections are empty lists/dictionaries. Each page owns its metadata independently.

| Keys | Meaning |
| --- | --- |
| `source`, `file_path`, `file_name`, `file_type`, `file_size_bytes` | Stored file identity, absolute path, extension, and on-disk byte size |
| `created_at`, `modified_at` | Filesystem UTC timestamps; creation is null when the platform does not expose birth time. These describe the stored copy, not necessarily the original upload |
| `title`, `author`, `language`, `subject`, `creator`, `producer`, `keywords`, `creationdate`, `moddate`, `book_title` | Available embedded document properties; embedded dates are distinct from filesystem dates |
| `total_pages`, `total_lines`, `total_characters`, `total_rows`, `total_sheets` | File totals repeated on every page. Text totals describe concatenated extracted text, not binary markup. Row totals describe CSV data records or included nonempty XLSX data rows; sheet count includes hidden/empty sheets |
| `page`, `page_start`, `page_end` | Zero-based page index; all three are equal for a loaded page |
| `page_size` | `width`, `height`, `unit` (`mm` or `px`), and `origin` (`native` or `fallback`) |
| `pagination` | `native`, `logical`, or `rows` |
| `line_count`, `character_count`, `char_start`, `char_end` | Extracted page counts and half-open offsets into concatenated file text |
| `section`, `sections` | Heading hierarchy/hierarchies on a page; singular section is null when several occur |
| `sheet`, `sheet_index`, `columns`, `rows`, `row_start`, `row_end`, `row_count` | Worksheet and tabular values. CSV rows are numbered from 1 after the header; XLSX uses original worksheet row numbers, including gaps. Header context remains in XLSX text |
| `chapter_index`, `chapter_title` | EPUB chapter identity; chapter index is zero-based |
| `content_spans` | Half-open page-local `start`/`end` offsets with section or row/column/sheet context. These support precise metadata slicing in downstream chunkers |
| `format_metadata` | Additional native properties (PDF metadata, DOCX section properties, XLSX print settings) |

Text extracted from uploaded content and all metadata remain untrusted input.
No database schema migration is needed because metadata is stored in the existing
JSON field. Existing stored chunks do not acquire this metadata automatically.

## Upgrade

Reprocess and reindex affected projects after this update or after changing page
layout/row limits. Use processing with `do_reset=1`, then indexing with `do_reset=1`.
Page boundaries and DOCX grouping have changed. The default chunker's separate
character-slicing change is tracked independently; this loader change does not
implement that new chunking algorithm.
