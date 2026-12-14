# MiniRag_26 — Repository Context (verified 2026-12-10)

Repository: https://github.com/ElsebaiyMohamed/MiniRag_26
Default branch: `main`; active integration/development branch: `dev`.
Repository version in `pyproject.toml` at inspection: `1.5.0`.
Python requirement: `>=3.13.14`.

## Stack

Python, uv, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, SQLAlchemy async, PostgreSQL, asyncpg, Alembic, pgvector, Cohere SDK, OpenAI SDK / OpenAI-compatible endpoints (including Ollama), PyMuPDF, Docker Compose, Nginx, Prometheus, Grafana.

## Current code layout

- `src/main.py`: FastAPI application and lifespan; installs domain exception handlers and routers.
- `src/bootstrap/container.py`: composition root; creates long-lived infrastructure resources, adapters, repositories, and application use cases once per lifespan, and owns shutdown cleanup.
- `src/api/deps.py`: FastAPI `Depends` providers for the application container and each use case.
- `src/api/handlers.py`: centralized mapping from application domain errors to HTTP status codes and `ResponseSignal` values.
- `src/api/responses.py`: mapping from framework-independent use-case results to the existing JSON response contracts.
- `src/application/`: framework-independent ports, errors, DTOs, and use cases.
- `src/application/use_cases/`: `IngestFile`, `ProcessAsset`, `ProcessProject`, `IndexProject`, `SearchProject`, and `AnswerQuestion`.
- `src/infrastructure/adapters/`: local file storage and path resolution, SQLAlchemy repositories, document/query embedding adapters, prompt/generation adapters, and pgvector adapter.
- `src/routes/`: base, data, and NLP HTTP routers. Routes do not read `request.app` or construct adapters/repositories.
- `src/controllers/`: legacy controller classes; `NLPController` still contains collection-inspection helpers not exposed through the current HTTP routes.
- `src/ingestion/loaders/`: DocumentLoader, LoaderRegistry, TXT/Markdown/CSV loaders, and optional PDF/DOCX/XLSX/EPUB loaders.
- `src/ingestion/chunkers/`: Chunker protocol, default character chunker, factory.
- `src/models/`: data models, Pydantic schemas, enums, SQLAlchemy schemas and Alembic.
- `src/stores/llm/`: LLMInterface, LLMProviderFactory, Cohere/OpenAI providers, prompt parser and EN/AR templates.
- `src/stores/vectordb/`: VectorDBInterface, VectorDBProviderFactory, pgvector provider.
- `src/helpers/config.py`: settings.
- `src/utils/metrics.py`: Prometheus integration.
- `tests/`: application and adapter unit tests, dependency-override API tests, lifespan tests, integration tests, and fixture corpus.
- `docs/`: Development, API, Configuration, Deployment, Monitoring, Troubleshooting, provider guide and changelog.

## Current architecture

Loader update: all supported formats emit page-scoped documents with identical
metadata keys; see `docs/LoaderPages.md`. `pagination.py` owns deterministic fallback
layout, file/page totals and half-open section/row spans. DOCX heading changes can
share a page; EPUB chapters may span logical pages. Page layout is configured in
Settings and wired by the composition root. The default chunker slices exact character windows across pages of one file, with
exact overlap and clipped `page_ranges`/`content_spans`; see `docs/Chunking.md`.
An opt-in `recursive` strategy selects EN/AR structural boundaries using the same
range attribution. `CHUNKER` selects the strategy for omitted/null process inputs;
explicit requests override it. `AR_NORMALIZE` runs symmetrically in document/query
embedding adapters, preserving stored text. Defaults remain `default`/`off`.
See `docs/RecursiveChunking.md` for the boundary rules and measured tradeoffs.

The application uses a ports-and-adapters architecture. The FastAPI layer is now thin and dependency-injected. `main.py` starts the application through its lifespan and stores the composed `Container` in `app.state.container`. `bootstrap/container.py` owns construction and cleanup. Routers receive use cases through `api/deps.py`, return mapped results through `api/responses.py`, and do not access `request.app`. `api/handlers.py` centrally maps domain exceptions. Do not reintroduce route-level infrastructure construction or app-attribute lookups.

### Implemented application use cases

