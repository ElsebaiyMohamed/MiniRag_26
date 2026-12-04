# Phase 8A — Coverage Matrix Reconciliation

## Audit baseline

- Repository snapshot: `9e6e96e06d11ce94c21267fb84d7dc1dd2f731e0`
- Commit: `docs(testing): update verified model coverage`
- Scope: reconcile the 107 source-module inventory against the checked-in source and test trees, validate proposed test-owner paths, and distinguish behavior tests from package exports and integration-only responsibilities.
- No production code or test behavior was changed in this phase.

## Findings

1. The matrix contains 107 source-module rows. Before this reconciliation, 50 were marked `Pending behavior audit` and 3 were marked `Partial`. After reconciliation, 27 remain `Pending behavior audit`, 6 are explicitly pending package-export contracts, and 2 provider modules remain partial because their SDKs may be unavailable. The other 72 rows are recorded as verified, expanded, integration-covered, or not independently testable.
2. Multiple proposed owner paths did not exist because they used stale filenames or assigned unit tests to behavior already owned by integration suites. These paths have been corrected in `Test-Coverage-Matrix.md`. Newly proposed test modules are explicitly labeled `Planned`; they are not claimed to exist.
3. The original matrix also placed several source dependency paths under the `Existing test references` column. Those entries have been replaced with actual test paths. Empty and docstring-only package initializers do not contain independent runtime behavior. They are now marked N/A rather than left as behavior-audit work.
4. Re-exporting initializers are distinguished from implementation modules. Existing consumer imports exercise some export surfaces; several package-level export contracts remain untested.
5. The existing-test-reference column now contains test paths rather than source dependency paths, and every listed test path exists in this snapshot.
6. PostgreSQL model and migration tests exist, but their execution depends on the configured PostgreSQL/pgvector test database. A passing local suite with those tests skipped is not evidence that those database paths executed.

## Remaining test work identified

| Area | Current evidence | Remaining audit or test requirement |
|---|---|---|
| `src/tools/make_api_key.py` | No direct test reference or test module | Add deterministic tests for generated key format, SHA-256 digest, and CLI output using a patched token generator |
| `src/stores/llm/LLMInterface.py` | Provider tests exercise inherited `_safe_call` paths indirectly | Add SDK-independent tests for abstract-class enforcement and `_safe_call` null response, invalid parser output, token accounting, timeout, and exception behavior |
| `src/stores/llm/LLMProviderFactory.py` | Factory construction is exercised by a combined provider suite that imports both SDKs with `importorskip` | Add SDK-independent factory tests for provider selection, forwarded settings, and unsupported provider errors |
| `src/stores/llm/providers/__init__.py` | Lazy implementation exists; no direct package-export tests identified | Test lazy attribute resolution, `__all__`, and unknown attributes without eagerly importing unrelated SDKs |
| `src/stores/llm/templates/locales/{en,ar}/rag.py` | Template parser and prompt adapter have tests; adapter tests use a fake parser | Test the real English and Arabic templates, required placeholders, and language selection through `TemplateParser` |
| `src/stores/llm/templates/__init__.py` | Parser tests import the implementation module directly | Add an explicit public-export assertion if this initializer is intended as a supported import surface |
| `src/stores/llm/__init__.py` | Factory tests import the implementation module directly | Add an explicit public-export assertion if this initializer is intended as a supported import surface |
| `src/stores/vectordb/{__init__.py,providers/__init__.py}` | Provider/factory behavior is tested through implementation modules | Verify the intended public re-exports or document that consumers should import implementation modules |
| `src/controllers/__init__.py` | Controller tests import implementation modules directly | Verify intended controller package exports or document the supported import paths |
| `src/utils/metrics.py` | One integration test verifies route-template labels | Audit non-HTTP scope passthrough, response status accounting, exception behavior, metrics endpoint output/authentication, and multiprocess registry mode |
| `src/bootstrap/container.py` | Unit tests cover composition and vector-connect failure cleanup; lifespan tests cover shutdown | Audit database-connect failure and partial-resource cleanup paths, plus close failures |
| `src/controllers/ProjectController.py` | One test verifies project-directory creation | Confirm this is the complete observable contract; otherwise add relevant path/error cases |
| `src/main.py` and `src/routes/*` | Lifespan, documentation auth, route command mapping, validation, and workflow integration tests exist | Audit remaining route failure branches and application startup failure behavior; do not duplicate route tests as unit tests without a distinct unit responsibility |

## Integration-owned coverage

- API route functions are owned by `tests/integration/api/`, particularly `test_route_contracts.py`, `test_workflow.py`, and `test_version_routes.py`.
- ORM mapping and database model behavior are owned by `tests/integration/database/models/` and `tests/integration/database/migrations/`.
- Application startup and shutdown are owned by `tests/integration/api/test_app_lifespan.py`.
- Metrics middleware route labeling is currently owned by `tests/integration/api/test_metrics_middleware.py`.

Do not create parallel unit suites for these areas unless the audit identifies pure logic that can be tested independently from the integration boundary.

## Phase 8A disposition

- Matrix ownership paths have been reconciled with files that actually exist.
- Namespace-only modules are no longer counted as missing behavior tests.
- Existing test references are not promoted to `Verified` solely because a matching test file exists.
- The remaining work is now an actionable behavior-audit backlog for the next implementation phases.

## Verification

- Checked existing test references against the repository tree after updating owner paths. All existing test references resolve. Future test owners are marked `Planned` rather than being treated as existing files.
- `git diff --check` passed.
- No pytest command was run because this phase changes test documentation only; no executable test behavior changed.


## Phase 8D/8E disposition

Phase 8D closed the API-key generation, LLM interface/factory, lazy provider export, real locale-template, package-export, metrics, bootstrap cleanup, and ProjectController audit items. Phase 8E completed the remaining behavior review for the API dependencies/responses/authentication, legacy controllers, route adapters, ORM schema declarations, application version fallback, and Alembic environment. Current evidence is recorded in `Test-Coverage-Matrix.md`.

The Phase 8E test additions are:

- `tests/unit/utils/test_version.py`: missing-`pyproject.toml` failure behavior.
- `tests/unit/models/test_db_schema_contracts.py`: metadata registration, asset uniqueness/status constraints, foreign-key cascades, indexes, and ORM delete-orphan relationships.
- `tests/integration/database/migrations/test_alembic_offline.py`: offline SQL generation through the initial migration, both with an explicit URL and with settings-derived URL configuration.

The offline migration test deliberately stops at the initial schema revision. The later hardening revision queries existing data during preflight and creates concurrent indexes, so it requires a live PostgreSQL connection and cannot be fully rendered as offline SQL. The existing PostgreSQL integration tests remain the authority for the online migration path and are environment-gated.

The Cohere and OpenAI provider implementation rows remain `Partial`: their SDK-backed tests cover basic generation/embedding success and generation exceptions, but do not yet exercise malformed/empty responses, embedding exceptions, missing client/model configuration, and all token-usage variants. The suites also use `importorskip`, so SDK-specific coverage is absent when the corresponding SDK is unavailable. Do not mark those rows verified based only on SDK-independent interface/factory coverage.
