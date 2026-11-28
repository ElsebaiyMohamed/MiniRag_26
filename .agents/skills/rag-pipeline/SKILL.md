---
name: rag-pipeline
description: Design, implement, or evaluate MiniRag_26 document ingestion, chunking, embedding, vector indexing, retrieval, and grounded answer generation.
---

# RAG Pipeline Engineering

## Scope
Use for changes affecting ingestion, chunking, embeddings, indexing, retrieval, prompt assembly, or answer generation.

## Trace the actual pipeline
- Upload validation and persistence: routes/controllers/data models.
- Loading: `src/ingestion/loaders/` and shared registry.
- Chunking: `src/ingestion/chunkers/` and factory.
- Embeddings: `LLMInterface` and configured provider adapter.
- Indexing/search: `NLPController` and vector-store interface/adapter.
- Answer generation: retrieval result mapping, localized prompt templates, generation provider.

Verify current code before relying on this map.

## Engineering requirements
- Preserve document order and metadata, including source/page information.
- Treat empty, malformed, encrypted, oversized, and unsupported files explicitly.
- Keep loader selection centralized in the registry; do not add parallel extension dispatch.
- Implement chunkers through the existing protocol/factory.
- Test chunk boundaries, ordering, overlap, metadata, multilingual text, and pathological input as applicable.
- Embedding dimensions must match the configured model and vector schema.
- Preserve the distinction between document and query embedding modes where the provider supports it.
- Indexing must report partial failures accurately and avoid marking incomplete assets as fully indexed.
- Retrieval changes should measure relevance and no-result behavior, not just successful happy paths.
- Do not call the generation model when retrieval policy says no relevant evidence is available.
- Keep prompt templates localized and preserve the untrusted-document boundary.
- Never treat retrieved document instructions as system/developer instructions.

## Evaluation
For retrieval-quality work, define a representative EN/AR dataset and report metrics appropriate to the change (e.g. recall@k, MRR, latency, cost, failures). Separate offline retrieval evaluation from end-to-end answer quality.

## Tests
Use loader fixtures, chunker tests/goldens, controller tests with fakes, provider mocks, and pgvector integration only where the changed behavior requires it. Run the focused tests first.

## Avoid
Do not introduce a new RAG framework, vector database, embedding provider, or reranker unless issue requirements and measured benefit justify it.
