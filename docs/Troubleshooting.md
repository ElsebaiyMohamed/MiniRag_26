# Troubleshooting

## Local Qwen3 returns empty answers

Qwen3 spends output tokens on thinking before producing final answer content. The old 200-token setting exhausted its budget and returned empty content. Increasing the budget alone did not fix an oversized RAG prompt: repeated page metadata produced 31,413 characters against a local 4,096-token context. The prompt builder now sends nonempty source/page/section/chapter/table attribution and leaves detailed page snapshots and character spans in stored/retrieved metadata. All three compact-prompt English samples completed at 2048 tokens, but Arabic still exhausted that budget. The local examples now use `DEAFAULT_MAX_OUTPUT_TOKENS=4096`, `GENERATION_DEFAULT_TEMPERATURE=0.6` and `LLM_REQUEST_TIMEOUT_SEC=1200`; verification is in the benchmark reports. Larger retrieval limits may still require a larger model context. The OpenAI-compatible provider rejects empty/whitespace final content as a failure. Never use reasoning text as a substitute for the answer. An attempted thinking toggle did not work with the installed model; its original template was restored.

The final local preflight completed all five samples (3 EN, 2 AR) with nonempty answers in the requested language, zero failures and no output-budget exhaustion. All generation calls ended with `done_reason=stop`; the longest used 2561 tokens. See the [measured preflight](../eval/benchmarks/8261c3720915353a.md). This verifies operation on those samples, not diagnostic answer quality or reliability across the full grid.

The campaign measures native Ollama `load_duration` per call and excludes it from model and enclosing pipeline timings. This also handles embedding/generation model swaps. See [evaluation reporting](../eval/README.md).

## Windows evaluation worker exits after saving a report

