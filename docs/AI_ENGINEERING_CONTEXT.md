# MiniRag_26 — Repository Context (verified 2026-11-28)

Repository: https://github.com/ElsebaiyMohamed/MiniRag_26
Default branch: `main`; active integration/development branch: `dev`.
Repository version in `pyproject.toml` at inspection: `1.3.0`.
Python requirement: `>=3.13.14`.

## Stack

Python, uv, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, SQLAlchemy async, PostgreSQL, asyncpg, Alembic, pgvector, Cohere SDK, OpenAI SDK / OpenAI-compatible endpoints (including Ollama), PyMuPDF, Docker Compose, Nginx, Prometheus, Grafana.

## Current code layout

- `src/main.py`: FastAPI app and lifespan initialization of long-lived clients.
- `src/application/`: application-level ports, errors, and use cases.
- `src/application/ports.py`: framework-independent protocols and data-transfer dataclasses used by the current use cases.
- `src/application/use_cases/`: `IngestFile`, `ProcessAsset`, `IndexProject`, `SearchProject` and `AnswerQuestion`.
- `src/infrastructure/adapters/`: local file storage and asset-path resolution, SQLAlchemy repositories, document and 
  query embedding adapters, `TemplateRAGPromptBuilder`, `LLMAnswerGenerator`, and pgvector adapter.
- `src/routes/`: base, data, and NLP HTTP routers.
- `src/controllers/`: existing controller workflows, including `NLPController`.
- `src/ingestion/loaders/`: DocumentLoader, LoaderRegistry, TXT/PDF/Markdown loaders.
- `src/ingestion/chunkers/`: Chunker protocol, default newline chunker, factory.
- `src/models/`: data models, Pydantic schemas, enums, SQLAlchemy schemas and Alembic.
- `src/stores/llm/`: LLMInterface, LLMProviderFactory, Cohere/OpenAI providers, prompt parser and EN/AR templates.
- `src/stores/vectordb/`: VectorDBInterface, VectorDBProviderFactory, PgVector adapter.
- `src/helpers/config.py`: settings.
- `src/utils/metrics.py`: Prometheus integration.
- `tests/`: pytest suite and fixture corpus.
- `docs/`: Development, API, Configuration, Deployment, Monitoring, Troubleshooting, provider guide and changelog.

## Current architecture and migration boundary

The repository is in a **hybrid architecture** state. The application layer exists and is already used by selected workflows; it is not merely planned. At the same time, the migration is incomplete. Do not describe the whole API as use-case-driven or assume that all controllers have been removed.

### Implemented application use cases

- **`IngestFile`** (`src/application/use_cases/ingest_file.py`): validates the uploaded file's MIME type and size, ensures the project exists through a port, stores the file, and creates its asset record. The upload route constructs the use case with the loader registry, local file storage, and SQLAlchemy repositories.
- **`ProcessAsset`** (`src/application/use_cases/process_asset.py`): resolves the stored file, loads and chunks it, and delegates chunk persistence/status update to an asset-processing repository. Synchronous loading and chunking run through `asyncio.to_thread`. The process route still owns project/file prechecks, reset orchestration, iteration, and response/metrics handling.
- **`IndexProject`** (`src/application/use_cases/index_project.py`): retrieves project assets and chunk pages, generates embedding batches, inserts vectors, and maintains per-asset indexing status. The index-push route still performs project/file prechecks, constructs adapters/use case, and maps outcomes to existing HTTP signals.
- **`SearchProject`** (`src/application/use_cases/search_project.py`): embeds a search query through the `QueryEmbedder` port and retrieves relevant project chunks through the `ProjectSearchVectorStore` port. Returns framework-independent search outcomes, retrieved chunks, and embedding telemetry. The search route constructs the adapters, performs the project existence check, and maps outcomes to the existing HTTP response contract.

### Infrastructure adapters

`src/infrastructure/adapters/` currently provides:

- `LocalFileStorage`
- `LocalAssetFileResolver`
- SQLAlchemy project, asset, processing, indexing, and chunk repositories
- `LLMEmbedder` for document embedding during indexing
- `LLMQueryEmbedder` for query embedding during semantic search
- `PgVectorStoreAdapter` for vector insertion, deletion, and search

`PgVectorStoreAdapter` implements both the `VectorStore` port used by `IndexProject` and the `ProjectSearchVectorStore` port used by `SearchProject`.

