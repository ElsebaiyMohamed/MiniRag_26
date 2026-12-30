# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.8.0] - 2026-12-30

### Added

- Add AST-based 5-layer dependency guard test (`tests/architecture/test_layers.py`) enforcing inward-only imports across `domain`, `application`, `infrastructure`, `api`, and `bootstrap` (`#174`).
- Add pure stdlib `minirag.domain.rag` (`models`, `rules`, `errors`) centralizing retrieval score filtering, localized EN/AR abstention replies, prompt metadata curation, CDATA terminator escaping, and untrusted-document framing; slim `AnswerQuestion` and `TemplateRAGPromptBuilder` to delegate directly with no compatibility aliases (`#172`).
- Add pure stdlib `minirag.domain.indexing` (`models`, `rules`, `errors`) covering provider embedding batch-size clamping, config validation, batch slicing, retry/backoff and `Retry-After` decisions, per-asset rollback accounting, and project outcome resolution; wire `IndexProject` and `bootstrap/container.py` to reuse it (`#171`).
- Add pure stdlib `minirag.domain.ingestion` (`checks`, `errors`, `models`, `pagination`, `chunking`), move chunk-parameter validation out of `routes/data.py` into `ProcessProject`, move upload MIME/size validation into `domain/ingestion/checks.py`, and reuse filename sanitization and safe-asset-name guards in `LocalFileStorage` (`#170`).
- Add pure stdlib `minirag.domain.projects` (`AssetType`, `AssetStatus`, `ProjectAssetSummary`, `ProjectStatusSnapshot`, `plan_processing`, `plan_indexing`) and migrate `ProcessProject`, `IndexProject`, and `IngestFile` off `models.enums` (`#169`).
- Add pure stdlib `minirag.domain.language` (`Language`, `Text`, `NormalizationMode`, `contains_arabic_script`, `detect_language`, `normalize_ar`) and `ErrorCode`/`ApplicationError` mapped centrally in `minirag.api.handlers` (`#168`).

### Changed

- Organize `minirag.application.use_cases` into feature slices (`ingestion/`, `indexing/`, `rag/`, plus `get_available_formats.py`), each with dedicated `ports.py` and frozen `views.py` using immutable `tuple` fields; remove flat `minirag.application.ports` and legacy flat use-case modules with no compatibility shims (`#173`).
- Require positive integer `project_id` (`> 0`) on all five project-scoped data and NLP routes (`upload`, `process`, `push`, `search`, `answer`), returning `422 VALIDATION_FAILED` (`application/problem+json`) for non-integer, zero, or negative IDs, and enforce consistent `404 PROJECT_NOT_FOUND` matrix coverage without creating rows across all non-creating routes (`#91`). Regenerated `docs/Openapi.json` and updated `docs/Api.md`.

### Changed (Breaking)

- Adopt **RFC 9457 Problem Details** (`application/problem+json`) across all `4xx`/`5xx` API error responses (`#208`):
  - Every error response now returns `type` (`urn:minirag:error:<slug>`), `title`, `status`, `detail`, `instance`, and stable machine-readable `code` (plus `errors: [{"field", "message"}]` on `422 VALIDATION_FAILED`, and existing extension members such as `telemetry`, `insertion_status`, and `project_id` where emitted).
  - Retired legacy `DomainError` subclasses (`IngestFileError`, `UnsupportedUploadType`, `UploadTooLarge`, `FileStorageError`, `AssetAlreadyExists`, `ProjectNotFound`) in favor of `ApplicationError(ErrorCode.X, detail)`.
  - `1.x signal -> Problem Details code` mapping: `file type not supported` → `UNSUPPORTED_UPLOAD_TYPE` (`400`), `file size exceeded` → `UPLOAD_TOO_LARGE` (`400`), `invalid chunk params` → `INVALID_CHUNK_PARAMS` (`400`), `failed to insert into vector database` → `INSERT_INTO_VECTORDB_ERROR` (`400`), `project not found` → `PROJECT_NOT_FOUND` (`404`), `project is empty` → `NO_FILES_ERROR` (`404`), `asset already exists` → `ASSET_ALREADY_EXISTS` (`409`), `file upload failed` → `FILE_STORAGE_ERROR` (`500`), `EMBEDDING_GENERATION_ERROR` → `EMBEDDING_GENERATION_ERROR` (`502`), `vectordb search error` → `VECTORDB_SEARCH_ERROR` (`502`), `rag answer error` → `RAG_ANSWER_ERROR` (`502`).
  - Regenerated `docs/Openapi.json` and updated `docs/Api.md`.

