# Configuration

All application settings are environment variables, loaded by `src/helpers/config.py` (pydantic-settings). Names are case-sensitive and spelled exactly as in the code, including historical spellings such as `FILE_ALLOWED_EXTENTIONS` and `DEAFAULT_MAX_OUTPUT_TOKENS`. Do not "fix" them in your env files.

Real environment variables take precedence over values in a `.env` file.

## Config files

The repository ships example configuration files, not populated secret files. Real files hold secrets and are git-ignored, so you create them by copying:

| Real file (you create it)                     | Copy from                                             | Used by                         |
|-----------------------------------------------|-------------------------------------------------------|---------------------------------|
| `src/.env.app`                                | `src/.env.example.app`                                | Local development               |
| `docker/envv/.env.app`                        | `docker/envv/.env.example.app`                        | `fastapi` container             |
| `docker/envv/.env.postgres`                   | `docker/envv/.env.example.postgres`                   | `pgvector` container            |
| `docker/envv/.env.postgresexporter`           | `docker/envv/.env.example.postgresexporter`           | `postgres-exporter` container   |
| `docker/envv/.env.grafana`                    | `docker/envv/.env.example.grafana`                    | `grafana` container             |
| `src/models/db_schemas/minirag26/alembic.ini` | `src/models/db_schemas/minirag26/alembic.ini.example` | Alembic, local development      |

The application settings file is anchored to `src/.env.app`, regardless of the current working directory. Real environment variables override values from that file. `DatabaseSettings`, used by both the application and Alembic, reads the same PostgreSQL variables. By default, `src/models/db_schemas/minirag26/alembic/env.py` builds the connection URL from `POSTGRES_USERNAME`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, and `POSTGRES_MAIN_DATABASE`. An explicit `sqlalchemy.url` overrides that default for isolated test or maintenance commands.

### Database configuration for Alembic

Alembic normally uses the application's database settings rather than a hardcoded database URL in `alembic.ini`. The database connection is resolved through the application's environment configuration unless a command supplies an explicit `sqlalchemy.url` (as the integration-test migration fixture does).

The connection host depends on where the application runs:

| Environment       | Database host |
|-------------------|---------------|
| Local development | `localhost`   |
| Docker Compose    | `pgvector`    |

The repository includes one shared template:

`src/models/db_schemas/minirag26/alembic.ini.example`

For local development, copy this file to `alembic.ini` in the same directory. Docker uses the same template when building the application image.

Do not commit your local `alembic.ini` or put environment-specific database credentials in the shared template.

### Database credentials must match everywhere

In the Docker setup, keep the PostgreSQL application and server credentials consistent across these three files:

| File | Keys |
|---|---|
| `envv/.env.postgres` | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` |
| `envv/.env.postgresexporter` | `DATA_SOURCE_USER`, `DATA_SOURCE_PASS` |
| `envv/.env.app` | `POSTGRES_USERNAME`, `POSTGRES_PASSWORD`, `POSTGRES_MAIN_DATABASE` |


Inside the Docker network the database host is `pgvector` and the port is `5432`. The Alembic INI files configure migration-script location and logging; they are not where you set database credentials.

## Reference

"Required" means the application fails to start if the variable is missing. A value may be an empty string where noted.

### API authentication

| Variable | Required | Default | Description |
|---|---|---|---|
| `AUTH_ENABLED` | no | `false` | Enables API-key authentication for every application route except `/health`. |
| `API_KEYS` | when auth is enabled | empty | Comma-separated SHA-256 hexadecimal hashes of accepted API keys. Never put plaintext API keys here. |
| `AUTH_HEADER` | no | `X-API-Key` | Request header used for API keys. `Authorization: Bearer <key>` is also accepted. |
| `AUTH_PROTECT_DOCS` | no | `true` | When auth is enabled, protects `/docs`, `/redoc`, `/openapi.json`, and the Swagger OAuth redirect. Set to `false` to leave documentation public. |
| `METRICS_TOKEN` | no | empty | Optional separate token accepted by `/metrics` in addition to any configured API key. Send it as the configured API-key header or as a Bearer token. |

From the repository root, generate a key and hash with:

```bash
python -m src.tools.make_api_key
```

Give the printed API key to the client once. Store only the printed SHA-256 hash in `API_KEYS`. Multiple hashes support overlap during rotation: add the new hash, move clients to the new key, then remove the old hash. Authentication is disabled by default in this release; the application logs a warning at startup while it is disabled.

### Application

| Variable | Required | Description |
|---|---|---|
| `APP_NAME` | yes | Returned by `GET /` |
| `APP_DESCRIPTION` | yes | Returned by `GET /` |

### File handling

| Variable | Required | Description |
|---|---|---|
| `FILE_ALLOWED_EXTENTIONS` | yes | Additional allowlist of accepted upload MIME types. A MIME type must be allowed by this setting and must match the loader registered for the filename extension. Include `application/vnd.openxmlformats-officedocument.wordprocessingml.document` for DOCX, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` for XLSX, and `application/epub+zip` for EPUB uploads. |
| `FILE_MAX_SIZE_IN_MB` | yes | Maximum upload size in megabytes |
| `FILE_DEAFAULT_CHUNK_SIZE` | yes | Bytes read per iteration while streaming an upload to disk (for example `256000`) |

