# MiniRag_26 — Repository Context (verified 2026-11-28)

Repository: https://github.com/ElsebaiyMohamed/MiniRag_26
Default branch: `main` (live repository metadata).
Repository version in `pyproject.toml` at inspection: `1.3.0`.
Python requirement: `>=3.13.14`.

## Stack

Python, uv, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, SQLAlchemy async, PostgreSQL, asyncpg, Alembic, pgvector, Cohere SDK, OpenAI SDK / OpenAI-compatible endpoints (including Ollama), PyMuPDF, Docker Compose, Nginx, Prometheus, Grafana.

## Current code layout

- `src/main.py`: FastAPI app and lifespan/composition of long-lived clients.
- `src/routes/`: base, data, and NLP HTTP routers.
- `src/controllers/`: BaseController, DataController, ProcessController, NLPController, ProjectController.
- `src/ingestion/loaders/`: DocumentLoader, LoaderRegistry, TXT/PDF/Markdown loaders.
- `src/ingestion/chunkers/`: Chunker protocol, default newline chunker, factory.
- `src/models/`: data models, Pydantic schemas, enums, SQLAlchemy schemas and Alembic.
- `src/stores/llm/`: LLMInterface, LLMProviderFactory, Cohere/OpenAI providers, prompt parser and EN/AR templates.
- `src/stores/vectordb/`: VectorDBInterface, VectorDBProviderFactory, PgVector adapter.
- `src/helpers/config.py`: settings.
- `src/utils/metrics.py`: Prometheus integration.
- `tests/`: pytest suite and fixture corpus.
- `docs/`: Development, API, Configuration, Deployment, Monitoring, Troubleshooting, provider guide and changelog.

## Current architecture versus roadmap

Current request flow documented in `docs/Development.md`:
`route -> controller -> data model (PostgreSQL) / LLM client / vector store client`.

Clients are initialized in FastAPI lifespan and accessed through `request.app` by current routes. The roadmap includes an application layer with use cases and ports; do not assume this refactor is already implemented. Inspect current source before every architecture-sensitive change.

LLM generation and embedding backends are configured independently. Controllers should use provider interfaces; provider-specific SDK behavior belongs in provider adapters. pgvector is the only current vector-store implementation.

Document loading uses a shared registry. The current default registry supports TXT, PDF, and Markdown based on current README/tree; verify the actual registry before adding or changing formats. Chunking uses a strategy protocol/factory; the built-in default is newline-based. The development guide states its overlap argument is currently accepted but not applied; verify before relying on that statement in future work.

RAG prompt construction wraps retrieved document content as untrusted data. Preserve this security boundary.

## Tests and CI

Test files include:
- `test_answer.py`
- `test_api_workflow.py`
- `test_app_lifespan.py`
- `test_chunker.py`
- `test_chunker_golden.py`
- `test_data_models_integration.py`
- `test_docs_drift.py`
- `test_llm_providers.py`
- `test_loader_registry.py`
- `test_markdown_loader.py`
- `test_metrics.py`
- `test_nlp_controller.py`
- `test_pdf_loader.py`
- `test_pgvector_integration.py`
- `test_process_controller.py`
- `test_processing_concurrency.py`
- `test_templates.py`
- `test_upload.py`
- `test_version.py`

CI currently:
- installs Python 3.13.14 and `uv sync --frozen`;
- provisions `pgvector/pgvector:0.8.7-pg18-trixie`;
- runs golden fixture generation;
- runs pytest with coverage;
- runs Ruff on `tests/`;
- validates Docker Compose config and builds the app image.

Local commands documented:
```bash
uv sync
uv run pytest tests/ --cov=src --cov-report=term-missing
uvx ruff check tests/
```

Set `PGVECTOR_TEST_DATABASE_URL` to run the real pgvector integration test locally. Provider tests use mocked SDK clients and should not require live credentials.

## Important project conventions

- Routes parse/validate input, call controllers, and map outcomes to JSON responses with a `signal`.
- Signal strings are public API contract; changing one is potentially breaking.
- Async store and data-model I/O must be awaited.
- Follow surrounding style; CI currently lints tests, not all application source.
- Use conventional commits: `type(scope): short summary`; documented types include feat, fix, refactor, docs, chore.
- User-visible changes belong in `docs/Changelog.md` under Unreleased.
- New settings must be added to Settings, both environment examples, configuration docs, and changelog.
- New endpoints require request/response schemas, response signal handling, route/controller integration, API docs, and OpenAPI artifact update as appropriate.
- Database model changes require an Alembic migration; inspect generated migrations manually.

## Known verification caveat

At inspection, `.github/workflows/ci.yml` push trigger listed `master` and `release/1.2.0`, while repository metadata reports default branch `main`; pull requests target `master`. This mismatch should be reported and verified when CI/branch behavior is relevant. Do not silently change workflow branch filters as part of unrelated tasks.

## Roadmap context

A prior handoff records roadmap restructuring and dependency setup as completed, including milestone v1.7.0 and release issue #107. Treat that as historical context and inspect current GitHub state before any roadmap or dependency operation. Do not redo the restructuring without evidence it is missing.
