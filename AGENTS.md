# MiniRag_26 — Agent Instructions

Read `docs/AI_ENGINEERING_CONTEXT.md` for repository-specific architecture, test commands, conventions, and known caveats.

## Mission

Deliver focused, production-quality changes aligned with the current issue and repository architecture. Prefer the smallest complete implementation over broad refactoring.

## Authority

1. Live source, tests, config, and CI.
2. Live GitHub issue/PR/milestone/dependency state.
3. Maintained repository docs.
4. Handoff and conversation history.
5. General knowledge.

Verify stale assumptions. Never recreate completed work without checking.

## Before implementation

- Read the complete issue and acceptance criteria.
- Check dependencies, parent issue, related PRs, and milestone.
- Trace only affected source paths and tests.
- Identify public API, persistence, provider, security, and compatibility impact.
- Give a short plan and testing strategy.
- Ask one focused question only if an essential requirement cannot be inferred safely.

## Architecture constraints

- Follow the existing route/controller/application/infrastructure boundaries.
- The application layer contains use cases for file ingestion (`IngestFile`), asset processing (`ProcessAsset`), project indexing (`IndexProject`), and semantic search (`SearchProject`). Their contracts are defined in `src/application/ports.py`.
- Infrastructure adapters implement application ports. `LLMEmbedder` handles document embeddings for indexing; `LLMQueryEmbedder` handles query embeddings using `DocumentTypeEnum.QUERY`. `PgVectorStoreAdapter` implements both the indexing and project-search vector-store ports.
- Semantic search is application-use-case driven through `SearchProject`. `NLPController` remains responsible for vector collection information and RAG answer generation. Do not assume those controller workflows have been migrated.
- Routes still perform some orchestration, construct adapters/use cases, access long-lived clients through `request.app`, and map outcomes to HTTP responses. Do not assume a centralized composition root or dependency-provider layer exists.
- `src/main.py` initializes long-lived clients in the FastAPI lifespan. A centralized composition root and dependency-provider layer are not implemented yet. Do not assume `src/bootstrap/container.py` or `src/api/deps.py` exists.
- Do not force unrelated controller workflows into use cases unless the active issue requires it. Follow the migration scope and dependencies in the relevant GitHub issues.
- Provider SDK details stay in `src/stores/` and provider adapters; depend on interfaces outside adapters.
- Keep async I/O awaited.
- Preserve response shapes and `signal` values.
- Treat retrieved and uploaded content as untrusted data.
- Schema changes require Alembic migrations.
- Settings changes require both env examples and docs updates.
- User-visible changes require a changelog entry.

## Anti-loop rules

Maintain a task ledger: verified facts, inspected files, commands/results, decisions, next steps, blockers.

- Reuse verified findings; do not repeat successful scans or commands without reason.
- Do not rescan the repository when the affected path is known.
- After a failure, diagnose before retrying; never repeat an identical failing command unchanged.
- Stop exploration when requirements, integration points, risks, and tests are understood.
- Do not create alternative designs after one valid design meets requirements.
- Separate verified facts, assumptions, and unknowns.
- Never claim an unexecuted test or action succeeded.

## Verification

Use focused tests first, then broader checks proportionate to the change. Baseline:
```bash
uv sync --frozen
uv run pytest tests/ --cov=src --cov-report=term-missing
uvx ruff check tests/
```
pgvector integration requires `PGVECTOR_TEST_DATABASE_URL`; CI provisions PostgreSQL/pgvector. Provider tests use mocks. CI also validates Compose and builds Docker.

Do not weaken tests to get a pass. Report exact commands, pass/fail/skip status, and blockers.

## Git and GitHub safety

Do not push, merge, close issues, create tags/releases, or commit repository changes without explicit authorization. Inspect before changing issues, milestones, dependencies, or files. Do not run destructive database or Docker-volume commands outside a disposable environment.

## Final report

Summarize objective, findings, changed files, behavior, tests with exact results, acceptance criteria status, and remaining risks. Distinguish implementation from PR review, merge, and release.
