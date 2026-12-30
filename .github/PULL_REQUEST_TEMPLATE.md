## What

<!-- One or two sentences summarizing what this PR changes. -->

## Why

Closes #<!-- issue number (required for single-issue PRs targeting dev) -->

## Contract & Config Impact

- **Target branch:** <!-- `dev` (work branch) | `test` (promotion from `dev`) | `main` (release from `test`) -->
- **API / OpenAPI / Signals:** <!-- None, or summary of changed endpoints, schemas, or signals -->
- **Config / `.env.example`:** <!-- None, or new/changed environment variables -->
- **Database / Alembic:** <!-- None, or migration ID and rollback notes -->
- **Breaking change:** <!-- No, or exact upgrade steps (add `impact::breaking` label) -->

## Changes Made

-
-

## Verification

<!-- Paste exact commands run and pass/fail/skip counts. -->

- [ ] Tests pass locally (unit, contract, and relevant integration tests)
- [ ] Lint / format checks pass (and Docker image builds locally if `docker/`, `pyproject.toml`, or `uv.lock` changed)

## Checklist

- [ ] Target branch and merge strategy are correct (`work-branch -> dev`; **merge commit** for `dev -> test` and `test -> main`)
- [ ] Conventional Commit messages (`type(scope): summary`) and categorized PR labels (`type::*`, `area::*`, `priority::*`) applied
- [ ] Scope matches one atomic issue (no unrelated refactors)
- [ ] Security boundaries preserved (untrusted uploaded/retrieved content, no secrets or raw keys in code/logs)
- [ ] Affected docs updated in the same PR (and OpenAPI regenerated if API changed)
- [ ] `docs/Changelog.md` (or `docs/CHANGELOG.md` once renamed) updated under `Unreleased` for user- or contract-visible changes
- [ ] Version bumped in `pyproject.toml` **only** (if preparing a release)
- [ ] No secrets, `.env` files, or local `alembic.ini` committed

## Additional Notes

<!-- Any extra context, risks, or follow-up issues. -->
