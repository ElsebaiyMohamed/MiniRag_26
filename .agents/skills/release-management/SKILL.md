---
name: release-management
description: Prepare MiniRag_26 milestones, changelog, version, CI verification, and release checklists without duplicating completed GitHub roadmap work.
---

# Release and Roadmap Management

## Before any change
Inspect current repository branch, tags, version source, changelog, GitHub milestones, release issues, dependencies, and relevant PRs. Never rely only on old handoff notes.

## Roadmap operations
- Check whether issue/milestone/dependency already exists before creating or changing it.
- Preserve parent/child relationships separately from blocking dependencies.
- Use blocking issue database IDs where GitHub dependency APIs require them; never confuse issue number with database ID.
- Verify every mutation from the returned state.
- Do not repeat completed roadmap restructuring.

## Release preparation
1. Confirm all milestone issues and dependencies.
2. Check the release issue's checklist and acceptance evidence.
3. Ensure mainline CI is green: unit, integration, lint, and Docker checks as defined by current workflow.
4. Review migrations and upgrade/rollback path in disposable environments.
5. Update changelog and version source according to current repository convention.
6. Verify docs, configuration examples, and OpenAPI artifacts.
7. Produce release notes and a clear outstanding-risk list.

## Authorization
Do not close issues, push, merge, tag, publish, or create releases without explicit authorization. Distinguish release preparation from release execution.
