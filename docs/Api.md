# API reference

Base URL: `http://localhost:8000` (or `http://localhost` through Nginx).

- Interactive docs (Swagger UI): `/docs`
- Machine-readable schema: [`Openapi.json`](Openapi.json) in this folder, also served live at `/openapi.json`

## Authentication

Authentication is disabled by default for backward compatibility. When `AUTH_ENABLED=true`, every API route requires an API key except `GET /health`. The base, data, and NLP routers are protected at router level; `/metrics` has its own guard.

Send a key in the configured `AUTH_HEADER` (default `X-API-Key`) or use:

```http
Authorization: Bearer <api-key>
```

The server stores SHA-256 hashes, not plaintext keys. Generate a key and hash with `python -m src.tools.make_api_key`; configure one or more comma-separated hashes in `API_KEYS`. Missing or invalid credentials return `401` with `{"detail":{"signal":"UNAUTHORIZED"}}` and `WWW-Authenticate: Bearer`.

When auth is enabled, `/docs`, `/redoc`, and `/openapi.json` are protected by default. Set `AUTH_PROTECT_DOCS=false` to leave documentation public. `/health` remains public. `/metrics` accepts a normal API key or the optional dedicated `METRICS_TOKEN`, sent using the configured key header or Bearer authentication.

For rotation, temporarily configure both old and new hashes, update clients to the new key, then remove the old hash. Successful API-key authentication logs only its configured index (for example, `key#2`); key material and hashes are never logged.

## Conventions

**Projects.** Every data and NLP endpoint takes a positive integer `{project_id}` (`> 0`). Non-integer, zero, or negative values (such as `abc`, `0`, or `-1`) return `422` `VALIDATION_FAILED` (`application/problem+json`).

| Route | Missing project behavior |
|-------|--------------------------|
| `POST /api/v1/data/upload/{project_id}` | Creates the project if it does not exist |
| `POST /api/v1/data/process/{project_id}` | Returns `404 PROJECT_NOT_FOUND` (does not create) |
| `POST /api/v1/nlp/index/push/{project_id}` | Returns `404 PROJECT_NOT_FOUND` (does not create) |
| `POST /api/v1/nlp/index/search/{project_id}` | Returns `404 PROJECT_NOT_FOUND` (does not create) |
| `POST /api/v1/nlp/index/answer/{project_id}` | Returns `404 PROJECT_NOT_FOUND` (does not create) |

**Signals & Error Format.** Success (`200 OK`) responses carry a `signal` string describing the outcome. All `4xx`/`5xx` error responses use **RFC 9457 Problem Details** (`Content-Type: application/problem+json`):

```json
{
  "type": "urn:minirag:error:project-not-found",
  "title": "Project not found",
  "status": 404,
  "detail": "Project 42 was not found.",
  "instance": "/api/v1/nlp/index/search/42",
  "code": "PROJECT_NOT_FOUND"
}
```

Clients should branch on `code` (stable and additive). Validation errors (`422 VALIDATION_FAILED`) include an `errors: [{"field", "message"}]` array.

**Status codes.**

| Code  | Meaning                                                                   |
|-------|---------------------------------------------------------------------------|
| `200` | Success (`application/json` with `signal`)                                |
| `400` | Bad request (`application/problem+json`; see `code`)                      |
| `401` | Missing or invalid API key (`application/problem+json`, `UNAUTHENTICATED`)|
| `404` | Project or resource not found (`application/problem+json`)                |
| `409` | Conflict — asset already exists (`application/problem+json`)              |
| `422` | Validation failed (`application/problem+json`, `VALIDATION_FAILED`)       |
| `500` | Unexpected server error (`application/problem+json`, `INTERNAL_ERROR`)    |
| `502` | Bad Gateway — upstream LLM or vector DB failed (`application/problem+json`)|

**Request bodies** are JSON unless noted. Flags such as `do_reset` are integers: `0` or `1`.


## Response signal reference

Response signals are returned in the JSON `signal` field. Clients should compare
the exact string values rather than relying on message wording.

