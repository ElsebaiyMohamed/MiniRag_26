# Workflow

How work moves from a GitHub issue to a published release in **MiniRag_26**. Every contributor and coding agent follows the same branch flow, templates, checks, and approval gates.

## 1. Branches

```mermaid
flowchart LR
    issue(["GitHub Issue #N<br/>(1 atomic task)"]) --> g1{"Gate 1:<br/>Plan Approved"}
    g1 --> wb["Work branch from dev<br/>type/issue-N-slug"]
    wb --> verify["Local verification<br/>+ docs + changelog"]
    verify --> g2{"Gates 2 & 3:<br/>Push & PR Review<br/>into dev"}
    g2 --> dev["dev<br/>(Integration)"]
    dev --> promo["Promotion PR<br/>dev -> test (merge commit)"]
    promo --> test_br["test<br/>(Staging validation)"]
    test_br --> g4{"Gate 4:<br/>Release PR<br/>test -> main (merge commit)"}
    g4 --> main["main<br/>(Release)<br/>Tag vX.Y.Z + GitHub Release"]
    main --> sync["Back-sync<br/>main -> test -> dev"]
```

| Branch | Role | Who writes to it |
|---|---|---|
| `main` | Protected release branch | Merge-commit PRs from `test` only |
| `test` | Protected staging / release-candidate branch | Merge-commit PRs from `dev` and post-release syncs from `main` |
| `dev` | Protected active integration branch | Reviewed PRs from single-issue work branches and post-release syncs from `test`/`main` |
| `<type>/issue-<N>-<slug>` | One atomic task, cut from `dev` (`feat/`, `fix/`, `refactor/`, `docs/`, `test/`, `perf/`, `chore/`) | Author working on Issue `#N` |

> **Important:** Never push directly to `main`, `test`, or `dev`. Never force-push a shared branch or rewrite pushed history. Always use a **merge commit** (never squash) for `dev -> test` and `test -> main` so long-lived branches share one commit graph without divergence.

## 2. Four Approval Gates

1. **Gate 1 — Issue & Plan Approval:** Pick one unblocked issue in the active milestone (confirm dependencies are closed). Inspect only affected paths and present a concise plan (files touched, API/config/DB/security impact, test strategy). Wait for approval before coding non-trivial changes.
2. **Gate 2 — Verification & Push Approval:** Run required checks locally, update affected docs and `Unreleased` changelog entries, and report exact command outputs (pass/fail/skip counts). Wait for approval before committing or pushing.
3. **Gate 3 — PR Review & Merge to `dev`:** Open a PR targeting `dev` using `.github/PULL_REQUEST_TEMPLATE.md` (`Closes #<N>`, categorized labels applied). Wait for all CI jobs to pass and review approval before merging into `dev` and deleting the work branch.
4. **Gate 4 — Staging & Release Approval (`test -> main`):** Verify every milestone issue is closed on `dev`, prepare release artifacts, promote `dev -> test`, complete disposable fresh-install and upgrade/rollback checks on `test`, and merge `test -> main` only after approval and green CI.

## 3. Starting and Finishing an Issue

```powershell
git switch dev
git pull --ff-only
git switch -c <type>/issue-<N>-<short-slug>
```

Before opening the PR:

1. Keep the change strictly scoped to Issue `#N` (smallest complete change).
2. Add or update focused unit, integration, or contract tests.
3. Update affected documentation in the same PR (and regenerate OpenAPI if any route or schema changed).
4. Add a line under `## [Unreleased]` in the changelog for any user-, operator-, or contract-visible change.
5. Run local checks matching CI (`pytest`, `ruff`, and Docker validation/build when `docker/`, `pyproject.toml`, or `uv.lock` changed).
6. Before pushing, you may rebase onto `origin/dev`; after pushing, merge `origin/dev` instead.

## 4. Issues, PRs, Commits, and Labels

### Conventional Commits

Format: `type(scope): short summary`

| Type | Use for |
|---|---|
| `feat` | New behavior, endpoint, loader, or capability |
| `fix` | Bug fix or runtime warning fix |
| `refactor` | Code or layer restructuring without behavior change |
| `docs` | Documentation, `AGENTS.md`, skills, or templates |
| `test` | Test additions or test-infrastructure changes |
| `perf` | Throughput, concurrency, memory, or latency improvement |
| `chore` | Tooling, CI, dependencies, or repository maintenance |

### Categorized GitHub Labels