- **`IngestFile`** (`src/application/use_cases/ingest_file.py`): validates MIME type and size, ensures the project exists, stores the upload, and creates the asset record through ports.
- **`ProcessProject`** (`src/application/use_cases/process_project.py`): validates project existence, selects uploaded assets or all assets during reset, coordinates chunk reset and processing concurrency, invokes `ProcessAsset`, and aggregates per-file outcomes and metrics data.
- **`ProcessAsset`** (`src/application/use_cases/process_asset.py`): resolves the stored file, loads and chunks it, and delegates atomic chunk persistence/status update to the processing repository. Synchronous loading and chunking run through `asyncio.to_thread`.
- **`IndexProject`** (`src/application/use_cases/index_project.py`): validates project existence, retrieves assets and chunk pages, generates embedding batches, inserts vectors, and maintains per-asset indexing status.
- **`SearchProject`** (`src/application/use_cases/search_project.py`): validates project existence, embeds a search query through `QueryEmbedder`, and retrieves relevant project chunks through `ProjectSearchVectorStore`.
- **`AnswerQuestion`** (`src/application/use_cases/answer_question.py`): reuses `SearchProject`, delegates localized prompt construction to `RAGPromptBuilder`, and delegates generation to `AnswerGenerator`.

All use cases remain independent of FastAPI, SQLAlchemy, and provider-specific models. Pgvector retrieval metadata is propagated through `RetrievedChunk`. Localized RAG prompts include nonempty source, page, section, chapter and table attribution as JSON; repeated page snapshots, exact character spans and layout fields remain in stored/retrieved metadata rather than consuming prompt context. `TemplateRAGPromptBuilder` preserves separate untrusted-content boundaries for both chunk text and metadata.

### Infrastructure adapters and repository responsibilities

`src/infrastructure/adapters/` currently provides:

- `LocalFileStorage` and `LocalAssetFileResolver`.
- `SqlAlchemyProjectRepository` for project creation/existence.
- `SqlAlchemyAssetRepository` for asset creation, project-asset retrieval, and asset status updates across ingestion, processing, and indexing.
- `SqlAlchemyAssetProcessingRepository` for transactional chunk insertion and asset processing-state updates.
- `SqlAlchemyChunkRepository` for paginated chunk reads and project-level chunk deletion.
- `LLMEmbedder` for document embedding during indexing and `LLMQueryEmbedder` for query embedding during search.
- `PgVectorStoreAdapter` for vector insertion, deletion, and search.
- `TemplateRAGPromptBuilder` and `LLMAnswerGenerator` for RAG prompt and generation ports.

The former `AssetIndexRepository` / `SqlAlchemyAssetIndexRepository` duplication was removed. Asset retrieval and status updates belong to `AssetRepository`; chunk reads/deletion belong to `ChunkRepository`; chunk persistence and processing status are atomic through `AssetProcessingRepository`.

`PgVectorStoreAdapter` implements both the `VectorStore` port used by `IndexProject` and the `ProjectSearchVectorStore` port used by `SearchProject`.

`LLMQueryEmbedder` explicitly calls the embedding client with `DocumentTypeEnum.QUERY`. Do not change the document embedding behavior of `LLMEmbedder` when modifying query embedding.

### Remaining controller boundary

`NLPController` retains vector collection information helpers. There is no current collection-info HTTP endpoint. Do not migrate unrelated controller behavior without an issue requiring it. The current data and NLP routes use application use cases rather than the legacy controllers.

### Composition and dependency wiring

`build_container()` in `src/bootstrap/container.py` creates settings, the async database engine/session factory, loader registry, chunker factory, processing semaphore, configured LLM clients, pgvector client, repositories, adapters, and use cases. The vector client is connected before the container is exposed to the app. If construction fails, already-created resources are cleaned up. `Container.close()` disconnects the vector client, closes generation and embedding SDK clients when they expose `aclose()` or `close()`, and disposes the database engine. It attempts every cleanup even when one resource fails.

`src/main.py` exposes the container through `app.state.container` for the duration of the FastAPI lifespan and clears it during shutdown. `src/api/deps.py` exposes individual use cases through `Depends`. Tests should override those dependency providers with fakes; do not attach ad-hoc client attributes to a test app.

