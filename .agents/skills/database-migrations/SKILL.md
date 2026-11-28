---
name: database-migrations
description: Change MiniRag_26 SQLAlchemy persistence safely with reviewed Alembic migrations and database regression tests.
---

# Database and Migration Engineering

## Workflow
1. Inspect the SQLAlchemy schema, data model access layer, current migration history, and integration tests.
2. Confirm the intended schema/data behavior and backward compatibility.
3. Modify model/schema definitions using existing conventions.
4. Generate an Alembic migration using the repository's documented workflow.
5. Manually inspect the generated migration for missing operations, accidental drops, defaults, indexes, constraints, and data migration safety.
6. Add migration/integration tests where applicable.
7. Test upgrade from the current head in a disposable PostgreSQL/pgvector database.
8. Test downgrade only when supported and safe; document irreversible data transformations.
9. Check model/migration consistency and update docs/changelog.

## Safety
- Never run destructive operations against a developer or production database.
- Never use `docker compose down -v` or database resets casually.
- Runtime per-project pgvector collections are not managed by Alembic according to current development docs; verify current implementation before altering this boundary.
- Preserve async SQLAlchemy conventions and await I/O.

## Completion
Report migration revision, upgrade verification, affected schema, data-loss risk, and exact test results.