Every issue and pull request carries **at least three labels**:

- **`type::*`** (kind): `type::feature`, `type::bug`, `type::security`, `type::refactor`, `type::docs`, `type::test`, `type::perf`, `type::chore`, `type::release`
- **`area::*`** (subsystem): `area::domain`, `area::application`, `area::api`, `area::ingestion`, `area::llm`, `area::vectordb`, `area::db`, `area::multimodal`, `area::eval`, `area::config`, `area::infra`, `area::observability`, `area::docs`, `area::testing`
- **`priority::*`** (urgency, exactly one): `priority::critical`, `priority::high`, `priority::medium`, `priority::low`
- **`impact::breaking`** (optional): breaking API, auth, config, or database change requiring upgrade steps

### Issue Templates

Structured Issue Forms live in `.github/ISSUE_TEMPLATE/`:

- `01-bug.yml` — defects, crashes, broken contracts, warnings (`type::bug`)
- `02-feature.yml` — new capabilities and contract impacts (`type::feature`)
- `03-task-refactor.yml` — refactors, typing, tests, perf, chores (`type::refactor`)
- `04-docs.yml` — docs, `AGENTS.md`, skills, templates (`type::docs`, `area::docs`)
- `05-release.yml` — milestone release checklist (`type::release`, `area::infra`, `priority::high`)

Pull requests use `.github/PULL_REQUEST_TEMPLATE.md`.

## 5. CI Checks

GitHub Actions (`.github/workflows/ci.yml`) runs on pushes and pull requests targeting `main`, `test`, and `dev` (and pushes to `release/**`):

- **Test matrix (`slim` and `all`):** Provisions PostgreSQL with pgvector, generates golden chunker fixtures, and runs pytest with coverage.
- **Lint:** Runs Ruff checks.
- **Docker Compose validation:** Copies example env files and `alembic.ini.example`, then runs `docker compose config --quiet`.
- **Docker build matrix (`slim` and `all`):** Builds both image variants and reports sizes.

All required CI jobs must pass before merging.

## 6. Versions, Changelog, and Releases

`pyproject.toml` is the **single source of truth** for the application version. Versions follow [Semantic Versioning](https://semver.org/):

| Bump | When |
|---|---|
| `MAJOR` (`X.0.0`) | Breaking API, signal/error format, auth default, or incompatible upgrade requirement |
| `MINOR` (`1.Y.0`) | Backward-compatible feature, endpoint, schema addition, or architectural milestone |
| `PATCH` (`1.Y.Z`) | Backward-compatible bug fix or small documentation/maintenance fix |

The changelog uses [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Add entries under `## [Unreleased]` grouped by `Added`, `Changed`, `Fixed`, `Removed`, or `Security`.

### Release Procedure

1. Confirm every other issue in Milestone `vX.Y.Z` is closed on `dev`.
2. On a release-prep branch from `dev` (`chore/issue-<R>-prepare-vX.Y.Z`):
   - Bump `version` in `pyproject.toml` only and run `uv sync`.
   - Move `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` (include `Upgrade notes` if any action is required) and open a fresh empty `## [Unreleased]` above it.
   - Regenerate the OpenAPI contract file when the API or version changed.
   - Open a PR into `dev`, pass CI, and merge.
3. Open promotion PR **`dev -> test`** and merge with a **merge commit**.
4. Validate on `test` using **disposable environments only**:
   - **Fresh install:** copy `.env.example.*` to `.env.*` and `alembic.ini.example` to `alembic.ini`, run `docker compose up -d --build`, and verify `/health` and core EN/AR workflows.
   - **Upgrade & rollback:** start the previous release tag with data, upgrade to `test`, verify `alembic upgrade head` and project operations (and test `alembic downgrade` when migrations shipped).
   - If a defect is found on `test`, fix it via a normal `fix/issue-... -> dev` PR and re-promote `dev -> test`.
5. Open release PR **`test -> main`** (`Closes #<release-issue>`) and merge with a **merge commit** after approval and green CI.
6. Create and push an annotated tag on `main`:
   ```powershell
   git switch main
   git pull --ff-only
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```
7. Publish the GitHub Release using the `[X.Y.Z]` changelog section, and close Milestone `vX.Y.Z`.
8. Back-sync long-lived branches so `main`, `test`, and `dev` share the exact release commit:
   ```powershell
   git switch test
   git merge --ff-only main
   git push origin test
   git switch dev
   git merge --ff-only test
   git push origin dev
   ```