| Enum member                           | Exact response signal                                                   |
|---------------------------------------|-------------------------------------------------------------------------|
| `FILE_VALIDATED_SUCCESS`              | `file validated success`                                                |
| `FILE_TYPE_NOT_SUPPORTED`             | `file type not supported`                                               |
| `FILE_SIZE_EXCEEDED`                  | `file size exceeded`                                                    |
| `FILE_UPLOAD_FAILED`                  | `file upload failed`                                                    |
| `FILE_UPLOAD_SUCCESS`                 | `file upload success`                                                   |
| `ASSET_ALREADY_EXISTS`                 | `asset already exists`                                                     |
| `PROJECT_NOT_FOUND`                   | `project not found`                                                     |
| `NO_FILES_ERROR`                      | `project is empty`                                                      |
| `FILES_ALREADY_PROCESSED`             | `Project files are already up-to-date. No further processing required.` |
| `PROCESSING_FAILED`                   | `file chunking failed`                                                  |
| `PROCESSING_SUCCESS`                  | `file chunking success`                                                 |
| `INVALID_CHUNK_PARAMS`                | `INVALID_CHUNK_PARAMS`                                                  |
| `FILES_NEED_CHUNKING`                 | `chunk files first before indexing`                                     |
| `NO_FILES_TO_BE_INDEXED`              | `project chunked files already indexed`                                 |
| `INSERT_INTO_VECTORDB_ERROR`          | `failed to insert into vector database`                                 |
| `INSERT_INTO_VECTOR_DATABASE_SUCCESS` | `file indexed successfully`                                             |
| `VECTORDB_SEARCH_ERROR`               | `vectordb search error`                                                 |
| `VECTORDB_SEARCH_SUCCESS`             | `vectordb search success`                                               |
| `RAG_ANSWER_SUCCESS`                  | `rag answer success`                                                    |
| `RAG_ANSWER_ERROR`                    | `rag answer error`                                                      |
| `NO_RELEVANT_CONTEXT`                 | `NO_RELEVANT_CONTEXT`                                                   |
| `EMBEDDING_GENERATION_ERROR`           | `EMBEDDING_GENERATION_ERROR`                                             |

`EMBEDDING_GENERATION_ERROR` is a `ResponseSignal` enum member and is returned
when query embedding fails in semantic search or RAG answering.


## Public health endpoint

### `GET /health`

Returns `{"status":"ok"}` and remains public even when API authentication is enabled.

## Typical flow

```text
upload  ->  process  ->  index/push  ->  index/search  or  index/answer
```

Each upload request accepts one file. Call the upload endpoint repeatedly to add multiple files before processing. Assets move through these states:

```text
UPLOADED -> CHUNKED -> INDEXED
```

- `UPLOADED`: saved and waiting for chunking.
- `CHUNKED`: chunks are stored in PostgreSQL and waiting for indexing.
- `INDEXED`: the asset's chunks have been indexed successfully.

Normal processing handles only `UPLOADED` assets; normal indexing handles only `CHUNKED` assets. The `do_reset` flag is operation-specific: for processing, it rebuilds chunks; for indexing, it resets the vector collection and reindexes `CHUNKED` and `INDEXED` assets.

## Endpoints

| Method | Path                                    | Purpose                                        |
|--------|-----------------------------------------|------------------------------------------------|
| `GET`  | `/`                                     | Simple liveness/welcome response               |
| `GET`  | `/about`                                | Service name, version, description             |
| `GET`  | `/version`                              | version                                        |
| `GET`  | `/metrics`                              | Prometheus metrics (not in the OpenAPI schema) |
| `GET`  | `/formats` | Available, disabled, and not-yet-implemented document formats |
| `POST` | `/api/v1/data/upload/{project_id}`      | Upload a file                                  |
| `POST` | `/api/v1/data/process/{project_id}`     | Chunk the project's files                      |
| `POST` | `/api/v1/nlp/index/push/{project_id}` | Paginated project indexing: embed chunks and store vectors |
| `POST` | `/api/v1/nlp/index/search/{project_id}` | Semantic search                                |
| `POST` | `/api/v1/nlp/index/answer/{project_id}` | RAG answer                                     |

---

## `GET /`