### Removed

- Remove leftover `v1.8.0` backward-compatibility re-export shims (`models/enums/asset_type_enums.py`, `ingestion/loaders/pagination.py`, `ingestion/chunkers/{base,metadata,default,recursive}.py`, `LoadedDocument` alias in `ingestion/loaders/base.py`, and unused `EMBEDDING_BATCH_LIMITS` import in `bootstrap/container.py`); callers now import directly from `minirag.domain.*` (`#169`, `#170`, `#171`).

### Upgrade notes

- This release adds no database migrations; the Alembic head remains unchanged from `v1.7.0`.
- **Breaking API error format (`#208`):** All `4xx`/`5xx` responses now return RFC 9457 Problem Details (`application/problem+json`) with `code` instead of legacy `signal` error payloads. Success (`200 OK`) payloads remain unchanged.
- **Project ID validation (`#91`):** Project-scoped routes require `project_id > 0` (`422 VALIDATION_FAILED` otherwise) and return `404 PROJECT_NOT_FOUND` consistently when missing.
- **Internal Python imports:** Business rules now live under `minirag.domain.{language,projects,ingestion,indexing,rag}`; application ports, views, and use cases live under `minirag.application.use_cases.{ingestion,indexing,rag}`. Legacy flat `application/ports.py`, flat use-case modules, and compatibility re-export shims have been removed.
- To roll back, redeploy the `v1.7.0` image.

## [1.7.0] - 2026-12-30

### Added

- Add structured GitHub Issue Forms (`.github/ISSUE_TEMPLATE/`), upgraded PR checklist template, `docs/workflow.md`, and `test` branch CI triggers (`#160`).
- Add `tests/test_about.py` enforcing SemVer formatting, `ABOUT` metadata parity with `pyproject.toml`, version changelog entry presence, and a single `## [Unreleased]` heading (`#166`).
- Add `GET /about` returning canonical `name`, `version`, and `description` from `pyproject.toml` (`#164`).

### Fixed

- Parse XML-declared EPUB navigation and chapter documents with BeautifulSoup's `xml` parser to eliminate `XMLParsedAsHTMLWarning` (`#165`).

### Changed

- Simplify `GET /` to return `{"status": "ok"}` (`#164`).
- Add `minirag.bootstrap.about.ABOUT` reading name, version, and description solely from `pyproject.toml`, deprecate `APP_NAME`/`APP_DESCRIPTION` alongside `APP_VERSION`, wrap secret fields in `SecretStr` in `minirag.bootstrap.settings`, and add `create_app(settings)` factory in `minirag.main` (`#164`).
- Migrate packaging from flat `src/` setuptools layout to `hatchling` with root `src/minirag/` package and `snake_case` module filenames (`#163`).
- Upgrade and pin all Python dependencies in `pyproject.toml` and `uv.lock` to their latest compatible versions (`#163`).

### Removed

- Remove legacy `src/controllers/` package and obsolete controller test suites after decoupling `VectorDBProviderFactory`, `tests/conftest.py`, and chunker golden tests (`#162`).
- Remove legacy `v1.6.0` evaluation suite (`src/eval/`, `eval/`, `tests/unit/evaluation/`) and `.github/workflows/retrieval-eval.yml`; historical artifacts remain at tag `v1.6.0` (`#161`).

### Upgrade notes

- This release adds no database migrations; the Alembic head remains unchanged from `v1.6.0`.
- Internal Python imports moved under `minirag.*` and Docker `CMD` is now `uvicorn minirag.main:app`.
- `GET /` now returns `{"status": "ok"}`; use `GET /about` for service name, version, and description from `pyproject.toml`.
- Existing `.env.app` files containing `APP_NAME`, `APP_DESCRIPTION`, or `APP_VERSION` continue to start with deprecation warnings.
- Rebuild Docker images to pick up `hatchling` packaging and pinned upgraded dependencies.
- To roll back, redeploy the `v1.6.0` image.

## [1.6.0] - 2026-12-27

### Added