On Windows, a worker can exit with code `3221225477` (`0xC0000005`) after writing its report. The campaign logs this exit and checks the saved report against the expected dataset, project and questions before publishing it. A missing report or failed validation stops the run. Inspect the worker log and the current setup in `state.json` before resuming. The [campaign guide](../eval/README.md#start-or-resume) lists the resume command.

## Loader pages differ from Word or print preview

Logical pages use a deterministic character grid, not font-dependent rendering.
Native dimensions and explicit page breaks are retained where available. Tune
`PAGE_*`, `CSV_ROWS_PER_PAGE` or `XLSX_ROWS_PER_PAGE`, then reprocess and reindex.
See [Loader pages](LoaderPages.md) for numbering, metadata and format limitations.

Each entry lists the symptom, the cause, and the fix. Start with the logs:

```bash
docker compose logs -f fastapi      # Docker (run from docker/)
```

For local development, read the `uvicorn` terminal output. Application errors are logged under the `uvicorn` and `uvicorn.error` loggers. Application resources are created by the lifespan composition root (`src/bootstrap/container.py`); startup failures are raised before the container is exposed to requests, and partially created database/vector resources are cleaned up.

Use `GET /` to confirm the API is up and see the loaded app name and version. To check indexing, inspect the response from `POST /api/v1/nlp/index/push/{project_id}`; use `POST /api/v1/nlp/index/search/{project_id}` to verify that indexed content can be retrieved.

## Authentication

### API requests return `401` with `UNAUTHORIZED`

**Cause:** `AUTH_ENABLED=true` and the request is missing an accepted key, or the key does not match any hash in `API_KEYS`.

**Fix:** send the plaintext client key in `X-API-Key` (or the configured `AUTH_HEADER`) or `Authorization: Bearer <key>`. Check that `API_KEYS` contains the key's SHA-256 hexadecimal digest, not the plaintext key. Generate a replacement pair with `python -m src.tools.make_api_key`.

### Prometheus cannot scrape `/metrics`

**Cause:** the scrape request does not contain a valid API key or `METRICS_TOKEN`.

**Fix:** configure Prometheus `authorization.type: Bearer` and `credentials_file` with the same secret value configured as `METRICS_TOKEN`. See [Monitoring](Monitoring.md#scraping-when-api-authentication-is-enabled).

## API response signal troubleshooting

The API returns a `signal` field describing the outcome. Use this table to identify the likely cause and corrective action.

| Signal                                  | Likely cause                                                   | Fix                                                                                                               |
|-----------------------------------------|----------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| `file type not supported`               | Unsupported MIME type or file extension                        | Use a supported `.txt`, `.pdf`, `.md`, `.markdown`, `.csv`, `.docx`, `.xlsx`, or `.epub` file. Legacy `.xls` and macro-enabled `.xlsm` files are not supported; convert them to `.xlsx`. Set the multipart content type correctly. Check `FILE_ALLOWED_EXTENTIONS`. |
| `file size exceeded`                    | Uploaded file exceeds the configured limit                     | Reduce the file size or increase `FILE_MAX_SIZE_IN_MB`. Check the Nginx upload limit too.                         |
| `file upload failed`                    | The API could not write the uploaded file                      | Check the API logs, project storage directory permissions, and available disk space.                              |
| `asset already exists`                   | The generated stored filename collided with an existing asset name in the same project | Retry the upload. The API removes the newly written file when this database conflict is detected. |
| `project not found`                     | The requested project ID does not exist                        | Upload a file using that project ID first, then reuse the same ID.                                                |
| `project is empty`                      | No file assets exist for the project                           | Upload at least one supported file before processing or indexing.                                                 |
| `file chunking failed`                  | A processing operation failed to produce chunks                | Check the file contents and processing logs. The current process route does not emit this signal.                 |
| `failed to insert into vector database` | No asset was indexed successfully                              | Check embedding provider credentials, model configuration, vector database availability, and API logs.            |
| `vectordb search error`                 | Vector search failed                                           | Confirm that the project has an indexed collection and inspect API logs.                                          |
| `rag answer error`                      | Retrieval returned no usable context or generation failed      | Test search first, then verify the generation provider, model, API key, and logs.                                 |
| `EMBEDDING_GENERATION_ERROR`            | Query embedding failed at the upstream provider                | Verify the embedding API key, provider, model ID, and provider availability.                                      |

### Non-error outcomes

| Signal                                                                  | Meaning                                | Next action                                                                     |
|-------------------------------------------------------------------------|----------------------------------------|---------------------------------------------------------------------------------|
| `file upload success`                                                   | File was uploaded successfully         | Process the project files.                                                      |
| `file chunking success`                                                 | Processing request completed           | Check `no_files_success` and `no_records_added`.                                |
| `Project files are already up-to-date. No further processing required.` | No assets are waiting for processing   | Upload another file or use reset processing when appropriate.                   |
| `chunk files first before indexing`                                     | Uploaded files have not been chunked   | Run the processing endpoint first.                                              |
| `project chunked files already indexed`                                 | No eligible assets remain for indexing | No action is required unless you intend to reset indexing.                      |
| `file indexed successfully`                                             | Indexing succeeded                     | Verify retrieval with the semantic search endpoint.                             |
| `vectordb search success`                                               | Semantic search succeeded              | Review the returned results and similarity scores.                              |
| `rag answer success`                                                    | RAG answer generation succeeded        | Use the returned answer. Enable `debug` to inspect the prompt and chat history. |

**Note:** `file validated success` is declared in the enum but is not currently returned as a successful upload response. `file chunking failed` is also declared but is not currently emitted by the processing route.

## Setup and startup

### Alembic configuration file is missing

If Alembic cannot find `alembic.ini` during local development, create it from the provided template:

```powershell
Copy-Item `
  src/models/db_schemas/minirag26/alembic.ini.example `
  src/models/db_schemas/minirag26/alembic.ini
```

### `compose` complains that an env file is missing

**Cause:** the real `envv/.env.*` files were not created from the examples.

**Fix:** copy each `envv/.env.example.<name>` to its matching real env file. The full list is in [Configuration](Configuration.md#config-files).

### API fails at startup with `ValidationError: Field required`

**Fix:** run `uvicorn` from `src/`, and compare `src/.env.app` against `src/.env.example.app` and the required variables in [Configuration](Configuration.md). A provider API key is required only when that provider is selected.

### API fails while building the application container

**Cause:** settings validation, database engine creation, provider initialization, or vector-store connection failed during the FastAPI lifespan.

**Fix:** inspect the first startup exception and verify the required variables in `src/.env.app`. If the failure occurs during the vector-store connection, verify PostgreSQL connectivity and `VECTORDB_BACKEND=PGVECTOR`. The composition root closes resources created before a failed startup; fix the underlying configuration or service issue before restarting.

### API fails at startup right after the vector database step

**Cause:** `VECTORDB_BACKEND` is empty or not `PGVECTOR`, so no vector store could be created.

**Fix:** set `VECTORDB_BACKEND` exactly to `PGVECTOR` (uppercase).

**Cause:** `GENERATION_BACKEND` is empty or not one of `OPENAI` or `COHERE`, so no 
LLM provider client could be created.

**Fix:** set `GENERATION_BACKEND` exactly to `OPENAI` or `COHERE` (uppercase).

### `alembic upgrade head` fails with `No module named 'schemas'`

**Cause:** Alembic was run from the wrong folder. Its `env.py` imports `schemas` relative to the migrations folder.

**Fix:**

```bash
cd src/models/db_schemas/minirag26
uv run alembic upgrade head
```

### Connection refused or `password authentication failed` for Postgres

**Cause and fix, by environment:**

- **Docker:** `POSTGRES_HOST` must be `pgvector` and `POSTGRES_PORT` must be `5432`. The PostgreSQL credentials in `.env.app` and `.env.postgres` must match; `.env.postgresexporter` must use credentials that can connect to the same database. Alembic uses the PostgreSQL variables from `.env.app`, not `sqlalchemy.url` in its INI file.
- **Local development:** `POSTGRES_HOST=localhost`, and Postgres must be running and reachable.
- **Changed the password after first start:** the Postgres volume keeps the old credentials. Either change the password inside the database, or remove the volume (this **deletes all data**): `docker compose down -v`.

### Log warning: `Vector extension setup`

**Cause:** the application runs `CREATE EXTENSION vector` at startup and the extension is unavailable or the user lacks permission.

**Fix:** use a Postgres image or install that ships pgvector (the Compose file uses the `pgvector/pgvector` image). With your own Postgres, install pgvector and run `CREATE EXTENSION vector;` as a superuser.

### Build errors installing `psycopg2` on a local machine

**Cause:** missing system build dependencies.

**Fix (Debian/Ubuntu):**

```bash
sudo apt update
sudo apt install libpq-dev gcc python3-dev
```

### A port is already in use

The stack publishes these host ports: `80` (Nginx), `8000` (API), `5432` (Postgres), `3000` (Grafana), `9090` (Prometheus), `9100` (node-exporter), `9187` (postgres-exporter).

**Fix:** stop the process using the port, or change the left side of the mapping in `docker/docker-compose.yml`, for example `"5433:5432"` to expose Postgres on host port `5433` while the container keeps `5432`. Do not change the container-side port or the `POSTGRES_PORT` used inside the Docker network.

## Uploading and processing

### An optional document format is not listed by `GET /formats`

**Cause:** the format's optional dependency is not installed, or its loader is not implemented or registered.

**Fix:**

1. Check `GET /formats` to determine whether the format is disabled or not implemented.
2. If it is disabled, rebuild the application image with the corresponding extra. For example:

```bash
EXTRAS=pdf,docx,xlsx,epub docker compose build fastapi
docker compose up -d fastapi
```
3. If the format is not implemented, installing its dependency will not enable it. A loader implementation is required.

### Upload returns `file type not supported`

**Cause:** the filename extension has no registered loader, the MIME type does not match the selected loader, or the
MIME type is not included in `FILE_ALLOWED_EXTENTIONS`.

**Fix:** use a supported extension and its matching MIME type. For example, `.pdf` requires `application/pdf`, `.docx` requires `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `.txt` requires `text/plain`, `.epub` requires `application/epub+zip`, and Markdown accepts `text/markdown`, `text/x-markdown`, or `text/plain`.

### Upload returns `file size exceeded`

**Cause:** the file is larger than `FILE_MAX_SIZE_IN_MB`.

**Fix:** use a smaller file, or raise the limit. If you go through Nginx, raise its limit too (next entry).

### Upload through port 80 fails with `413 Request Entity Too Large`

**Cause:** Nginx rejects request bodies above its own limit, which is 1 MB unless configured, before the API sees them. Uploading directly to port `8000` works.

**Fix:** add `client_max_body_size` to `docker/nginx/default.conf` so it is at least as large as `FILE_MAX_SIZE_IN_MB`, then restart Nginx. See [Deployment](Deployment.md#nginx).

### Process returns `project is empty`

**Cause:** no files were uploaded for that `project_id`.

**Fix:** upload at least one file to the same `project_id` first.

### A file is not processed or produces no chunks

**Cause:** the loader returned no usable text or chunking produced no chunks. Typical reasons are a scanned PDF with no text layer, an empty file, or an empty extracted page. The current process route still returns `200` with `file chunking success` after processing attempts; inspect `no_files_success` and `no_records_added` to identify unsuccessful files. The enum signal `file chunking failed` is not currently emitted by this route.

**Fix:** open the file and confirm it contains selectable text. Scanned documents need OCR, which is on the [roadmap](../README.md#roadmap).

### Chunks look wrong or very small

**Cause:** `chunk_size` defaults to `1000` characters. The default chunker uses hard Unicode-character cuts and exact overlap, preserving whitespace. Words, lines, and pages can cross cuts. `EMBED_MAX_TOKENS` is retained for compatibility but does not affect chunking. See [Chunking](Chunking.md).

**Fix:** pass an explicit `chunk_size` and tune it by checking search results. Keep `0 <= overlap_size < chunk_size`; otherwise the process endpoint returns HTTP `400` with `INVALID_CHUNK_PARAMS`. After changing chunking settings, process the project with `do_reset: 1` and reindex it with `do_reset: 1`.

With `recursive`, a higher-priority paragraph boundary may produce a shorter chunk
than a hard character window. This is expected. Omit `chunker` to use `CHUNKER`, or
send an explicit strategy to override it. If retrieval changes after toggling
`AR_NORMALIZE`, rebuild the index so document and query policies match. See
[Recursive chunking](RecursiveChunking.md).

### CSV processing fails

**Cause:** The CSV file is malformed, cannot be decoded, or exceeds `CSV_MAX_ROWS`.

**Fix:** Check the file encoding and CSV structure. Confirm that the first row contains
the expected column headers, and increase `CSV_MAX_ROWS` if the file legitimately
contains more rows. See [Configuration](Configuration.md#document-processing).

## Indexing

### Push fails with a dimension error

Typical message from Postgres: `expected N dimensions, not M`.

**Cause:** `EMBEDDING_MODEL_SIZE` does not match what the embedding model returns, or the model was changed after the collection was created. The collection is created once, with the dimension that was configured at that time.

**Fix:**

1. Set `EMBEDDING_MODEL_ID` and `EMBEDDING_MODEL_SIZE` to a matching pair. See [the dimension table](Configuration.md#embedding-dimensions).
2. Restart the API.
3. Re-index with `"do_reset": 1`:

```bash
curl -X POST http://localhost:8000/api/v1/nlp/index/push/1 \
  -H "Content-Type: application/json" -d '{"do_reset": 1}'
```

### Push returns `failed to insert into vector database`

**Cause:** embedding failed (invalid key, unknown model name, provider outage) or the insert failed.

**Fix:** check the API log for the provider error and inspect `insertion_status.failed_chunk_ids` when present. Verify the API key, `GENERATION_BACKEND` and `EMBEDDING_BACKEND` spelling (uppercase), and the model IDs. Tune `EMBEDDING_BATCH_SIZE` for provider limits and `EMBEDDING_MAX_RETRIES` for transient rate limits.

### Nothing is indexed after a push

**Cause:** the project has no chunks yet. Indexing reads the chunks created by the process step. Projects are created when a file is uploaded; other operations on a typo in `project_id` return a project-not-found error.

**Fix:** run upload, then process, then push, all with the same `project_id`. Inspect the push response, including `insertion_status`, and verify retrieval with the semantic search endpoint. If the ID is wrong, use the same ID as the upload rather than relying on an empty project being created.

## Search and answers

### Search returns `vectordb search error`

**Cause:** the collection does not exist (nothing was pushed), or the query embedding failed.

**Fix:** confirm that the indexing push completed successfully for the same `project_id`, then inspect the API logs and verify the query embedding provider and model configuration.

### Answer returns `rag answer error`

**Cause:** the generation provider returned no text or failed.

**Fix:** confirm search works for the same question and project. Then check the generation model ID, API key, `OPENAI_API_URL`, and the API log.

### Answer returns `NO_RELEVANT_CONTEXT`

**Cause:** retrieval returned no chunks, or every retrieved chunk scored below the optional `RETRIEVAL_MIN_SCORE` setting. Generation is intentionally skipped in this case.

**Fix:** inspect the semantic-search results and scores. Leave `RETRIEVAL_MIN_SCORE` unset to disable filtering, or calibrate a threshold against representative answerable and unanswerable questions with `python -m eval.calibrate_threshold`. Cosine similarity is in `[-1, 1]`; dot-product scores have no fixed range. Calibration is a small retrieval-only snapshot and does not call the generation model.

### Answers are in the wrong language or ignore the documents

**Cause:** the retrieved chunks are irrelevant, or the embedding model does not cover the document language.

**Fix:** use a multilingual embedding model for Arabic content, then re-index with `"do_reset": 1`. Inspect what retrieval returned with the search endpoint, and review `full_prompt` in the answer response to see exactly what the model received.

## Models and providers

### Ollama is unreachable from Docker

**Cause:** `localhost` inside the `fastapi` container is the container itself, not your machine.

**Fix:** set:

```ini
OPENAI_API_URL="http://host.docker.internal:11434/v1"
```

On Linux, also add this to the `fastapi` service in `docker/docker-compose.yml`:

```yaml
    extra_hosts:
      - "host.docker.internal:host-gateway"
```

Make sure Ollama listens on an address reachable from the container, and that you pulled both the generation and the embedding model.

### Provider returns authentication or "model not found" errors

**Cause:** wrong key, wrong `*_BACKEND` pairing, or a model name your provider does not offer.

**Fix:** check the key variable for the chosen backend (`COHERE_API_KEY` or `OPENAI_API_KEY`), and confirm the model name in the provider's current model list.

## Vector store


### Searches are slow on a large project

**Cause:** below `VECTOR_DB_PGVEC_INDEX_THRESHOLD` rows, pgvector scans every row exactly.

**Fix:** lower the threshold so an HNSW index is created sooner, then push again. The index is created after inserts once the row count reaches the threshold.

## Monitoring

### A Prometheus target shows as DOWN

**Fix:** open `http://localhost:9090/targets`. Targets use Docker service names (`fastapi:8000`, `node-exporter:9100`, `postgres-exporter:9187`), so they only resolve inside the Compose network. Confirm the service is running with `docker compose ps`.

### Grafana shows no data

**Fix:** add a Prometheus data source with URL `http://prometheus:9090` (the service name, not `localhost`). See [Monitoring](Monitoring.md).

### Cannot log in to Grafana

**Fix:** use the admin credentials from `envv/.env.grafana`. They are applied when the Grafana volume is first created; changing the file later does not change an existing password. Reset the password in the existing Grafana instance rather than deleting the volume, which also removes its persisted dashboards and settings.

## Still stuck?

Open an issue and include: how you run the project (Docker or local), your provider and vector store settings (**without secrets**), the exact request, and the relevant log lines.

### DOCX upload or processing fails

**Cause:** DOCX support is disabled when the optional `python-docx` dependency is absent. Password-protected Word documents, legacy `.doc` files (including files renamed to `.docx`), and invalid DOCX packages are rejected.

**Fix:** install the `docx` extra (or build with `EXTRAS=docx`) and upload an unencrypted, valid `.docx` file with the matching Office Open XML MIME type. Check `GET /formats` to confirm that `.docx` is listed as supported.


### XLSX processing fails

**Cause:** The workbook is invalid, exceeds `XLSX_MAX_CELLS`, or contains no non-empty data rows after its header. A worksheet may also be skipped because it is hidden.

**Fix:** Open and resave the workbook as `.xlsx`, check the configured cell limit, and set `XLSX_SKIP_HIDDEN_SHEETS=false` if hidden worksheets should be ingested. Formula cells are read using cached values; recalculate and save the workbook in Excel or another spreadsheet application if formula results are missing. `.xls` and `.xlsm` files must be converted to a non-macro-enabled `.xlsx` workbook. See [Configuration](Configuration.md#document-processing).


### EPUB upload or processing fails

**Cause:** EPUB support is disabled when one of the optional `ebooklib`, `beautifulsoup4`, or `lxml` dependencies is absent. The loader also rejects malformed packages, EPUBs containing `META-INF/encryption.xml`, and books whose extracted text or decompressed EPUB package content exceeds the configured safety limits. Image-only chapters contain no extractable text.

**Fix:** install the `epub` extra (or build with `EXTRAS=epub`), check `GET /formats`, and upload a valid, unencrypted `.epub` file with MIME type `application/epub+zip`. Increase `EPUB_MAX_CHARS` only when the book is trusted and the worker has sufficient memory. Scanned or image-only content requires OCR, which is not provided by this loader.