```bash
curl http://localhost:8000/
```

```json
{
  "status": "ok"
}
```
---

### GET /about

Returns the canonical service name, version, and description declared in `pyproject.toml`.

**Response: 200 OK**

```json
{
  "name": "minirag",
  "version": "1.7.0",
  "description": "Question Answering System"
}
```
---

### GET /version

Returns the canonical application version declared in `pyproject.toml`.

**Response: 200 OK**

```json
{
  "version": "1.7.0"
}
```

## `GET /formats`

Returns the document formats available in the running application.

The response distinguishes:

- `supported`: formats with registered loaders, including `.docx`, `.xlsx`, and `.epub` when their matching extras are installed.
- `disabled`: formats unavailable in this registry, either because an optional dependency is missing or because the format variant is explicitly unsupported (for example, `.xls` and `.xlsm`).
- `not_implemented`: formats that are not implemented yet and remain on the roadmap.

```bash
curl http://localhost:8000/formats
```

**200** (example when the `docx`, `xlsx`, and `epub` extras are not installed)

```json
{
  "supported": [".csv", ".markdown", ".md", ".pdf", ".txt"],
  "disabled": [
    {
      "extension": ".docx",
      "reason": "Missing optional dependency: python-docx"
    },
    {
      "extension": ".epub",
      "reason": "Missing optional dependency: ebooklib"
    },
    {
      "extension": ".xls",
      "reason": "Legacy XLS workbooks are not supported; convert to .xlsx."
    },
    {
      "extension": ".xlsm",
      "reason": "Macro-enabled workbooks are not supported; save as .xlsx."
    },
    {
      "extension": ".xlsx",
      "reason": "Missing optional dependency: openpyxl"
    }
  ],
  "not_implemented": []
}
```

---

## `POST /api/v1/data/upload/{project_id}`

Uploads one file as `multipart/form-data` with the field name `file`. The filename extension and MIME type must match a
registered document loader, the MIME type must also be allowed by `FILE_ALLOWED_EXTENTIONS`, and the file must stay within
`FILE_MAX_SIZE_IN_MB`. See [Configuration](Configuration.md).

The accepted formats depend on the installed optional dependencies. TXT, Markdown, and CSV are always available. PDF requires the `pdf` extra; DOCX requires the `docx` extra; XLSX requires the `xlsx` extra; EPUB requires the `epub` extra. CSV uploads require a `.csv` filename extension and accept `text/csv`, `application/vnd.ms-excel`, or `text/plain`. DOCX uploads require the `.docx` extension and MIME type `application/vnd.openxmlformats-officedocument.wordprocessingml.document`. XLSX uploads require the `.xlsx` extension and MIME type `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. EPUB uploads require the `.epub` extension and MIME type `application/epub+zip`. Legacy `.xls` and macro-enabled `.xlsm` files are not supported. Use `GET /formats` to inspect the formats registered by the running application.

DOCX extraction preserves paragraph/table order and records heading hierarchies in `sections` and exact `content_spans`. The singular `section` is null when a page spans several headings. Headers, footers, comments, and embedded images are ignored. Encrypted documents and legacy `.doc` files are not supported.

EPUB extraction follows the spine order and emits one loaded document per native or logical page within each XHTML chapter. Each document records `source`, zero-based `chapter_index`, `chapter_title`, `book_title`, and `language`. Chapter titles use the navigation TOC when available and otherwise the first HTML heading. Script, style, and navigation elements are removed while paragraph breaks and Unicode text are preserved. `EPUB_MAX_CHARS` limits total extracted text, and decompressed EPUB package content is bounded during reading. Files containing `META-INF/encryption.xml` are rejected; image-only chapters produce empty-text documents and are not OCR-processed.


**pdf example**
```bash
curl -X POST http://localhost:8000/api/v1/data/upload/1 \
  -F "file=@document.pdf;type=application/pdf"
```

**csv example**
```bash
curl -X POST http://localhost:8000/api/v1/data/upload/1 \
  -F "file=@products.csv;type=text/csv"
```

**docx example**
```bash
curl -X POST http://localhost:8000/api/v1/data/upload/1 \
  -F "file=@policy.docx;type=application/vnd.openxmlformats-officedocument.wordprocessingml.document"