Domain errors currently include `UnsupportedUploadType`, `UploadTooLarge`, `FileStorageError`, `AssetAlreadyExists`, and `ProjectNotFound`. Each concrete domain error has exactly one entry in `DOMAIN_ERROR_RESPONSES`. Keep response signal strings stable; `EMBEDDING_GENERATION_ERROR` is now a `ResponseSignal` enum member.

LLM generation and embedding backends are configured independently. Provider-specific SDK behavior belongs in provider implementations/adapters. pgvector is the only current vector-store implementation.

Document loading uses a shared registry. TXT, Markdown, and CSV are always available; PDF, DOCX, XLSX, and EPUB are registered only when their `pdf`, `docx`, `xlsx`, and `epub` optional dependencies are installed. DOCX extraction preserves paragraph/table body order, records heading hierarchy in section metadata, and preserves section context through exact chunk metadata ranges. XLSX workbooks are streamed in read-only mode, grouped independently by worksheet, and preserve worksheet/column context in each chunk. XLSX row grouping, the workbook cell limit, and hidden-sheet filtering use XLSX-specific settings independent of CSV. EPUB follows spine order, emits one document per native or logical page within each XHTML chapter, removes script/style/navigation elements, preserves language and chapter metadata, rejects packages containing `META-INF/encryption.xml`, and enforces extracted-text and decompressed-content limits through `EPUB_MAX_CHARS`. Chunking uses a strategy protocol/factory; the default chunk size is 1000 Unicode characters with hard cuts, verbatim text, and exact overlap. `EMBED_MAX_TOKENS` remains accepted but is ignored by the default chunker. PDF chunk metadata includes `page_start` and `page_end`, retaining `page` as an alias for the start page. The process endpoint validates that `chunk_size > 0` and `0 <= overlap_size < chunk_size`.

## Tests and CI

Test coverage includes:
- application use-case unit tests for ingestion, per-asset/project processing, indexing, search, and answer generation;
- infrastructure-adapter unit/integration tests;
- API route tests using `app.dependency_overrides`;
- FastAPI lifespan/container lifecycle tests;
- loader, chunker, provider, metrics, template, and version tests;
- pgvector integration tests.

CI currently:
- runs on pushes to `master`, `main`, `dev`, and `release/**`, and on pull requests targeting `master`, `main`, or `dev`;
- installs Python 3.13.14 and runs `uv sync --frozen` for the slim matrix variant and `uv sync --frozen --extra all` for the full-format variant;
- provisions `pgvector/pgvector:0.8.7-pg18-trixie`;
- generates chunker golden fixtures;
- runs `uv run pytest tests/ -v --cov=src --cov-report=term-missing`;
- runs `uvx ruff check tests/`;
- validates Docker Compose configuration and builds the application image.

Local commands:
```bash
uv sync --extra all
.\scripts\run-tests.ps1 --cov=src --cov-report=term-missing
uvx ruff check tests/
```

The PowerShell test runner starts the Compose pgvector service, prepares the isolated `minirag26test` database, sets `PGVECTOR_TEST_DATABASE_URL` in-process, runs a connection preflight, and then invokes pytest. It does not use the application or retrieval-evaluation database. Provider tests use mocked SDK clients and should not require live credentials.

## Important project conventions

- Routes parse HTTP input, invoke injected use cases, record route-level metrics where needed, and map use-case outcomes to JSON with a `signal`.
- Do not use `request.app` for dependency lookup; use the providers in `src/api/deps.py`.
- Do not construct repositories or infrastructure adapters inside route functions; wire them in `src/bootstrap/container.py`.
- Signal strings are public API contract; changing one is potentially breaking.
- Async store and data-model I/O must be awaited.
- Follow surrounding style; CI currently lints tests, not all application source.
- Use conventional commits: `type(scope): short summary`; documented types include feat, fix, refactor, docs, chore.
- User-visible changes belong in `docs/Changelog.md` under Unreleased.
- New settings must be added to Settings, both environment examples, configuration docs, and changelog.
- New endpoints require request/response schemas, response signal handling, API docs, and OpenAPI artifact update as appropriate.
- Database model changes require an Alembic migration; inspect generated migrations manually.

## Roadmap context

Issue #66's composition-root and thin-router work is implemented in this branch. The remaining release milestone work is tracked independently. Vector collection inspection remains controller-based and is not part of the current exposed API flow.
