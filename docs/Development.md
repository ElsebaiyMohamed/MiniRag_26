# Development guide

Loader changes follow the [shared page contract](LoaderPages.md): one document per
page, identical metadata keys, and half-open section/row offsets. Test text
reconstruction, native size precedence, metadata independence and optional extras.
Review intentional loader changes before regenerating chunker characterization
fixtures. Filesystem timestamps and absolute paths are normalized in those fixtures.

How the code is organized, how to run it while you work on it, and the recipes for the most common changes. For first-time setup, follow the README's [local development](../README.md#local-development-uv) section.

## Project layout

```text
src/
├── main.py            # FastAPI app and lifespan
├── api/               # Dependency providers, exception handlers, response mapping
├── bootstrap/         # Composition root and resource lifecycle
├── application/       # Application use cases and ports
│   ├── errors.py
│   ├── ports.py
│   └── use_cases/
│       ├── ingest_file.py
│       ├── process_asset.py
│       ├── process_project.py
│       ├── index_project.py
│       ├── search_project.py
│       └── answer_question.py
├── infrastructure/    # Implementations of application ports
│   └── adapters/
│       ├── asset_file_resolver.py
│       ├── embedding_adapter.py
│       ├── generation_adapter.py
│       ├── rag_prompt_adapter.py
│       ├── file_storage.py
│       ├── repositories.py
│       └── vector_store_adapter.py
├── routes/             # HTTP endpoints: base, data, nlp
├── controllers/        # Existing controller-based workflows
├── ingestion/          # Document loading and chunking
│   ├── loaders/        # LoaderRegistry, MarkdownLoader, PdfLoader, TxtLoader, LoadedDocument
│   ├── chunkers/       # Chunker protocol, Chunk, strategies, and factory
│   └── exceptions.py   # Ingestion-related exceptions
├── models/
│   ├── schemas/        # Pydantic request/response models
│   ├── enums/          # Response signals, provider names, asset types
│   ├── db_schemas/     # SQLAlchemy tables and Alembic migrations
│   └── *DataModel.py   # Database access for projects, assets, chunks
├── stores/
│   ├── llm/            # LLM interface, factory, providers, prompt templates
│   └── vectordb/       # Vector store interface, factory, providers
├── helpers/config.py   # Settings
└── utils/metrics.py    # Prometheus middleware
docker/                 # Compose stack, Dockerfile, Nginx, Prometheus, env examples
docs/                   # This documentation
```

### How a request flows

Routes handle HTTP concerns and delegate application operations to the appropriate component.

- **Routes** validate HTTP input, invoke the relevant use case or controller, and build the JSON response with a `signal`.
- **Application layer** contains use cases and port definitions. `IngestFile` coordinates upload validation, project existence, file storage, and asset creation. `ProcessAsset` coordinates per-asset document loading, chunking, and persistence. `IndexProject` coordinates project indexing. `SearchProject` coordinates query embedding and document retrieval. `AnswerQuestion` coordinates the complete RAG answering workflow by reusing `SearchProject`, building the answer prompt through a prompt-builder port, and invoking generation through an answer-generator port. These use cases depend on application-level ports rather than FastAPI or SQLAlchemy.
- **Infrastructure adapters** implement application ports. `LocalFileStorage` handles uploaded file storage, `LocalAssetFileResolver` resolves stored asset paths, and SQLAlchemy repositories handle database persistence. `LLMEmbedder` and `LLMQueryEmbedder` adapt document and query embedding. `PgVectorStoreAdapter` implements vector insertion and search. `TemplateRAGPromptBuilder` constructs localized RAG prompts, while `LLMAnswerGenerator` adapts the configured generation client.
- **Document ingestion** provides the shared `LoaderRegistry` and configured `ChunkerFactory`. The registry resolves the appropriate loader, and the factory provides the configured chunking strategy.
- **Controllers** retain legacy helpers. `NLPController` still contains a vector-collection inspection helper, but it is not exposed through an HTTP route. Semantic search and RAG answer generation are handled by `SearchProject` and `AnswerQuestion`, respectively.
- **Composition root and dependencies**: `main.py` starts and stops the application through its lifespan. `bootstrap/container.py` constructs long-lived resources and use cases once. `api/deps.py` exposes use-case dependencies through FastAPI `Depends`; routes do not access `request.app` or construct adapters. `api/handlers.py` centrally maps domain errors to HTTP status codes and response signals, while `api/responses.py` maps use-case outcomes to the established JSON response contract.