```

**xlsx example**
```bash
curl -X POST http://localhost:8000/api/v1/data/upload/1 \
  -F "file=@workbook.xlsx;type=application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
```

**epub example**
```bash
curl -X POST http://localhost:8000/api/v1/data/upload/1 \
  -F "file=@book.epub;type=application/epub+zip"
```

**200**

```json
{
  "signal": "file upload success",
  "file_id": "k3_document.pdf"
}
```

`file_id` is the stored file name (a random prefix plus the cleaned original name). Because the prefix is random, uploading the same original filename normally creates a different stored name. The `409` response is for an actual collision with an existing stored asset name in that project.

**Errors**

| Status | `signal` | Cause |
|---|---|---|
| `400` | `file type not supported` | MIME type or filename extension is not supported |
| `400` | `file size exceeded` | File larger than the configured maximum |
| `409` | `asset already exists` | The generated stored filename conflicts with an existing asset name in this project |
| `500` | `file upload failed` | The file could not be written to disk |

---

## `POST /api/v1/data/process/{project_id}`

`ProcessProject` validates the project, selects uploaded assets, and coordinates per-file processing. If no assets are waiting for processing, the endpoint returns `200` with `FILES_ALREADY_PROCESSED`.

The endpoint returns `200` with `PROCESSING_SUCCESS` after processing attempts. Check `no_files_success` and `no_records_added` to determine the outcome. Files that produce no chunks are counted as unsuccessful.

`PROCESSING_FAILED` remains declared in `ResponseSignal`, but this endpoint preserves the existing aggregate `PROCESSING_SUCCESS` response and reports per-file failures through `no_files_success` and `no_records_added`.

### CSV processing

All loaders now emit page-scoped documents with the same metadata keys. Every page
repeats file identity, size, available dates and totals, alongside page dimensions,
zero-based page number and section/row/chapter context. Missing values remain null
or empty. See [Loader pages](LoaderPages.md) for the complete schema and limitations.
Response envelopes and signals are unchanged; reprocess and reindex existing projects.

CSV files are loaded as row-oriented documents. Each non-empty cell is rendered as
`<column>: <value>`, keeping the column name alongside its value. Rows are grouped
according to `CSV_ROWS_PER_PAGE` (falling back to `CSV_ROWS_PER_DOC`); each page includes `source`,
`row_start`, `row_end`, and `columns` metadata.

Files exceeding `CSV_MAX_ROWS` or containing invalid CSV data produce a per-file
processing failure rather than silently truncating the input.

### XLSX processing

Each workbook worksheet is processed independently in `openpyxl` read-only mode with `data_only=True`. The first non-empty row is used as that sheet's header. Each loaded document contains `Sheet` and `Columns` context and metadata for `source`, `sheet`, `row_start`, `row_end`, and `columns`. Data rows are grouped by `XLSX_ROWS_PER_DOC`; fully empty rows are skipped. Dates and times use ISO 8601 formatting. Hidden sheets are skipped by default and can be included with `XLSX_SKIP_HIDDEN_SHEETS=false`.

Formula cells return their cached result. If the workbook has no cached formula result, the cell is empty; recalculate and save the workbook before upload. `XLSX_MAX_CELLS` limits the total cells streamed across processed sheets.

### EPUB processing

The loader follows the EPUB spine rather than manifest order and emits one document per native or logical page within each XHTML chapter. The navigation TOC supplies `chapter_title` when available; otherwise the first heading is used. Metadata includes `source`, zero-based `chapter_index`, `chapter_title`, `book_title`, and `language`. Script, style, and navigation elements are removed, while paragraph breaks and Arabic Unicode are preserved. `EPUB_MAX_CHARS` limits the total extracted text; decompressed EPUB package reads also have a bounded byte budget. EPUBs containing `META-INF/encryption.xml` are rejected. Image-only chapters produce an empty-text document because OCR is not performed.

**Body**

| Field | Type | Default | Description |
|---|---|---|---|
| `chunker` | string or null | `null` | Omitted/null uses configured `CHUNKER` (initially `default`). Explicit `default` or `recursive` overrides it; unknown names retain the default-strategy fallback |
| `chunk_size` | integer | `1000` | Maximum Unicode-character count per default chunk, including overlap |
| `overlap_size` | integer | `20` | Exact number of characters repeated from the previous chunk of the same file. Must satisfy `0 <= overlap_size < chunk_size` |
| `do_reset` | integer | `0` | `1` deletes the project's existing chunks and reprocesses all files |

The `default` strategy takes exact character slices of concatenated loaded pages from one file.
It preserves whitespace, adds no separators, repeats no context headers, and uses no word,
sentence, newline, or token boundaries. Overlap is exactly `overlap_size` characters; it can
cross pages, sections, sheets, and chapters, but never files. `EMBED_MAX_TOKENS` is a deprecated
compatibility setting and does not constrain default chunks.

Chunks include `page_start`, `page_end`, and exact `page_ranges` with contributing page-local,
file-local, and chunk-local offsets. Section/row content spans are clipped to each chunk,
including overlap. Conflicting sheet/chapter/page-size values are null at the top level and
remain available per page range. The existing `page` field is deprecated and remains a
backward-compatible alias for `page_start` for one release. See [Chunking](Chunking.md) for the
metadata schema. The factory also registers `recursive`, a structure-aware EN/AR
strategy with the same hard character limit, exact overlap and metadata contract;
see [Recursive chunking](RecursiveChunking.md). `AR_NORMALIZE` applies equally to
document and query embeddings and never alters returned original text.

Changing the chunk size or overlap only affects newly processed content. To replace existing chunks and
their embeddings, process with `do_reset: 1`, then reindex with `do_reset: 1`.

Invalid chunk parameters return HTTP `400` with `{"signal":"INVALID_CHUNK_PARAMS"}`. The request is
rejected unless `chunk_size > 0` and `0 <= overlap_size < chunk_size`.

```bash
curl -X POST http://localhost:8000/api/v1/data/process/1 \
  -H "Content-Type: application/json" \
  -d '{"chunker": "default", "chunk_size": 1000, "overlap_size": 20, "do_reset": 1}'
