---
name: provider-integration
description: Add or change LLM or vector-store adapters in MiniRag_26 while preserving interfaces, factory wiring, configuration, and mock-based tests.
---

# Provider Integration

## First decision
Check whether the requested service is already compatible with the OpenAI API. If so, existing OpenAI-compatible configuration may be sufficient; do not create a redundant provider.

## LLM provider workflow
1. Read `LLMInterface.py`, existing Cohere/OpenAI providers, provider factory, enums, settings, env examples, and provider tests.
2. Implement every interface contract, including model setters, async generation, async embeddings, prompt construction, response parsing, and result schema.
3. Respect document/query embedding modes when relevant.
4. Apply request timeout and explicit provider error handling.
5. Register provider enum, export, and factory construction.
6. Add settings and validation where needed.
7. Update both env examples, configuration docs, provider guide, and changelog.
8. Add mocked SDK tests for success, malformed response, timeout, API error, and embedding input variants.

## Vector-store workflow
1. Read `VectorDBInterface`, PgVector adapter, factory, enums, and integration tests.
2. Implement the full interface and lifecycle.
3. Preserve IDs, metadata, collection isolation, search semantics, and deletion behavior.
4. Add adapter unit tests and integration tests for actual database semantics.
5. Update configuration and provider documentation.

## Rules
- Controllers must not import concrete provider SDKs/adapters.
- Do not make live provider network calls in unit tests.
- Do not log API keys, raw secrets, or sensitive document content.
- Avoid new SDK dependencies when an existing compatible adapter suffices.
