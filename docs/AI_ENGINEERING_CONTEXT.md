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
- `src/application/use_cases/`: `IngestFile`, `ProcessAsset`, and `IndexProject`.
- `src/infrastructure/adapters/`: local file storage and asset-path resolution, SQLAlchemy repositories, embedding adapter, and pgvector adapter.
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

### Infrastructure adapters

`src/infrastructure/adapters/` currently provides:
- `LocalFileStorage`
- `LocalAssetFileResolver`
- SQLAlchemy project, asset, processing, indexing, and chunk repositories
- `LLMEmbedder`
- `PgVectorStoreAdapter`

The application use cases depend on protocols and application-level data structures from `src/application/ports.py`, rather than importing SQLAlchemy or FastAPI. Do not assume protocols for future search/answer use cases already exist.

### Workflows that remain controller-based

`NLPController` continues to handle:
- vector collection information;
- semantic vector search;
- RAG answer generation.

The corresponding NLP routes construct the controller and use clients from `request.app`. Search and answer use cases have not yet been implemented.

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

The application-layer and composition-root work is tracked in GitHub issues, including #65 (application use cases/ports) and #66 (thin routers/composition root). The presence of the three implemented use cases does not mean those epics are complete: search/answer extraction, import-boundary requirements, composition wiring, dependency providers, and router migration remain subject to the live issue acceptance criteria.

The repository uses `dev` for ongoing integration and `main` as the default/release branch. Verify current branch protection, PR target, and release checklist before any release operation. Do not merge to `main` as part of ordinary development work.