```

**200**

```json
{
  "signal": "file chunking success",
  "total_no_files": 2,
  "no_files_proceeds": 2,
  "no_files_success": 2,
  "no_records_added": 148
}
```

`total_no_files` is the number of uploaded file assets in the project. `no_files_proceeds` is the number selected for this run (uploaded assets normally, all assets on reset). `no_files_success` counts selected files successfully chunked, and `no_records_added` is the number of chunks committed.

If no assets are waiting for processing, the endpoint returns `200` with `FILES_ALREADY_PROCESSED`. If chunk insertion fails for a file, that file is counted as unsuccessful and remains `UPLOADED`; successful files are marked `CHUNKED`.

**Errors**

| Status | `signal`               | Cause                                                                       |
|--------|------------------------|-----------------------------------------------------------------------------|
| `400`  | `INVALID_CHUNK_PARAMS` | `chunk_size` must be positive and `overlap_size` must be in `[0, chunk_size)` |
| `404`  | `project not found`    | The project does not exist                                                  |
| `404`  | `project is empty`     | No files uploaded for this project                                          |

---

## `POST /api/v1/nlp/index/push/{project_id}`

Indexes eligible project assets by retrieving their chunks in pages, generating embeddings in batches, and inserting the vectors into the project's PgVector collection.

By default, only assets in the `CHUNKED` state are indexed. With `do_reset: 1`, the project's vector collection is reset and assets currently marked `CHUNKED` or `INDEXED` are selected for indexing.

Each asset is indexed independently. If an asset encounters an embedding or insertion failure, all vectors for that asset are deleted and its status remains `CHUNKED`. Other assets can still be indexed successfully.

**Body**

| Field | Type | Default | Description |
|---|---|---|---|
| `do_reset` | integer | `0` | `1` resets the project's vector collection and reindexes assets in `CHUNKED` or `INDEXED` states. Useful after changing the embedding model. |

Indexing reads `INDEX_PAGE_SIZE` chunks at a time and splits each page into requests
of at most `EMBEDDING_BATCH_SIZE`. See [Indexing](Indexing.md) for provider limits and retries.

When a batch fails, `insertion_status.failed_chunk_ids` lists the affected IDs,
including on HTTP 200 if another file succeeded. The field is absent when there
are no known failures. The `chunk_failed` counter includes all chunks rolled back
for that file. For example, a single failed chunk in a 50-chunk file can yield
`failed_chunk_ids: [12]` and `chunk_failed: 50`.

```bash
curl -X POST http://localhost:8000/api/v1/nlp/index/push/1 \
  -H "Content-Type: application/json" \
  -d '{"do_reset": 1}'