- The architecture diagrams are in the README.

## Running locally

```bash
uv sync --extra all
cp src/.env.example.app src/.env.app          # then edit it
```

You need a PostgreSQL database with pgvector. The simplest way is to reuse the one from the Docker stack. Create the env files as described in the README quickstart, then start only the database:

```bash
cd docker
docker compose up -d pgvector
```

It is published on `localhost:5432`, so use `POSTGRES_HOST=localhost` in `src/.env.app`.

### Running tests with PostgreSQL

Install all supported document-format dependencies with `uv sync --extra all`. To run tests, including the pgvector integration tests, use the repository's isolated test database:

```powershell
.\scripts\run-tests.ps1
```

The script starts only the Compose `pgvector` service, prepares the dedicated `minirag26test` database, configures `PGVECTOR_TEST_DATABASE_URL`, runs a connection preflight, and then runs pytest in the same PowerShell session. It does not use the application database (`minirag26`) or the retrieval-evaluation database. The first run requires Docker Desktop and the local Docker Compose env files described in the README quickstart. Pass pytest arguments after the script path to narrow the run, for example `.\scripts\run-tests.ps1 tests/unit/ingestion -q`.

CI also tests the slim installation (`uv sync --frozen`), which supports TXT,
Markdown, and CSV. PDF, DOCX, XLSX, and EPUB are disabled when their optional
dependencies are absent; their format-specific tests skip, while registry and
unsupported-upload tests still run. For formats with several missing dependencies,
the disabled reason names the first dependency encountered during import. Tests
must verify that the named dependency is missing without assuming an import order.

### Alembic configuration

The repository provides a shared Alembic configuration template:

`src/models/db_schemas/minirag26/alembic.ini.example`

Before running database migrations locally, create your local configuration file from this template.

**PowerShell:**

```powershell
Copy-Item `
  src/models/db_schemas/minirag26/alembic.ini.example `
  src/models/db_schemas/minirag26/alembic.ini

Run migrations once, then start the API with auto-reload:

```bash
cd src/models/db_schemas/minirag26
uv run alembic upgrade head

cd ../../..                                # back to src/
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000/docs to try every endpoint from the browser.

## Handy checks while developing

| Goal | How |
|---|---|
| Did indexing complete and can the vectors be retrieved? | Inspect `insertion_status` in `POST /api/v1/nlp/index/push/{project_id}`, then verify retrieval with `POST /api/v1/nlp/index/search/{project_id}`. |
| What did retrieval hand to the model? | Read `full_prompt` in the answer response |
| What chunks match a question? | `POST /api/v1/nlp/index/search/{project_id}` |
| Look inside the database | `docker compose exec pgvector psql -U postgres -d minirag26`, then `\dt` |
| Reset one project's vectors | `index/push` with `"do_reset": 1` |
| Reset one project's chunks | `data/process` with `"do_reset": 1` |
| Wipe everything in Docker | `docker compose down -v` (**deletes all volumes**) |

## Retrieval evaluation

The [evaluation guide](../eval/README.md) covers the bilingual automotive corpus, generation scoring and comparisons. Configure a dedicated database in ignored `eval/.env.app`. From the repository root, run `uv run python -m eval.run --dataset eval/datasets/automotive --config eval/.env.app --reset --require-empty-project` for a single retrieval run on a fresh project. Reports go to `eval/results/`.

## Recipes

### Add or change an endpoint

