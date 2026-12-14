# Recursive chunking and embedding normalization

`recursive` is an opt-in English/Arabic strategy. `default` remains the exact
character strategy. Set `CHUNKER=recursive` for process requests that omit `chunker`
or supply null; an explicit `chunker: "default"` or `"recursive"` overrides it.
Unknown request strategy names retain the existing fallback to the exact default.
The configuration setting itself rejects unknown names.

## Boundaries and overlap

The strategy finds boundaries in the original loaded text, in this priority:
blank line, newline, sentence end, clause punctuation, horizontal whitespace, hard
character cut. It packs through the last eligible boundary of the highest available
priority within `chunk_size`. If that level cannot advance beyond the overlap, it
recursively falls back to the next separator. A final remainder that fits stays
together. There is no token-based split, trimming, separator insertion or repeated
header. `chunk_size` counts Python Unicode code points, including overlap.

Sentence endings include `.`, `!`, `?`, Arabic `؟` and `۔`. Clause separators include
comma, semicolon, colon, Arabic `،` and `؛`. Common English abbreviations (`Dr.`,
`e.g.`, `i.e.`, etc.), dotted initials and decimal numbers are protected by a small
rule list. This is a deterministic heuristic; abbreviations outside the list and
ambiguous punctuation can require additional rules.

Overlap repeats exactly `overlap_size` characters. It may begin mid-word even when
the preceding cut is structural. Every window must contribute new text; high
overlap can force a lower-priority or hard cut. Chunks never exceed the requested
size. Concatenating the first chunk with later chunks minus their overlap exactly
reconstructs each file. Empty text yields no chunks; whitespace is retained.

Page/section/sheet/chapter boundaries do not force file boundaries. Both strategies
share the [page-range metadata contract](Chunking.md), including clipped row and
section spans, original file offsets and independent metadata copies. Different
source files never share a chunk.

## Arabic normalization

`AR_NORMALIZE=off` is the safe default for both strategies. `basic` removes tatweel
and U+064B–U+0652/U+0670 marks and maps `أ إ آ` to `ا`. `aggressive` additionally
maps `ى` to `ي` and `ة` to `ه`; those substitutions are lossy.

The document and query embedding adapters use the same function immediately before
calling the provider. Stored chunk text, offsets, metadata, retrieved display text
and LLM evidence remain original. No `embed_text` column or database migration is
needed. English text is unchanged. Existing direct adapter callers default to off.

Changing strategy, chunk size or overlap requires reprocessing then reindexing with
`do_reset: 1`. Changing normalization requires reindexing all affected documents
before queries use the new mode; operationally reprocess/reindex the evaluation
project for each configuration. Do not mix old and new embedding policies in one
collection.

## Evaluation and rollout

The first automotive runs used 120 English and 120 Arabic questions, exact cosine
search, `qwen3-embedding:4b` (2560 dimensions) and batches of four. All five runs
completed without retrieval failures. Paired scores are English / Arabic.

| Strategy | Size / overlap | Normalization | Recall@5 | MRR@10 |
| --- | --- | --- | --- | --- |
| Default | 1000 / 20 | Off | 0.950 / 0.900 | 0.716 / 0.750 |
| Default | 200 / 10 | Off | 0.900 / 0.858 | 0.725 / 0.714 |
| Recursive | 200 / 10 | Off | 0.917 / 0.900 | 0.700 / 0.796 |
| Default | 200 / 10 | Basic | 0.883 / 0.842 | 0.719 / 0.722 |
| Recursive | 200 / 10 | Basic | 0.917 / 0.883 | 0.694 / 0.783 |

At size 200, recursive cuts improved Arabic recall@5 by 0.042 in both matched
pairs. English MRR@10 fell by 0.025 in both. The 1000-character baseline still
has the highest English recall@5 and ties the highest Arabic recall@5. Keep
`CHUNKER=default` and `AR_NORMALIZE=off` while testing additional sizes.
Reprocess and reindex affected projects when changing either setting.