`LLMQueryEmbedder` explicitly calls the embedding client with `DocumentTypeEnum.QUERY`. Do not change the document embedding behavior of `LLMEmbedder` when modifying query embedding.

- `TemplateRAGPromptBuilder` for localized prompt construction and untrusted retrieved-document wrapping.

- `LLMAnswerGenerator` for adapting the configured generation client and mapping provider results into application-level generation results and telemetry.

Do not assume that application-level protocols for vector collection information exist. Semantic search already has dedicated application ports and a use case.

### Workflows that remain controller-based

`NLPController` continues to handle vector collection information.

Semantic search and RAG answer generation have been extracted into the `SearchProject` and `AnswerQuestion` application use cases, respectively.

The answer route composes the use case with the search, prompt-building, and generation dependencies. It remains responsible for HTTP response mapping and optional debug output.

Do not assume that collection information has also been migrated into application use cases.

### Composition and dependency wiring

`src/main.py` initializes settings, the async database session factory, loader registry, chunker factory, LLM/embedding clients, and vector-store client in the FastAPI lifespan. Routes currently obtain long-lived clients through `request.app` and construct selected repositories/adapters/use cases inline.

A centralized composition root (for example, `src/bootstrap/container.py`), dependency-provider layer, and centralized domain-error mapping are **not implemented**. Do not import or design against those paths as if they exist. These are tracked as future architecture work (see issues #65 and #66); inspect their current acceptance criteria and dependencies before changing this boundary.

LLM generation and embedding backends are configured independently. Provider-specific SDK behavior belongs in provider implementations/adapters. pgvector is the only current vector-store implementation.

Document loading uses a shared registry. The current default registry supports TXT, PDF, and Markdown; verify the actual registry before adding or changing formats. Chunking uses a strategy protocol/factory; the built-in default is newline-based. The development guide states its overlap argument is currently accepted but not applied; verify before relying on that statement in future work.

RAG prompt construction wraps retrieved document content as untrusted data. Preserve this security boundary.

## Tests and CI

Test coverage includes:
- application use-case unit tests for ingest, process, and index;
- infrastructure-adapter unit/integration tests;
- API workflow and lifespan tests;
- loader, chunker, provider, metrics, template, and version tests;
- pgvector integration tests.

CI currently:
- runs on pushes to `master`, `main`, `dev`, and `release/**`, and on pull requests targeting `master`, `main`, or `dev`;
- installs Python 3.13.14 and runs `uv sync --frozen`;
- provisions `pgvector/pgvector:0.8.7-pg18-trixie`;
- generates chunker golden fixtures;
- runs `uv run pytest tests/ -v --cov=src --cov-report=term-missing`;
- runs `uvx ruff check tests/`;
- validates Docker Compose configuration and builds the application image.

Local commands:
```bash
uv sync
uv run pytest tests/ --cov=src --cov-report=term-missing
uvx ruff check tests/
```

Set `PGVECTOR_TEST_DATABASE_URL` to run the real pgvector integration test locally. Provider tests use mocked SDK clients and should not require live credentials.

## Important project conventions

- Routes handle HTTP concerns and map application/controller outcomes to JSON responses with a `signal`.
- Signal strings are public API contract; changing one is potentially breaking.
- Async store and data-model I/O must be awaited.
- Follow surrounding style; CI currently lints tests, not all application source.
- Use conventional commits: `type(scope): short summary`; documented types include feat, fix, refactor, docs, chore.
- User-visible changes belong in `docs/Changelog.md` under Unreleased.
- New settings must be added to Settings, both environment examples, configuration docs, and changelog.
- New endpoints require request/response schemas, response signal handling, route/controller integration, API docs, and OpenAPI artifact update as appropriate.
- Database model changes require an Alembic migration; inspect generated migrations manually.

## Roadmap context

The application-layer and composition-root work is tracked in GitHub issues, including #65 (application use cases/ports) and #66 (thin routers/composition root). Implemented application use cases include ingestion, asset processing, project indexing, and semantic search.

The architecture migration is not complete. Answer generation and vector collection information remain controller-based. Centralized composition wiring, dependency providers, centralized error mapping, and remaining router migration are still subject to the live issue acceptance criteria.

Before implementing additional architectural changes, inspect the current GitHub issue acceptance criteria and dependencies. Do not treat the presence of `SearchProject` as evidence that the entire NLP controller migration or composition-root work is complete.