1. Add request and response models in `src/models/schemas/` and export them in `__init__.py`.
2. Add any new outcome strings to `ResponseSignal` in `src/models/enums/ResponseEnums.py`.
3. Put application business workflows in an application use case with required ports and infrastructure adapters. Use an existing controller when the workflow remains controller-based. Keep the route responsible for HTTP input, use-case invocation, and response mapping.
4. Add the route to the matching router in `src/routes/`. A new router file must also be included in `main.py`.
5. Update [API reference](Api.md) and regenerate `docs/Openapi.json` (the command is at the bottom of that file).

Signal strings are part of the public API. Changing an existing one is a breaking change and belongs in the changelog.

### Add an application use case

1. Define the use case in `src/application/use_cases/`.
2. Define the required interfaces in `src/application/ports.py`. Keep the use case independent of infrastructure implementations.
3. Add application-specific exceptions to `src/application/errors.py` when needed.
4. Implement the required ports in `src/infrastructure/adapters/`.
5. Wire the use case in `src/bootstrap/container.py` and expose it through `src/api/deps.py`; do not construct adapters in route functions.
6. Add unit tests for the use case using fake or in-memory port implementations, and add route tests using `app.dependency_overrides` for the HTTP integration.

Application use cases must not depend on FastAPI or SQLAlchemy. Infrastructure adapters are responsible for database and filesystem operations.

For asset processing, `ProcessProject` validates the project, selects uploaded assets (or resets all assets when requested), and coordinates concurrency and per-file result aggregation. `ProcessAsset` resolves each stored file path, selects a document loader and chunker, and delegates persistence to the asset processing repository. Synchronous document loading and chunking run in a worker thread. The repository handles chunk insertion and the asset status update within one database transaction.

For project indexing, `IndexProject` validates project existence, retrieves assets through `AssetRepository`, retrieves chunks through `ChunkRepository` in pages, sends each page to `Embedder`, and inserts the resulting vectors through `VectorStore`. `SqlAlchemyAssetRepository` is the single SQLAlchemy adapter for asset creation, retrieval, and status updates; the separate `AssetIndexRepository` and `SqlAlchemyAssetIndexRepository` have been removed to avoid duplicate repository responsibilities. `SqlAlchemyChunkRepository`, `LLMEmbedder`, and `PgVectorStoreAdapter` provide the remaining indexing adapters.

For semantic search, `SearchProject` uses `QueryEmbedder` to generate a query embedding and `ProjectSearchVectorStore` to retrieve project documents. `LLMQueryEmbedder` maps the embedding provider result into `QueryEmbeddingResult` and `EmbeddingTelemetry`, while `PgVectorStoreAdapter` maps provider results into `RetrievedChunk` objects.

For RAG answering, `AnswerQuestion` reuses `SearchProject` rather than duplicating query embedding or vector retrieval. It handles the search outcomes, delegates prompt construction to `RAGPromptBuilder`, and delegates LLM invocation to `AnswerGenerator`. Pgvector retrieval selects the JSONB metadata column, `PgVectorStoreAdapter` carries it into `RetrievedChunk`, and `TemplateRAGPromptBuilder` serializes it as JSON alongside the chunk text in the localized templates. Both values remain inside untrusted-content boundaries; CDATA terminators are escaped before interpolation. The generation adapter maps provider-specific results into application-level generation results and telemetry.

The composition root constructs the answer use case and its adapters. `SearchProject` validates project existence before embedding or retrieval. The route receives `AnswerQuestion` through dependency injection and maps its result to the existing HTTP status codes, response signals, telemetry, and optional debug fields. The application use case does not depend on FastAPI, SQLAlchemy, or provider-specific models.

Query embedding must use `DocumentTypeEnum.QUERY`, not the document embedding mode used by `LLMEmbedder` during indexing. Keep query embedding and document embedding behavior separate.

The use case returns framework-independent outcomes and does not import FastAPI, SQLAlchemy, or provider-specific models. The route maps these outcomes to the existing HTTP status codes, response signals, and JSON structure. An empty result list is a successful search response; a missing collection or vector-store failure is a search error.

The indexing use case is independent of FastAPI and SQLAlchemy. The current route uses a page size of 10 and the configured pgvector backend. If any page fails for an asset, the use case removes that asset's vectors from the collection and leaves its status as `CHUNKED`; other assets can continue to be indexed.