- Add optional retrieval score filtering before answer generation, localized `NO_RELEVANT_CONTEXT` responses when no evidence remains, grounded bilingual prompts, and a small retrieval-only threshold calibration snapshot for EN/AR answerable and unanswerable automotive questions (`#83`).
- Configure database indexing page size, embedding request batch size, concurrency, and bounded retries. Report affected chunk IDs and indexing progress, and expose Prometheus embedding and chunk metrics (`#82`).
- Add a resumable 840-setup automotive benchmark campaign with a fresh baseline, four fixed generation samples per setup (2 EN and 2 AR), ordered paired EN/AR tables, and millisecond timings for loading, chunking, embedding, vector insertion/retrieval and generation. Exclude per-call Ollama model-loading durations while retaining raw timing evidence. Display scores/deltas to three decimal places and millisecond timings to two, preserving raw JSON precision.
- Score short diagnostic answers against versioned reference phrases. Report exact-match accuracy, token precision, recall and F1 in per-run and global comparisons. Retain individual scores and references in JSON and reject incompatible checkpoints.
- Separate evaluation document/query embedding, vector insertion/setup/cleanup, and vector retrieval timings. Report EN/AR batch totals and call p50/p95 in individual reports and the global comparison.
- Add an opt-in EN/AR `recursive` chunker with structural boundary priority, hard size limits, exact overlap and shared metadata ranges (`#80`). `CHUNKER` selects the strategy. `AR_NORMALIZE=off|basic|aggressive` applies to document and query embeddings while preserving original text. Reprocess and reindex after changing either setting. Defaults remain `default`/`off` based on the [initial results](RecursiveChunking.md#evaluation-and-rollout).
- Add a synthetic automotive retrieval corpus (48 documents, 240 EN/AR questions), exact evidence validation, dataset fingerprints and a configuration matrix runner with language-specific metrics and matching-default deltas. Replace the historical cloud baseline with measured local Qwen3 embeddings. Add immutable run publication and a global Markdown comparison with separate EN/AR retrieval and generation latency reporting.
- Add a shared page-level loader metadata schema for TXT, Markdown, PDF, DOCX, CSV, XLSX and EPUB, with file totals, native page dimensions, section/row offsets, and independent metadata on every page.
- Add configurable A4 fallback pagination through `PAGE_*` settings and optional `CSV_ROWS_PER_PAGE` / `XLSX_ROWS_PER_PAGE` overrides. Retain spreadsheet print settings and explicit row breaks.
- Preserve one-character lines, split oversized lines without loss, attach page ranges to chunks, and enforce an approximate configurable embedding token cap (`#81`).
- Apply the process endpoint's `overlap_size` between default chunks, validate chunk parameters with `INVALID_CHUNK_PARAMS`, and add overlap regression coverage (`#79`).
- Preserve overlap and page/row metadata across supported document formats without carrying overlap between source files (`#79`, `#81`). Add a PowerShell test runner that prepares the isolated `minirag26test` database and runs pytest.
- Add a bilingual retrieval evaluation runner with recall and MRR metrics, language splits, latency and embedding usage reports, failure counts, baseline comparison, and a 100-query seed dataset (`#78`).

### Changed

- Configure local examples for Ollama `qwen3:4b` generation and `qwen3-embedding:4b` embeddings at 2560 dimensions, using exact vector search for small local evaluation datasets. Existing collections require reindexing after embedding model changes.
- Replace default line/word/token splitting with exact Unicode-character windows and exact overlap across pages of one file (`#151`). Preserve all loaded whitespace and add precise `page_ranges` and clipped section/row spans. Stop repeating spreadsheet headers. `EMBED_MAX_TOKENS` is now a compatibility-only setting. **Upgrade:** reprocess and reindex; see [Chunking](Chunking.md).
- Load text and reflowable documents as logical pages rather than whole files or heading sections. Keep native PDF/fixed-layout EPUB pages and DOCX section dimensions. **Upgrade:** reprocess and reindex projects to rebuild page metadata and changed boundaries; see [Loader pages](LoaderPages.md).
- Set the default processing chunk size to 1000 characters and document reprocessing/reindexing after chunking changes (`#81`).
- Update the chunking API, troubleshooting, README, and characterization coverage to document whitespace-safe overlap (`#79`).
- Preserve pgvector metadata through retrieval and include JSON metadata in English and Arabic RAG prompts while retaining untrusted-content boundaries (`#78`).

### Fixed

- Reject empty final answers from the OpenAI-compatible provider; raise local Qwen3 example output budgets from 200 to 4096 tokens. Keep source/page/section/table attribution in generation prompts while excluding repeated page snapshots, exact character spans and empty metadata; full metadata remains stored and available through retrieval.
- Match evaluation gold sources to uploaded filenames after storage sanitization, preventing false all-zero retrieval scores for hyphenated corpus filenames. Validate source-name collisions before ingesting evaluation data.
- Fix slim-installation registry tests to validate missing EPUB dependencies independently of import order; cover disabled EPUB lookup with individual and combined missing dependencies.

### Upgrade notes

- Back up the PostgreSQL database and uploaded-file volume before upgrading. This release adds no database migrations, so the Alembic head remains unchanged.
- Re-process and re-index every project after upgrading because loader page metadata, chunk boundaries, overlap handling, recursive chunking, and embedding models changed. Existing vector collections must be rebuilt when switching to the configured Qwen3 embedding model.
- Review `CHUNKER`, `AR_NORMALIZE`, page-layout and indexing settings before deployment. The safe defaults remain `default` and `off`.
- To roll back, redeploy the previous image and restore the database and uploaded-file volume from the pre-upgrade backup. No downgrade is required for this release.

## [1.5.0] - 2026-12-04


### Added

- Add optional EPUB ingestion in spine reading order, with one document per XHTML chapter and chapter/book/language metadata (`#75`).
- Add EPUB fixtures for a public-domain English excerpt, Arabic RTL text, image-only content, and DRM metadata, plus tests for reading order, metadata, HTML sanitization, extraction limits, and encrypted-package rejection (`#75`).
- Add optional XLSX workbook ingestion with independent sheet-aware row grouping, streaming reads, formula cached-value handling, ISO 8601 date formatting, configurable hidden-sheet filtering, and a workbook cell limit (`#74`).
- Add XLSX loader fixtures and unit coverage for multiple sheets, header detection, hidden/empty sheets, formulas, merged cells, dates, Arabic content, cell limits, and 50,000-row peak-RSS measurement (`#74`).
- Add optional DOCX ingestion with paragraph/table reading-order preservation, heading-based section metadata, and table row rendering (`#73`).
- Preserve DOCX section metadata through chunking by flushing chunks when the section path changes (`#73`).
- Add DOCX loader fixtures and tests for interleaved tables, nested headings, Arabic text, empty documents, encrypted files, legacy `.doc` files, and invalid packages (`#73`).
- Add CSV ingestion with delimiter detection, encoding fallback, row-oriented documents that retain column names, configurable row grouping, row metadata, and maximum-row validation (`#72`).
- Add CSV loader unit tests and an end-to-end upload, processing, indexing, and search workflow test (`#72`).
- Add optional dependency extras for PDF, DOCX, XLSX, and EPUB formats, with an explicit `all` dependency group (`#76`).
- Add `GET /formats` to report supported, disabled, and not-yet-implemented document formats (`#76`).
- Add a documented test architecture and reorganize tests by verification responsibility across unit, integration, contract, end-to-end, and performance suites.
- Add broad regression coverage for API contracts and middleware, application use cases, application startup and shutdown, database models and migrations, ingestion loaders and chunkers, package exports, and version handling.
- Add Cohere and OpenAI provider-adapter tests for request mapping, chat-history preservation, malformed responses, missing models and clients, provider exceptions, batch embeddings, dimension validation, and token-usage handling.
- Add chunker edge-case fixtures for long lines, long words, short lines, and single-character lines, alongside XLSX memory and ingestion performance coverage.

### Changed

- Register EPUB only when the `epub` extra is installed, report `.epub` as disabled when dependencies are missing, and enforce extracted-text and decompressed-content limits (`#75`).
- Update README, API, configuration, troubleshooting, environment examples, and engineering context for EPUB support (`#75`).
- Register XLSX when the optional `xlsx` extra is installed and report unsupported `.xls` and `.xlsm` formats with explicit reasons (`#74`).
- Register DOCX only when the optional `python-docx` dependency is installed; report the format as disabled otherwise (`#73`).
- Keep `GET /formats`'s not-implemented list limited to formats without loaders; CSV, DOCX, and EPUB are reported as supported or disabled instead (`#73`, `#75`).
- Update README, API, configuration, and troubleshooting documentation for DOCX support and its extraction limitations (`#73`).
- Update README, API, configuration, and troubleshooting documentation for CSV ingestion and its settings (`#72`).
- Make optional document-format dependencies independently installable to keep the default installation slim (`#76`).
- Update Docker builds to select optional format dependencies through the `EXTRAS` build argument (`#76`).
- Update README, Docker, API, and troubleshooting documentation for optional format dependencies and format discovery (`#76`).

### Supported formats

| Format | Extensions | Dependency extra | Availability |
|---|---|---|---|
| Plain text | `.txt` | Built in | Available in the base installation |
| Markdown | `.md`, `.markdown` | Built in | Available in the base installation |
| CSV | `.csv` | Built in | Available in the base installation |
| PDF | `.pdf` | `pdf` | Install the `pdf` extra |
| Word document | `.docx` | `docx` | Install the `docx` extra |
| Excel workbook | `.xlsx` | `xlsx` | Install the `xlsx` extra |
| EPUB | `.epub` | `epub` | Install the `epub` extra |

Legacy `.xls` and macro-enabled `.xlsm` files are not supported. Install the `all` extra to enable every optional format loader. Docker builds accept the `EXTRAS` build argument; the Dockerfile defaults to `pdf`, while the Compose configuration defaults `EXTRAS` to `all`.

### Upgrade notes

- Back up the database and uploaded-file volume before upgrading.
- Install the optional format dependencies required by the deployment. For Python environments, select `pdf`, `docx`, `xlsx`, `epub`, or `all`; for Docker, set `EXTRAS` to the desired comma-separated extras or `all`.
- The new CSV, XLSX, and EPUB loader settings have safe defaults and are present in both application and Docker example environment files. Existing deployments do not need to add them unless they want to override those defaults.
- Run `alembic upgrade head` as part of the deployment procedure. This release adds no database migrations, so the Alembic head remains unchanged from v1.4.0 and no data re-indexing is required.
- To roll back, redeploy the v1.4.0 image. Because v1.5.0 introduces no schema migration, there is no downgrade step to run before starting the previous image.


## [1.4.0] - 2026-11-29

### Security

- Add opt-in API-key authentication with SHA-256 key hashes, router-level enforcement, a public health endpoint, protected metrics, dedicated Prometheus credentials, and a key-generation utility (`#70`).


### Removed

- Remove obsolete `AssetIndexRepository` / `SqlAlchemyAssetIndexRepository` duplication and the previous API workflow tests that depended on mutating app attributes or patching route-level adapter construction (`#66`).

- Remove the `GET /api/v1/nlp/index/info/{project_id}` endpoint and its API documentation (`#65`).


### Added

- Add a forward Alembic migration to install pgvector in the shared `public` schema, plus integration checks for migration/model drift and downgrade-to-base/upgrade-to-head round trips (`#69`).
- Add a session-scoped, migration-built PostgreSQL test schema with per-test table truncation instead of `metadata.create_all()` (`#69`).
- Add `ProcessProject` to own project-level processing selection, reset behavior, concurrency, and per-file result aggregation (`#66`).
- Add the FastAPI composition root in `bootstrap/container.py`, dependency providers in `api/deps.py`, centralized domain-error handlers in `api/handlers.py`, and use-case response mapping in `api/responses.py` (`#66`).
- Add project-existence checks to indexing and search use cases and map `EMBEDDING_GENERATION_ERROR` through `ResponseSignal` (`#66`).
- Replace route-coupled workflow tests with router tests using FastAPI dependency overrides, plus process-project and lifespan regression coverage (`#66`).

- Add the application-layer `AnswerQuestion` use case to coordinate RAG answering by reusing `SearchProject` (`#106`).
- Add `RAGPromptBuilder` and `AnswerGenerator` ports with application-level prompt, message, and generation-result DTOs (`#106`).
- Add `TemplateRAGPromptBuilder` for localized prompt construction while preserving the untrusted retrieved-document security boundary (`#106`).
- Add `LLMAnswerGenerator` to adapt the configured generation client and map provider results into application-level generation telemetry (`#106`).
- Add unit tests for `AnswerQuestion` using fake search, prompt-builder, and generation dependencies, plus adapter tests (`#106`).
- Add the application-layer `SearchProject` use case with `QueryEmbedder` and `ProjectSearchVectorStore` ports for semantic query embedding and project vector retrieval (`#102`).
- Add `LLMQueryEmbedder` to adapt query embedding results and telemetry using `DocumentTypeEnum.QUERY` (`#102`).
- Extend `PgVectorStoreAdapter` to implement project vector search and map provider documents into application-level `RetrievedChunk` objects (`#102`).
- Add unit tests for `SearchProject` and adapter tests for query embedding and pgvector search (`#102`).
- Added an Alembic migration to enforce unique asset names per project, validate asset statuses, apply database-level cascading deletes, and add a composite chunk index.
- Added migration pre-flight checks to report duplicate assets and invalid asset statuses before applying schema changes.
- Added `tools/dedupe_assets.py` to identify and safely consolidate duplicate assets, re-pointing their chunks to the newest asset.
- Added duplicate asset handling that returns HTTP 409 with the `ASSET_ALREADY_EXISTS` response signal and cleans up the uploaded file.
- Add the application-layer `ProcessAsset` use case to coordinate per-asset document loading, chunking, and persistence.
- Add `LocalAssetFileResolver` to resolve stored asset paths safely and prevent path traversal.
- Add transactional asset processing persistence to insert chunks and update the asset status to `CHUNKED` atomically.
- Add unit, adapter, repository integration, and API workflow tests for the asset processing flow.
- Add the application-layer `IndexProject` use case to coordinate project indexing through application-level ports.
- Add `AssetIndexRepository`, `ChunkRepository`, `Embedder`, and `VectorStore` ports for asset retrieval, paginated chunk retrieval, embedding generation, and vector storage.
- Add SQLAlchemy repository adapters, `LLMEmbedder`, and `PgVectorStoreAdapter` to connect the indexing use case to the existing infrastructure.
- Add unit tests for `IndexProject` covering pagination, successful indexing, partial insertion failures, embedding failures, empty projects, assets requiring chunking, collection creation failures, and reset/reindex behavior.
- Add indexing adapter tests covering repository mapping, embedding result mapping, and pgvector collection creation, asset-vector deletion, and insertion operations.


### Changed

- Document API authentication, key rotation, protected Prometheus scraping, and the startup warning when authentication is disabled (`#70`).
- Run PostgreSQL integration tests against the Alembic-managed schema and remove the separate CI extension-creation step (`#69`).
- Wire repositories, adapters, provider clients, loader/chunker factories, and use cases once per application lifespan; close provider clients, disconnect the vector client, and dispose the database engine during shutdown (`#66`).
- Reduce data and NLP routes to request parsing, use-case invocation, metrics recording, and response mapping; remove all `request.app` lookups (`#66`).
- Consolidate asset creation, project-asset retrieval, and status updates in `SqlAlchemyAssetRepository`; make `SqlAlchemyChunkRepository` own project chunk deletion (`#66`).
- Allow asset-processing database failures to propagate from the repository so the application workflow can log and account for failed files instead of silently converting every persistence error to zero; remove redundant explicit commits from chunk-model transaction scopes used by processing reset (`#66`).
- Update README, API, OpenAPI, development, troubleshooting, provider, and engineering-context documentation for the composition root and dependency-injected routes (`#66`).

- Integrate `AnswerQuestion` into the answer route, moving RAG orchestration out of `NLPController` while preserving the existing answer endpoint response contract, response signals, telemetry, and debug behavior (`#106`).
- Update README, development, and engineering-context documentation to describe the application-layer RAG answering workflow (`#106`).
- Integrate `SearchProject` into the semantic search route while preserving the existing endpoint path, request schema, response structure, and response signals (`#102`).
- Update architecture documentation and agent context to reflect the semantic search migration and the remaining controller-based NLP workflows (`#102`).
- Synchronized API, OpenAPI, configuration, Docker, loader, migration, and troubleshooting documentation with the current implementation.
- Updated asset and chunk relationships and database constraints to support cascading deletes.
- Updated chunk pagination to use deterministic ordering by `chunk_id`.
- Centralized database connection settings through `DatabaseSettings` and reused them in Alembic.
- Updated Docker Alembic configuration to use environment-based database settings instead of a hardcoded connection URL.
- Updated the Dockerfile to copy the tracked Alembic example config directly into the image.
- Integrate `ProcessAsset` into the data processing route while preserving the existing API response contract and per-asset failure behavior.
- Refactor file upload handling into an application-layer `IngestFile` use case, separating upload validation, file storage, and asset creation from the FastAPI route.
- Introduce storage and repository ports with infrastructure adapters for local file storage and SQLAlchemy persistence.
- Add unit tests for the ingestion use case using fake dependencies.
- Integrate `IndexProject` into the NLP indexing route, moving project indexing orchestration out of the route and into the application layer.
- Retrieve chunks in pages and generate embeddings in batches before inserting vectors through the configured pgvector adapter.
- Maintain indexing status independently per asset. If indexing fails for an asset, remove that asset's vectors and leave its status as `CHUNKED`, allowing other assets to continue.
- Support reset and reindex operations for `CHUNKED` and `INDEXED` assets while preserving the existing indexing response structure and status signals.
- Update README, API, and development documentation to describe the project-indexing use case, its adapters, reset behavior, and test coverage.

### Upgrade notes

- Back up the PostgreSQL database before upgrading.
- Check for duplicate assets before applying migrations. If duplicates exist, use `tools/dedupe_assets.py` to consolidate them before proceeding.
- Deploy v1.4.0 and run `alembic upgrade head`.
- Re-index every project with `do_reset=1`. This is required because vector tables no longer have a foreign key to chunks, and existing vector records may lack the metadata required by the new deletion behavior.
- Run the vector garbage-collection tool for each project using the documented command.
- API-key authentication is disabled by default in v1.4.0. Before exposing the service, configure `AUTH_ENABLED=true` and the required `API_KEYS` hashes. Authentication becomes enabled by default in v2.0.0.


## [1.3.0]  - 2026-11-23

### Added

- Add Markdown ingestion support for `.md` and `.markdown` files, including encoding detection, YAML front matter removal, HTML comment stripping, and preservation of Markdown structure (`#63`).
- Add Markdown loader, registry, upload validation, and end-to-end workflow tests covering processing, indexing, and ranked search (`#63`).
- Add dedicated PDF loader tests covering multi-page extraction, encrypted PDFs, corrupted PDFs, image-only PDFs, and empty-text pages (`#62`).
- Add chunking abstraction package under `src/ingestion/chunkers/` (`__init__.py`, `base.py`, `default.py`, `factory.py`) with `DefaultChunker` reproducing newline-based splitting behavior (`#101`).
- Integrate the chunker abstraction and factory into `ProcessController.process_file_content`, `src/main.py`, `src/models/schemas/data.py`, and `src/routes/data.py` (`#101`).
- Update chunker and controller test suites in `tests/test_chunker.py` and `tests/test_process_controller.py` to use `LoadedDocument` and `process_file_content` (`#101`).
- added bug report and feature request templates


### Changed

- Extend the shared loader registry and upload validation to support Markdown MIME types and filename extensions (`#63`).
- Update README documentation to reflect Markdown ingestion support (`#63`).
- Replace LangChain-based TXT and PDF loading with native loaders: Python standard-library UTF-8 reading for TXT files and direct PyMuPDF extraction for PDFs (`#62`).
- Extract PDF content page by page while preserving page-level metadata and normalized creation/modification dates (`#62`).
- Update the golden fixture generator to use the application's native TXT and PDF loaders (`#62`).
- Replace `ProcessController.simple_text_spliter` usage with `ProcessController.process_file_content` and factory-selected chunkers while preserving existing splitting and metadata behavior (`#101`).
- Centralized document format support in an injectable loader registry shared by upload validation and processing.
- Validate upload filename extensions and MIME types as a matching pair against registered loaders.
- Retained `FILE_ALLOWED_EXTENTIONS` as an additional MIME-type allowlist.


### Removed

- Remove LangChain and LangChain Community dependencies; document loading no longer relies on LangChain (`#62`).
- Split text directly in `ProcessController.simple_text_spliter`.


## [1.2.0]  - 2026-11-14

### Documentation

- Synchronize API endpoint documentation with actual route response signals and HTTP status codes.
- Add a complete response signal reference and troubleshooting table.
- Add automated tests to detect API documentation drift against the response enum and OpenAPI schema.

### Added

- Offloaded synchronous document loading and chunking to worker threads using `asyncio.to_thread()`.
- Added configurable per-worker document processing concurrency through `PROCESSING_MAX_CONCURRENCY`.
- Added Prometheus document processing duration histogram with file type and outcome labels.
- Added tests for event-loop responsiveness, processing concurrency, and combined file processing.
- Unified `LLMResult` contract for all LLM provider generation and embedding calls, including latency and token usage
  telemetry (`prompt_tokens`, `completion_tokens`, `total_tokens`).
- Shared `_safe_call` wrapper in `LLMInterface` enforcing configurable request timeouts (`LLM_REQUEST_TIMEOUT_SEC`),
  latency measurement, and sanitized error logging.
- Provider-level `_parse_response` handlers in `OpenAiProvider` and `CohereProvider` to normalize SDK response shapes
  and token metrics.
- Per-asset upload, chunking, and indexing status tracking with incremental processing and indexing.
- API documentation for the `UPLOADED` → `CHUNKED` → `INDEXED` lifecycle, reset behavior, updated process response fields, indexing result details, and no-pending-work signals.
- Opt-in answer diagnostics: set `debug` to `true` to include the prompt and chat history in an answer response.
- Automated unit, API workflow, and pgvector integration tests, with CI coverage for the test suite.

### Changed

- Use `pyproject.toml` as the single source of truth for the application version.
- Expose the application version through FastAPI metadata and `GET /version`.
- Deprecate and ignore the `APP_VERSION` environment setting.
- NLP routes (`/index/push`, `/index/info`, `/index/search`, `/index/answer`) now map upstream LLM and vector store
  failures to HTTP `502 Bad Gateway` and return standardized `telemetry` metadata.
- Processing reset rebuilds chunks for all project files, and PgVector removes vectors associated with deleted chunks.
- Indexing reset recreates the project's vector collection and indexes eligible chunked assets.
- Indexing reports per-file and per-chunk outcomes; an asset with any failed chunk is treated as failed and its inserted vectors are removed.
- Projects are created by upload; other operations no longer silently create a project when given an unknown ID.
- Upload validation checks the declared MIME type, filename extension, and configured size limit.
- LLM provider calls use asynchronous SDK clients.
- Docker's multi-worker API metrics use Prometheus multiprocess collection.
- Refreshed locked dependencies and declared SQLAlchemy's asyncio extra.


## [1.1.0] - 2026-10-11

First tagged release. It builds on the code from the original mini-RAG course and adds a production-oriented stack, documentation, and a roadmap.

### Added

- Document upload for `.txt` and `.pdf` files (10 MB by default) with per-project storage.
- Chunking endpoint with a line-aware text splitter and configurable chunk size.
- Indexing endpoint that embeds chunks and stores vectors in pgvector, with an automatic HNSW index once a collection passes a configurable size.
- Semantic search and retrieval-augmented answering endpoints, with English and Arabic prompt templates.
- Pluggable LLM providers: Cohere and any OpenAI-compatible API, including local models through Ollama.
- PostgreSQL storage for projects, assets, and chunks, with Alembic migrations.
- Docker Compose stack: FastAPI, Nginx, PostgreSQL with pgvector, Prometheus, Grafana, node-exporter, and postgres-exporter.
- Prometheus request metrics (`http_requests_total`, `http_request_duration_seconds`) exposed at `/metrics`.
- Documentation: README with architecture diagrams, tech stack, and roadmap, plus `docs/` guides for configuration, the API (with an exported OpenAPI schema), adding a provider, deployment, monitoring, troubleshooting, and development.

### Changed

- Application storage moved from MongoDB to PostgreSQL.
- `project_id` is now an integer instead of a string.
- The upload response returns the stored asset name instead of the asset ID.
- Settings are read from `.env.app`.

### Fixed

- OpenAI-compatible provider: chat responses and batch embeddings are now parsed correctly, which also makes Ollama work.
- Example environment and Alembic files use consistent database credentials and port.

### Removed

- Celery, Flower, and Postman collection references from the README.

[1.1.0]: https://github.com/ElsebaiyMohamed/MiniRag_26/releases/tag/minirag26-postgresql-pgvector-v2
