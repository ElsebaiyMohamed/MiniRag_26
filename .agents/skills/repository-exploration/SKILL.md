---
name: repository-exploration
description: Map MiniRag_26 architecture and trace a requested behavior efficiently without repeatedly scanning unrelated files.
---

# Repository Exploration

## Goal
Build the minimum accurate mental model needed for the task.

## Workflow
1. Confirm repository, branch, and current working tree/ref.
2. Read the task and identify likely entry point(s).
3. Start with the relevant README/development doc and one entry-point file.
4. Trace imports and calls outward only as needed:
   - HTTP: `src/routes/`
   - business logic: `src/controllers/`
   - persistence: `src/models/`
   - ingestion: `src/ingestion/`
   - model providers: `src/stores/llm/`
   - vector store: `src/stores/vectordb/`
   - startup/config: `src/main.py`, `src/helpers/config.py`
5. Locate tests by behavior and fixture names; inspect only relevant tests.
6. Record exact paths, classes, functions, contracts, and unknowns.
7. Stop when the current behavior, integration point, side effects, and test strategy are known.

## Repository-specific facts to verify, not assume
- Current route/controller architecture uses app-lifespan clients.
- LLM generation and embedding provider settings are independent.
- pgvector is the current vector store adapter.
- Loader and chunker registries/factories are used.
- Planned application-layer use cases may not yet exist.

## Efficient search
Prefer targeted path listings, symbol search, and narrow file reads over dumping the full repository. Never repeatedly read the same file unless it changed or a missing section is needed.

## Output
Provide a compact map:
- execution path;
- relevant files;
- current contract;
- tests;
- risks/unknowns.

Do not modify files during an exploration-only request.