```

**200**

```json
{
  "signal": "file indexed successfully",
  "insertion_status": {
    "project_status_before_run": {
      "total_files": 2,
      "uploaded_files": 0,
      "chunked_files": 1,
      "indexed_files": 1
    },
    "call_status": {
      "file_success": 1,
      "file_failed": 0,
      "chunk_success": 148,
      "chunk_failed": 0
    }
  }
}
```

`project_status_before_run` reports the asset counts retrieved at the beginning of the operation, before reset changes any asset statuses.

`call_status` reports the outcome of the current indexing attempt:

- `file_success`: number of assets indexed successfully.
- `file_failed`: number of assets that failed indexing.
- `chunk_success`: number of chunks successfully indexed for assets that completed successfully.
- `chunk_failed`: number of chunks counted as failed.

If any page for an asset fails embedding or insertion, that asset is counted as failed. Its successfully inserted vectors from the current attempt are also deleted, and its status is not changed to `INDEXED`. Other assets continue to be processed.

**When there are no eligible assets:**

- If all file assets are already indexed, the endpoint returns `200` with signal `project chunked files already indexed`.
- If one or more file assets are still uploaded and need processing, it returns `200` with signal `chunk files first before indexing`.
- If the project contains no file assets, the endpoint returns `404` with signal `project is empty`.

**Errors**

| Status | `signal` | Cause |
|---|---|---|
| `404` | `project not found` | The project does not exist |
| `404` | `project is empty` | No file assets exist in the project |
| `400` | `failed to insert into vector database` | Collection creation failed or no asset was indexed successfully during the attempt |

---

## `POST /api/v1/nlp/index/search/{project_id}`

Semantic search over the project's chunks. Returns the chunks most similar to the text, without calling a generation model.

**Body**

| Field | Type | Default | Description |
|---|---|---|---|
| `text` | string | required | The query |
| `limit` | integer | `10` | Number of chunks to return |

```bash
curl -X POST http://localhost:8000/api/v1/nlp/index/search/1 \
  -H "Content-Type: application/json" \
  -d '{"text": "What is the refund policy?", "limit": 3}'
```

**200**

```json
{
  "signal": "vectordb search success",
  "result": [
    {
      "text": "Refunds are issued within 14 days of ...",
      "score": 0.83
    },
    {
      "text": "To request a refund, contact ...",
      "score": 0.79
    }
  ],
  "telemetry": {
    "content": [],
    "provider": "openai",
    "model": "text-embedding-3-small",
    "operation": "embed_text",
    "latency_ms": 145.2,
    "success": true,
    "prompt_tokens": 8,
    "completion_tokens": 0,
    "total_tokens": 8,
    "error_message": null
  }
}
```

Results are sorted best first. A higher `score` means more similar. The search use case validates project existence before calling the embedding provider. The `404` response includes both `signal` and `project_id`.

**Errors**

| Status | `signal`                     | Cause                                  |
|--------|------------------------------|----------------------------------------|
| `404`  | `project not found`          | The project does not exist             |
| `502`  | `EMBEDDING_GENERATION_ERROR` | The upstream embedding provider failed |
| `502`  | `vectordb search error`      | Vector search failed                   |

---

## `POST /api/v1/nlp/index/answer/{project_id}`

Retrieval-augmented answer. The injected `AnswerQuestion` use case reuses `SearchProject`: the question is embedded, the closest chunks are retrieved, a prompt is built from the localized template, and the generation model answers using only those documents.

When `RETRIEVAL_MIN_SCORE` is set, chunks with a lower normalized similarity score are excluded before prompt construction. The default is unset, which leaves retrieval unfiltered. If no chunks remain, the endpoint returns HTTP 200 with `signal: NO_RELEVANT_CONTEXT` and a localized no-answer message without calling the generation model. Cosine scores range from -1 to 1. Dot-product scores have no fixed range. The setting affects answer generation and does not change semantic-search results.

**Body**: same query fields as search (`text`, `limit`), plus optional `debug` (boolean, default `false`). The shared request schema also exposes `debug` for search, but only the answer endpoint uses it.

```bash
curl -X POST http://localhost:8000/api/v1/nlp/index/answer/1 \
  -H "Content-Type: application/json" \
  -d '{"text": "What is the refund policy?", "limit": 5, "debug": true}'
