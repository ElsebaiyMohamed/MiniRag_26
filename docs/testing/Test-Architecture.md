# MiniRag_26 Test Architecture

## Goals

The test tree must make the owner and verification level of every test
immediately clear. Unit tests mirror source responsibilities; integration
and end-to-end tests are organized by the boundary or workflow they exercise.

## Target structure

```text
tests/
├── conftest.py
├── README.md
├── support/
│   ├── builders/
│   ├── factories/
│   ├── fakes/
│   ├── assertions/
│   └── helpers/
├── fixtures/
│   ├── docs/<format>/<scenario>/
│   └── golden/
├── unit/
│   ├── api/
│   ├── application/use_cases/
│   ├── bootstrap/
│   ├── config/
│   ├── controllers/
│   ├── ingestion/{loaders,chunkers}/
│   ├── infrastructure/adapters/
│   ├── models/{data_access,schemas,enums}/
│   ├── routes/
│   ├── stores/{llm,vectordb}/
│   ├── tools/
│   └── utils/
├── integration/
│   ├── api/
│   ├── application/workflows/
│   ├── database/{models,repositories,migrations}/
│   ├── ingestion/
│   ├── infrastructure/
│   └── stores/vectordb/
├── contract/
│   ├── application_ports/
│   ├── loaders/
│   ├── llm/
│   ├── vectordb/
│   └── documentation/
├── e2e/{api,workflows}/
└── performance/{ingestion,chunking,processing,storage}/
```

Only create a directory when a test or an explicit README gives it a real
responsibility. Do not add empty placeholder trees.

## Ownership rules

| Test level | Allowed scope | Dependency strategy |
|---|---|---|
| Unit | One component's observable behavior | Replace external boundaries with fakes/mocks |
| Integration | Collaboration between components | Use real collaborators where practical |
| Contract | Shared interface or documented contract | Run the same assertions against each implementation |
| E2E | Complete public workflow | Use the real application composition and required services |
| Performance | Resource and timing characteristics | Representative workloads and explicit budgets |

A test's directory must match the behavior it verifies. For example, an API
workflow using in-memory repositories is an application integration test,
not a production-like E2E test. A repository method's SQL behavior belongs in
database integration tests, while its pure input/result mapping belongs in
unit tests.

## Fixtures and shared support

- Keep document fixtures under `fixtures/docs/<format>/<scenario>/`.
- Keep stable expected outputs under `fixtures/golden/`.
- Keep builders, fakes, factories, and assertion helpers under `support/`.
- Keep only truly cross-suite fixtures in the root `conftest.py`.
- Put database engines, schema setup, migrations, and database cleanup in
  `integration/conftest.py`.
- Keep fixtures local to a test module when they are not reused.

## Test classification

Pytest markers are assigned from the first directory below `tests/`:
`unit`, `integration`, `contract`, `e2e`, and `performance`. `slow` is an
additional marker for tests intentionally excluded from fast feedback loops.

## Progressive migration policy

1. Do not delete an existing test before its replacement has been added.
2. Move a test only after identifying its actual verification level.
3. Preserve assertions and regression intent while improving test isolation.
4. Run focused tests after each migration, then the relevant test group.
5. Remove the superseded test only after the replacement passes.
6. Record unverified or infrastructure-blocked scenarios in the coverage matrix.

## Completion policy

A source symbol is not considered covered because a test file exists. Its
behavior scenarios, failure paths, boundaries, side effects, and collaborator
interactions must be recorded and verified where applicable. Private helpers
are normally tested through their owning public behavior unless they contain
substantial independent logic.