Upload validation checks the filename extension and MIME type as a pair against the document loader registry. The 
`FILE_ALLOWED_EXTENTIONS` setting is retained as an additional MIME-type allowlist; it cannot enable a format that has 
no registered loader.

If you run behind the bundled Nginx, its own upload limit also applies. See [Deployment](Deployment.md#nginx).

### Document processing

| Variable                     | Required | Default  | Description                                                                                                        |
|------------------------------|----------|----------|--------------------------------------------------------------------------------------------------------------------|
| `PROCESSING_MAX_CONCURRENCY` | no       | `2`      | Maximum number of documents being loaded and split concurrently per application worker. Must be greater than zero. |
| `EMBEDDING_BATCH_SIZE` | no | provider default | Chunks sent per embedding request. Defaults to 96 for Cohere and 100 for OpenAI-compatible providers. Cohere requests are capped at 96 and OpenAI-compatible requests at 2048. |
| `INDEX_PAGE_SIZE` | no | `500` | Chunks read from the database per indexing page. |
| `EMBEDDING_MAX_CONCURRENCY` | no | `1` | Maximum concurrent indexing embedding requests per worker. |
| `EMBEDDING_MAX_RETRIES` | no | `3` | Maximum retries for rate limit and server errors. |
| `EMBEDDING_RETRY_BASE_DELAY_SEC` | no | `0.5` | Base delay for exponential retry backoff. `Retry-After` is honored when supplied. |
| `RETRIEVAL_MIN_SCORE` | no | unset | Minimum normalized similarity score passed to answer generation. Unset disables score filtering. Cosine similarity is in `[-1, 1]`; dot-product similarity has no fixed range. |
| `CSV_ROWS_PER_DOC`           | no       | `20`     | Number of CSV data rows grouped into each loaded document. Must be greater than zero.                              |
| `CSV_MAX_ROWS`               | no       | `100000` | Maximum number of CSV data rows accepted per file. Files exceeding the limit are rejected.                         |
| `XLSX_ROWS_PER_DOC`          | no       | `20`     | Number of XLSX data rows grouped into each loaded document, independently of CSV batching. Must be greater than zero. |
| `XLSX_MAX_CELLS`             | no       | `1000000`| Maximum number of worksheet cells read across a workbook. Files exceeding the limit are rejected.                    |
| `XLSX_SKIP_HIDDEN_SHEETS`    | no       | `true`   | Skip hidden and very-hidden worksheets. Set to `false` to include them.                                              |
| `EPUB_MAX_CHARS`             | no       | `5000000` | Maximum total extracted EPUB chapter text characters. The loader also bounds decompressed EPUB package bytes while reading. Must be greater than zero. |
| `EMBED_MAX_TOKENS`           | no       | `8192`    | Deprecated compatibility setting; ignored by the character-only default chunker. Existing values must remain greater than zero. |
| `CHUNKER` | no | `default` | Strategy for process requests with omitted/null `chunker`: `default` or `recursive`. Explicit request values override it. |
| `AR_NORMALIZE` | no | `off` | Symmetric document/query embedding normalization: `off`, `basic`, or lossy `aggressive`. Original stored text is unchanged. Reindex before querying with a changed policy. |

The process API's `chunk_size` defaults to 1000 Unicode characters with hard cuts and exact overlap.
Loaded text is preserved verbatim across pages of one file. Exact `page_ranges` and clipped content
spans retain attribution; see [Chunking](Chunking.md). Reprocess and reindex existing content after
changing chunking parameters.

See [Recursive chunking](RecursiveChunking.md) for separator priority, normalization
rules and rollout requirements. Reprocess and reindex when changing `CHUNKER`.

XLSX workbooks are opened in read-only, data-only mode and streamed worksheet by worksheet. Formula cells expose cached results only; formulas without a cached result (for example, workbooks not recalculated by Excel) are read as empty values. Dates and times are rendered using ISO 8601. Legacy `.xls` and macro-enabled `.xlsm` files are not supported.

EPUB books are traversed in spine reading order, with one loaded document per native or logical page within each XHTML chapter, including empty-text chapters. `EPUB_MAX_CHARS` limits the total extracted text across the book; decompressed EPUB package content is separately bounded during reads. Files containing `META-INF/encryption.xml` are rejected.

Document loading and chunking run in worker threads using `asyncio.to_thread()`.

All loaders emit page documents with a [shared metadata schema](LoaderPages.md).
Fallback layout settings are `PAGE_WIDTH_MM=210`, `PAGE_HEIGHT_MM=297`,
`PAGE_MARGIN_MM=20`, `PAGE_CHARACTER_WIDTH_MM=2.125`, and `PAGE_LINE_HEIGHT_MM=5.14`.
The defaults produce an A4 grid of 80 characters by 50 lines. Values must be finite,
spacing positive, and dimensions greater than twice the nonnegative margin.
Native page dimensions take precedence. `CSV_ROWS_PER_PAGE` and `XLSX_ROWS_PER_PAGE`
optionally override their legacy `*_ROWS_PER_DOC` values and must be positive.
Reprocess and reindex affected projects after changing these settings.
An asyncio semaphore limits concurrent processing operations.

The limit applies independently to each application worker. For example,
two workers configured with `PROCESSING_MAX_CONCURRENCY=2` can process
up to four documents concurrently.

### PostgreSQL

| Variable | Required | Description |
|---|---|---|
| `POSTGRES_USERNAME` | yes | Database user |
| `POSTGRES_PASSWORD` | yes | Database password |
| `POSTGRES_HOST` | yes | `pgvector` in Docker, `localhost` for local development |
| `POSTGRES_PORT` | yes | `5432` unless you changed it |
| `POSTGRES_MAIN_DATABASE` | yes | Database name, for example `minirag26` |

### Vector database

| Variable | Required | Description |
|---|---|---|
| `VECTORDB_BACKEND` | yes | `PGVECTOR`. Any other value fails at startup |
| `VECTORDB_BACKEND_LITERAL` | no | Informational list of valid backends. The application does not read it |
| `VECTOR_DB_DISTANCE_METRIC` | no | Distance metric; defaults to `cosine`. `dot` is also supported. |
| `VECTOR_DB_PGVEC_INDEX_THRESHOLD` | yes | Minimum number of rows in a collection before an HNSW index is created on it. Below the threshold, searches scan exactly |

### LLM providers

| Variable                         | Required        | Description                                                                              |
|----------------------------------|-----------------|------------------------------------------------------------------------------------------|
| `GENERATION_BACKEND`             | yes             | Provider used for answers: `COHERE` or `OPENAI`                                          |
| `EMBEDDING_BACKEND`              | yes             | Provider used for embeddings: `COHERE` or `OPENAI`. May differ from `GENERATION_BACKEND` |
| `COHERE_API_KEY`                 | only for Cohere | Non-empty Cohere key when either backend is `COHERE`                                     |
| `OPENAI_API_KEY`                 | only for OpenAI | Non-empty key when either backend is `OPENAI`; Ollama accepts any non-empty value        |
| `OPENAI_API_URL`                 | no              | Base URL of an OpenAI-compatible API. Empty or unset uses the official OpenAI endpoint   |
| `GENERATION_MODEL_ID`            | yes in practice | Model used for answers                                                                   |
| `EMBEDDING_MODEL_ID`             | yes in practice | Model used for embeddings                                                                |
| `EMBEDDING_MODEL_SIZE`           | yes in practice | Output dimension of the embedding model. **Must match the model exactly**                |
| `LLM_REQUEST_TIMEOUT_SEC`        | no              | Request timeout in seconds for LLM provider calls (defaults to `60.0`)                   |
| `INPUT_DEFAULT_MAX_CHAR`         | no              | Passed to providers, but prompt truncation is currently disabled, so it has no effect    |
| `DEAFAULT_MAX_OUTPUT_TOKENS`     | no              | Maximum tokens generated per answer                                                      |
| `GENERATION_DEFAULT_TEMPERATURE` | no              | Sampling temperature for answers (the local Qwen3 example uses `0.6`)                                |

The `*_BACKEND` values are the uppercase names of the provider enum, so `COHERE` and `OPENAI` are the only valid ones.

### Prompt language

| Variable | Required | Description |
|---|---|---|
| `PRIMARY_LANG` | no (default `en`) | Prompt template language, one of the folders in `src/stores/llm/templates/locales/` (`en`, `ar`) |
| `DEFAULT_LANG` | no (default `en`) | Fallback when `PRIMARY_LANG` has no folder or a missing template |

The templates also instruct the model to answer in the language of the question, so `PRIMARY_LANG` mostly affects the instructions the model sees, not the reply language.

## Embedding dimensions

`EMBEDDING_MODEL_SIZE` is used to create the vector column or collection. A mismatch with the real model output makes inserts fail. Common values, for reference (provider catalogs change, so confirm in the provider's documentation):

| Provider | Model | Dimension |
|---|---|---|
| Cohere | `embed-english-light-v3.0` | 384 |
| Cohere | `embed-multilingual-light-v3.0` | 384 |
| Cohere | `embed-multilingual-v3.0` | 1024 |
| OpenAI | `text-embedding-3-small` | 1536 |
| OpenAI | `text-embedding-3-large` | 3072 |
| Ollama | `nomic-embed-text` | 768 |
| Ollama | `bge-m3` | 1024 |

If you change `EMBEDDING_MODEL_ID` or `EMBEDDING_MODEL_SIZE` for a project that is already indexed, re-index with `"do_reset": 1` on `POST /api/v1/nlp/index/push/{project_id}` so the collection is recreated. Vectors from different models are not comparable, even at the same dimension.

For Arabic content, use a multilingual embedding model. An English-only model gives poor retrieval.

## Examples by provider combination

Only the changed keys are shown. Everything else stays as in your example env file.

### Cohere + pgvector

```ini
VECTORDB_BACKEND="PGVECTOR"
VECTOR_DB_DISTANCE_METRIC="cosine"
GENERATION_BACKEND="COHERE"
EMBEDDING_BACKEND="COHERE"
COHERE_API_KEY="<your key>"
GENERATION_MODEL_ID="command-r-plus-08-2024"
EMBEDDING_MODEL_ID="embed-multilingual-light-v3.0"
EMBEDDING_MODEL_SIZE=384
```

### OpenAI + pgvector

```ini
VECTORDB_BACKEND="PGVECTOR"
GENERATION_BACKEND="OPENAI"
EMBEDDING_BACKEND="OPENAI"
OPENAI_API_KEY="<your key>"
OPENAI_API_URL=""
GENERATION_MODEL_ID="<chat model>"
EMBEDDING_MODEL_ID="text-embedding-3-small"
EMBEDDING_MODEL_SIZE=1536
```

### Fully local with Ollama

```ini
GENERATION_BACKEND="OPENAI"
EMBEDDING_BACKEND="OPENAI"
OPENAI_API_KEY="ollama"
OPENAI_API_URL="http://localhost:11434/v1"
GENERATION_MODEL_ID="qwen3:4b"
EMBEDDING_MODEL_ID="qwen3-embedding:4b"
EMBEDDING_MODEL_SIZE=2560
VECTOR_DB_PGVEC_INDEX_THRESHOLD=1000000
```

When the API runs inside Docker, `localhost` refers to the container. Use `http://host.docker.internal:11434/v1`. See [Troubleshooting](Troubleshooting.md#ollama-is-unreachable-from-docker).

Both environment examples use these local models. The high index threshold keeps
small local datasets on exact search: pgvector's standard `vector` HNSW index
supports at most 2000 dimensions. This is not a scalable index configuration for
large collections. Changing embedding dimensions requires a new collection and
reindexing; do not query older embeddings with the new model.
See [global evaluation comparison](../eval/benchmarks/COMPARISON.md) for measured
EN/AR results and [evaluation commands](../eval/README.md) for adding future runs.

### Mixed: cloud embeddings, local generation

Providers are chosen independently for generation and embeddings, but both OpenAI-compatible settings (`OPENAI_API_URL`) and the Cohere key are global:

```ini
GENERATION_BACKEND="OPENAI"
OPENAI_API_URL="http://localhost:11434/v1"
OPENAI_API_KEY="ollama"
GENERATION_MODEL_ID="<local model>"

EMBEDDING_BACKEND="COHERE"
COHERE_API_KEY="<your key>"
EMBEDDING_MODEL_ID="embed-multilingual-v3.0"
EMBEDDING_MODEL_SIZE=1024
```

Using `OPENAI` for both roles means both talk to the same `OPENAI_API_URL`.

### Arabic-first

```ini
PRIMARY_LANG="ar"
DEFAULT_LANG="en"
EMBEDDING_MODEL_ID="<multilingual embedding model>"
EMBEDDING_MODEL_SIZE=<its dimension>
```

## Adding a new setting

1. Add the field to `Settings` in `src/helpers/config.py`.
2. Add it to `../src/.env.example.app` and `docker/envv/.env.example.app`.
3. Document it in this file.
4. Mention it in `Changelog.md` under *Unreleased*.

### Local Qwen3 output and timing

The local examples use `DEAFAULT_MAX_OUTPUT_TOKENS=4096` and `LLM_REQUEST_TIMEOUT_SEC=1200`. Qwen3 thinking consumes the output budget; the previous 200-token value could produce no final answer. Empty final content is now a provider failure. Tune these settings for your hardware. The benchmark reports all durations in milliseconds and excludes Ollama model-loading durations using its native evaluation transport; see [evaluation](../eval/README.md).