```

**200**

```json
{
  "signal": "rag answer success",
  "answer": "Refunds are issued within 14 days ...",
  "telemetry": {
    "generation_metrics": {
      "provider": "openai",
      "model": "gpt-4o",
      "operation": "generate_text",
      "latency_ms": 820.5,
      "success": true,
      "prompt_tokens": 312,
      "completion_tokens": 45,
      "total_tokens": 357,
      "error_message": null
    },
    "embedding_metrics": {
      "content": [],
      "provider": "openai",
      "model": "text-embedding-3-small",
      "operation": "embed_text",
      "latency_ms": 110.1,
      "success": true,
      "prompt_tokens": 8,
      "completion_tokens": 0,
      "total_tokens": 8,
      "error_message": null
    }
  },
  "full_prompt": "## Document No: 1\n### Content: ...\n\n## Document No: 2 ...",
  "chat_history": [
    {
      "role": "system",
      "content": "You are an assistant to generate a response ..."
    }
  ]
}
```

Without `"debug": true`, the successful response contains only `signal` and `answer`.

If retrieval is empty or every chunk is below the configured score threshold, the endpoint returns:

```json
{
  "signal": "NO_RELEVANT_CONTEXT",
  "answer": "I couldn't find this in the project's documents."
}
```

| Field          | Description                                                                                                         |
|----------------|---------------------------------------------------------------------------------------------------------------------|
| `answer`       | The model's reply                                                                                                   |
| `telemetry`    | Token usage, latency, and provider metadata for both embedding and generation calls                                 |
| `full_prompt`  | The documents and question exactly as sent to the model. Useful for debugging retrieval quality                     |
| `chat_history` | The messages sent before the final question. Depending on the provider, the final user message may also appear here |

Generation prompts include nonempty source, page, section, chapter and table
attribution. Detailed page snapshots and character spans remain in stored and
retrieved metadata but are omitted from the prompt to leave room for evidence.

**Errors**

| Status | `signal`                     | Cause                                                                                    |
|--------|------------------------------|------------------------------------------------------------------------------------------|
| `404`  | `project not found`          | The project does not exist                                                               |
| `502`  | `EMBEDDING_GENERATION_ERROR` | Upstream embedding provider failed during query embedding                                |
| `200`  | `NO_RELEVANT_CONTEXT`        | No retrieved chunk met the optional score threshold, or the result set was empty         |
| `502`  | `rag answer error`           | The generation provider failed or timed out                                              |

---

## Request wiring and error handling

The FastAPI lifespan builds one application container in `src/bootstrap/container.py`.
The routes receive their use cases through `Depends` providers in `src/api/deps.py`;
they do not access `request.app` or instantiate repositories/adapters. Domain errors
are translated centrally in `src/api/handlers.py`, while successful and expected
use-case outcomes are mapped in `src/api/responses.py`. This keeps the public endpoint
paths, response signals, status codes, and response payloads independent of the
composition implementation.

## Regenerating `Openapi.json`

The schema is generated from the application, so regenerate it whenever endpoints or models change. From the repository root:

```bash
cd src
uv run python -c "import json; from main import app; print(json.dumps(app.openapi(), indent=2))" > ../docs/Openapi.json
```

This does not need a running database, because it only builds the schema and does not start the application.
