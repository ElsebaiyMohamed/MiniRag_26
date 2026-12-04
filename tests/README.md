# Test Suite Guide

The test suite is organized by **what is being verified**, not by arbitrary
filename groupings.

- `unit/`: one function, class, or component with external collaborators
  controlled at its boundaries.
- `integration/`: interactions between real application components, database
  persistence, migrations, and infrastructure adapters.
- `contract/`: compatibility with application ports, provider contracts, and
  documented API contracts.
- `e2e/`: complete user-facing workflows through the public application
  interface and the production composition root.
- `performance/`: latency, throughput, memory, and concurrency checks.
- `support/`: reusable test builders, fakes, factories, assertions, and helpers.
- `fixtures/`: input documents and stable expected outputs; fixtures are not
  test code.

Do not add test modules directly under `tests/`; the root is reserved for
`conftest.py` and this guide. Existing test modules have been progressively
relocated according to their actual verification level. Their assertions may
still be transitional until the corresponding behavior audit is complete.

The directory-to-marker mapping is automatic:

```bash
uv run pytest -m unit
uv run pytest -m integration
uv run pytest -m contract
uv run pytest -m e2e
uv run pytest -m performance
```

The default `uv run pytest tests/` command continues to run every test. The
`slow` marker is orthogonal and should be combined with the relevant test-level
marker when a test is intentionally expensive.

## Test design checklist

For each behavior, define and verify as applicable:

1. Valid input and expected output.
2. Invalid input and validation behavior.
3. Empty, minimum, maximum, and boundary values.
4. Dependency failures and exception translation.
5. State changes, persistence, and other side effects.
6. Cleanup and rollback after partial failure.
7. Collaborator invocation, ordering, and interaction contracts.
8. Relevant multilingual, format-specific, and resource-limit cases.

Do not test private implementation details unless they contain substantial
independent logic. Prefer assertions against observable component behavior.
