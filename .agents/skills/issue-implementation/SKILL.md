---
name: issue-implementation
description: Implement a MiniRag_26 GitHub issue from requirements through focused code changes, regression tests, and verified completion.
---

# Issue Implementation

## When to use
Use for a concrete implementation issue or a user request explicitly tied to an issue.

## Procedure

### 1. Requirement lock
- Fetch the current issue; read the entire description, acceptance criteria, labels, milestone, and state.
- Inspect blocking dependencies, parent issue, related issues, and relevant PRs.
- Convert acceptance criteria into a short checklist.
- Do not infer missing acceptance criteria from issue title alone.

### 2. Scoped investigation
- Identify the endpoint/use case/module affected.
- Trace the smallest relevant call path: route -> controller -> model/store/provider as applicable.
- Read neighboring tests and relevant docs.
- Reuse the existing architecture. Planned roadmap architecture is not current architecture until merged.

### 3. Plan
State:
- files likely to change;
- intended behavior;
- compatibility/security risks;
- tests to add or update.

Keep the plan short. Ask one focused question only if a critical requirement is unresolved.

### 4. Implement
- Make the smallest complete change.
- Preserve public response schemas and `signal` values unless explicitly changed by the issue.
- Keep provider-specific code in adapters.
- Await async I/O.
- Handle failure paths explicitly.
- Add regression tests for the reported defect.
- Update docs, env examples, changelog, or migrations only when the change requires them.

### 5. Verify
- Run the most focused relevant tests first.
- Run broader suite/lint when proportionate and feasible.
- For database changes, verify migration behavior in a disposable database.
- Inspect the complete diff for scope creep, secrets, generated artifacts, and accidental contract changes.
- Check every acceptance criterion against code and test evidence.

### 6. Report
Include issue number, files changed, behavior, tests and exact results, criterion status, and unresolved limitations.

## Anti-loop
Keep a ledger of facts, files read, commands/results, decisions, and next actions. Do not repeat successful steps. On failure, diagnose the cause before changing the command. Stop exploring when the implementation path and tests are clear.

## Done means
Acceptance criteria satisfied, regression coverage added, relevant checks run or explicitly blocked, diff reviewed, limitations stated. Do not close the issue or merge/push without authorization.
