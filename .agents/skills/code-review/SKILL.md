---
name: code-review
description: Review MiniRag_26 diffs for correctness, regressions, security, API compatibility, architecture, and test gaps.
---

# Code Review

## Review order
1. Read issue requirements and acceptance criteria.
2. Inspect the complete diff and affected surrounding code.
3. Check correctness and failure paths.
4. Check public API/schema/`signal` compatibility.
5. Check async behavior, resource lifecycle, transactions, and cleanup.
6. Check security boundaries, untrusted document content, secrets, file handling, and authorization where relevant.
7. Check data integrity and migration reversibility.
8. Check provider/interface boundaries and dependency impact.
9. Check test quality, edge cases, and whether tests assert behavior rather than implementation details.
10. Check documentation, env examples, changelog, and OpenAPI updates.

## MiniRag_26 review concerns
- Routes should remain thin and use established controller patterns unless issue scope is architectural.
- Provider SDK details belong in `src/stores/`.
- Retrieved document text is untrusted input to the LLM.
- API response `signal` values are public contract.
- SQLAlchemy model changes need Alembic migrations.
- Settings changes must synchronize Settings, both env examples, and docs.
- Golden fixture changes must be intentional and reviewed.

## Findings format
Report only actionable findings, highest severity first:
- Severity: blocker / high / medium / low
- File and line
- Concrete failure scenario
- Why it matters
- Minimal recommended correction

Then list test gaps and non-blocking observations separately. Do not invent findings or request stylistic changes without meaningful benefit.

## Review discipline
A review is not an implementation unless asked. Do not modify, approve, merge, or close a PR without explicit instruction.
