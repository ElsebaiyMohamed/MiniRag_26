# Phase 8E — Remaining Coverage Audit

## Baseline

- Baseline: Phase 8D, applied after Phase 8B and Phase 8C.
- Scope: finish the remaining Phase 8A behavior-audit rows without changing production code.
- Outcome: the 15 previously pending rows were reviewed against their owning tests. Three test additions close the concrete gaps; existing API/controller/route suites already covered their audited behavior and were recorded accurately in the matrix.

## Changes

- Added the missing `pyproject.toml` discovery failure test for `src/__version__.py`.
- Added database-independent ORM metadata contracts for table registration, asset constraints, foreign-key cascades, indexes, and delete-orphan relationships.
- Added offline Alembic SQL-generation tests for explicit and settings-derived database URLs, scoped to the initial migration revision.
- Updated `Test-Coverage-Matrix.md` with evidence and explicit PostgreSQL/SDK environment limitations.
- Updated the Phase 8A audit with the Phase 8D/8E disposition.

## Verification

- Focused Phase 8E command: `python -m pytest tests/unit/utils/test_version.py tests/unit/models/test_db_schema_contracts.py tests/integration/database/migrations/test_alembic_offline.py -q`
- Result: 10 passed.
- API/controller/route audit command with coverage: `python -m pytest tests/unit/api tests/unit/controllers tests/integration/api --cov=api --cov=controllers --cov=routes --cov=__version__ --cov-report=term-missing -q`
- Result before the added version failure test: 134 passed; 100% statement coverage for `api`, `controllers`, and `routes`, and 95% for `__version__` (the uncovered line was the missing-`pyproject.toml` exception path, now covered by the new test).
- PostgreSQL-backed migration and ORM execution tests are not included in the isolated environment because `PGVECTOR_TEST_DATABASE_URL` is unavailable; they remain explicitly environment-gated.
- Cohere/OpenAI adapter rows remain partial because their current tests do not cover the complete provider response/error/configuration matrix; SDK-dependent modules also skip when the SDK is unavailable.
- No production code changed.