### Add a setting

Follow the steps in [Configuration](Configuration.md#adding-a-new-setting).

### Change the database schema

1. Edit or add a model in `src/models/db_schemas/minirag26/schemas/`, and make sure it is imported in that package's `__init__.py`.
2. Generate a migration:

   ```bash
   cd src/models/db_schemas/minirag26
   uv run alembic revision --autogenerate -m "short description"
   ```

3. **Read the generated file.** Autogenerate misses some changes and can include unwanted ones.
4. Apply it with `uv run alembic upgrade head`.
5. In Docker, migrations run on container start. Rebuild the image so the new migration is included: `docker compose up -d --build`.

The per-project vector tables created by the pgvector provider are not managed by Alembic. They are created at runtime when a project is indexed.

### Add an LLM provider, vector store, or prompt language

See [Adding a provider](Adding%20a%20provider.md).

### Built-in document loaders

The default loader registry currently supports:

| Loader      | Format | Implementation                                         | Output                            |
|-------------|--------|--------------------------------------------------------|-----------------------------------|
| `TxtLoader` | `.txt` | Python standard library (`Path.read_text`) using UTF-8 | One `LoadedDocument` per file |
| `PdfLoader` | `.pdf` | PyMuPDF (`pymupdf`) | One `LoadedDocument` per PDF page |
| `MarkdownLoader` | `.md`, `.markdown` | `charset-normalizer` encoding detection | One `LoadedDocument` per file; strips YAML front matter and HTML comments while preserving Markdown text |

Each `LoadedDocument` contains extracted text and metadata. PDF metadata includes the resolved source path, file path, zero-based page number, and total page count. Available PDF creation and modification dates are normalized to ISO format.

PDF handling behavior:

- Encrypted PDFs raise `UnsupportedFile`.
- PDFs that cannot be opened raise `UnsupportedFile`.
- Repaired PDFs with no recoverable pages are rejected.
- Image-only or scanned PDFs are not OCR-processed. Their pages are returned with empty extracted text.
- Pages with no text are preserved rather than silently discarded.

`UnsupportedFile` represents a supported format that could not be processed. `UnsupportedUploadType` represents a file extension for which no loader is registered.

The golden fixture generator in `scripts/generate_chunker_goldens.py` uses the same native loaders as the application. When loader behavior intentionally changes, regenerate and review the affected golden fixtures.


### Add a new file type

Document loaders are registered in `src/ingestion/loaders/`. The same registry is used by upload validation and document processing.

To add a format:

1. Create a loader class implementing `DocumentLoader` from `src/ingestion/loaders/base.py`.
2. Declare its supported `extensions` and `mime_types`.
3. Implement `load(path)` and return `LoadedDocument` instances.
4. Register the loader in `create_default_loader_registry()` in `src/ingestion/loaders/__init__.py`.
5. Add the MIME type to `FILE_ALLOWED_EXTENTIONS` in the environment examples and update the configuration documentation.
6. Add loader, registry, upload-validation, and processing tests.

The registry is created once during application startup and shared by upload validation and the `ProcessAsset` use case. Do not create a global registry at module import time.

### Add a chunking strategy

Chunkers implement the `Chunker` protocol in `src/ingestion/chunkers/base.py`. A chunker accepts
loaded documents, `chunk_size`, and `chunk_overlap`, and returns ordered `Chunk` objects containing
text and metadata.

1. Implement the protocol in `src/ingestion/chunkers/`.
2. Register the strategy name in `create_default_chunker_factory()` in `src/ingestion/chunkers/__init__.py`.
3. Add tests for chunk boundaries, ordering, metadata, and overlap behavior.
4. Document the strategy name and behavior in the API reference.

The built-in factory registers the character-only `default` strategy. It slices loaded text verbatim with hard character limits and exact overlap across pages, sections, sheets, and chapters of one file. It never crosses source files. Exact page/content ranges preserve attribution; see [Chunking](Chunking.md). The process endpoint requires `chunk_size > 0` and `0 <= overlap_size < chunk_size`.

The factory additionally registers `recursive` for structure-aware EN/AR cuts.
Shared range handling lives in the base character implementation; recursive
chunking only selects window boundaries. Embedding adapters apply the same opt-in
Arabic normalization to document and query text. See [Recursive chunking](RecursiveChunking.md).

## Testing

Run the full suite, including pgvector integration tests, with:

```powershell
.\scripts\run-tests.ps1 --cov=src --cov-report=term-missing
uvx ruff check tests/
```

The test suite includes application use-case unit tests, infrastructure adapter tests, API route tests using FastAPI dependency overrides, lifespan tests, repository integration tests, and provider tests.

- Application use-case tests use fake implementations of the required ports. ProcessAsset tests cover successful processing, missing files, empty documents, empty chunks, unsupported loaders, loader failures, and persistence failures.
- `IndexProject` tests cover paginated chunk retrieval, successful indexing, partial insertion failures, embedding failures, projects without files, assets requiring chunking, collection creation failures, and reset/reindex behavior.
- Indexing adapter tests verify SQLAlchemy asset and chunk mapping, embedding result mapping, and pgvector collection creation, asset-vector deletion, and insertion operations.
- Asset file resolver tests cover stored path resolution and invalid or unsafe paths.
- Asset processing repository integration tests verify chunk persistence and transactional asset status updates against PostgreSQL.
- API route tests override each use-case dependency with a fake and verify response status, signal, payload shape, and centralized domain-error handling. They do not start infrastructure clients.
- Lifespan tests verify that the container is built once, exposed to requests, closed during shutdown, and cleared from application state.
- Provider tests use mocked SDK clients and do not require API keys or external network calls.
- The pgvector integration tests use a real PostgreSQL database with the pgvector extension. `scripts/run-tests.ps1` prepares the isolated `minirag26test` database and sets `PGVECTOR_TEST_DATABASE_URL`; direct pytest runs skip these tests unless that variable is set.
- CI starts a PostgreSQL pgvector service for integration testing.

CI starts a separate PostgreSQL pgvector service and supplies its own disposable test database URL.

## Code style

Ruff is used in CI for the test suite. Until source-wide linting is enabled, match the style of the surrounding code, and keep these conventions:

- Routes stay thin. Application operations such as file ingestion, asset processing, indexing, semantic search, and RAG answering belong in use cases. `NLPController` retains a legacy collection-inspection helper that is not exposed through the HTTP API.
- Application use cases depend on ports, not infrastructure implementations.
- Infrastructure adapters implement application ports and contain database and filesystem-specific operations.
- Provider-specific code stays inside `stores/`. Controllers talk to interfaces only.
- Async I/O methods on stores, repositories, and storage adapters must be awaited. Synchronous document loading and chunking in `ProcessAsset` run through `asyncio.to_thread`.
- Map domain exceptions centrally through `src/api/handlers.py`; map framework-independent use-case outcomes through `src/api/responses.py`. Preserve the public `signal` values and log internal failures without exposing exception details.

Expanding Ruff coverage to application source requires resolving the existing lint findings there.

## Commits and pull requests

Use conventional commits:

```text
type(scope): short summary
```

Types in use: `feat`, `fix`, `refactor`, `docs`, `chore`. Keep unrelated changes in separate commits, and add a line to `Changelog.md` under *Unreleased* for anything user-visible.

## Releasing

1. Move the *Unreleased* entries in `Changelog.md` under a new version heading with the date.
2. Update the version in `pyproject.toml`. The application reads its version from package metadata, falling back to `pyproject.toml`; `APP_VERSION` is deprecated and ignored.
3. Commit, then tag: `git tag vX.Y.Z && git push --tags`.
4. Publish a GitHub release with the changelog section as the notes.

Versioning follows [Semantic Versioning](https://semver.org). The older tags in the repository (`minirag-mongodv-v1`, `minirag26-mongodb-v1`, `minirag26-postgresql-pgvector-v2`) are course checkpoints, not releases.
