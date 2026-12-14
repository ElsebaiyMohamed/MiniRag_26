# Default character chunker

The factory also provides an opt-in [recursive EN/AR strategy](RecursiveChunking.md)
that shares the metadata contract below. This page describes exact default windows.

The `default` strategy slices loaded text exactly as supplied. It preserves spaces,
blank lines, tabs, carriage returns, form feeds, and Unicode without adding separators
between pages. Loader extraction and cleanup happen before chunking; see
[Loader pages](LoaderPages.md).

For each consecutive file, windows start at 0 and advance by
`chunk_size - chunk_overlap`. Each window contains at most `chunk_size` Python
Unicode characters (code points, not bytes, tokens, or grapheme clusters). A word,
CRLF pair, or combining sequence may be cut. The last window stops at the end of
the file; no extra window containing only overlap is emitted. Whitespace-only
text produces chunks; truly empty text does not.

Example: `abcdefghij`, size 5, overlap 2 produces `abcde`, `defgh`, `ghij`.
With overlap 0, concatenating chunks reconstructs the loaded text. With overlap,
keep the first chunk and remove exactly `chunk_overlap` characters from the front
of each later chunk to reconstruct each file.

Pages, sections, sheets, and chapters may share a chunk. Their boundaries do not
change window sizes or overlap. Existing spreadsheet headers in loaded text remain
where the loader placed them; the chunker never repeats or removes headers.
Different files never share chunks or overlap. File identity uses `source`, falling
back to `file_path`; documents without either are processed separately because
there is no safe way to infer a shared file. Input order is preserved, and chunk
`order` starts at 1 across the entire call.

`chunk_size` must be a positive integer and `0 <= chunk_overlap < chunk_size`.
The HTTP request calls overlap `overlap_size`. `EMBED_MAX_TOKENS` and Python
`max_tokens` constructor/factory arguments remain accepted for compatibility but
have no effect on default chunking. Choose a character size appropriate for the
embedding provider; this chunker does not guarantee provider token limits.

## Metadata contract

Every chunk includes the shared loader metadata keys plus `page_ranges`.
File-wide facts remain available, including file totals. Mutable metadata is copied
independently for each chunk and each page range.

| Field | Meaning |
| --- | --- |
| `page_start`, `page_end` | First and last contributing zero-based page; empty pages contribute no text |
| `page` | Deprecated alias for `page_start`, retained for one release |
| `char_start`, `char_end` | Half-open file-text offsets of the chunk, including overlap |
| `character_count`, `line_count` | Counts for this chunk's exact text |
| `section`, `sections` | Only intersecting sections; singular value is null when multiple sections contribute |
| `sheet`, `sheet_index`, `chapter_index`, `chapter_title`, `page_size`, `pagination`, `columns`, `format_metadata` | Common values across contributing fragments; conflicting values become null/empty. Exact values remain in each page range |
| `rows`, `row_start`, `row_end`, `row_count` | Only rows whose content spans intersect the chunk. Row values provide whole-record context even if the chunk contains part of that row. Across different sheets/column layouts, top-level rows are empty and row bounds null; use page ranges. Row count sums contributing rows |
| `content_spans` | Intersecting loader spans clipped to chunk-local half-open `start`/`end`, with page, sheet and chapter attribution |
| `page_ranges` | Ordered exact fragments, described below |

Each `page_ranges` entry has:

- `page`: original zero-based page number.
- `start`, `end`: half-open offsets within the chunk text.
- `page_char_start`, `page_char_end`: half-open offsets within the original page.
- `file_char_start`, `file_char_end`: half-open offsets within the loaded file text.
- `metadata`: independent metadata for this fragment, preserving native page and
  format context. Its counts, section/row lists, and `content_spans` describe only
  the fragment; those spans use fragment-local offsets. File totals remain global.

The range fragments cover the chunk without gaps or overlap. The exact contributing
pages and content spans are recomputed for each overlapped window, so an earlier
page or row is never retained solely because it appeared in the previous chunk.
Custom loaders without content spans cannot attribute partial row text; partial
row metadata is left empty rather than guessed. Unknown custom metadata that
conflicts across pages is null at the top level and retained in page ranges.
All metadata remains untrusted source content.

## Upgrade and verification

Reprocess with `do_reset: 1`, then reindex with `do_reset: 1`. Existing stored chunks
and embeddings retain their previous boundaries until rebuilt. No database
migration or HTTP response-envelope change is needed.

Unit and integration tests cover exact windows, multilingual reconstruction,
whitespace, overlap, source isolation, native page attribution, clipped sections,
CSV blank rows, sparse XLSX rows, and independent metadata. Characterization
fixtures must be regenerated after this intentional boundary change. Both slim
and full-extra test suites remain supported. Retrieval evaluation evidence is
recorded separately under `eval/`.
