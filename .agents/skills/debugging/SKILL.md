---
name: debugging
description: Diagnose MiniRag_26 defects using reproducible evidence, targeted tracing, and minimal regression-tested fixes.
---

# Debugging

## Method
1. Reproduce the reported behavior with the smallest reliable test or command.
2. Capture exact error, stack trace, inputs, environment, and expected behavior.
3. Identify the failing layer: route, controller, data model, ingestion, provider, vector store, configuration, or deployment.
4. Trace upstream/downstream contracts and side effects.
5. Form one falsifiable root-cause hypothesis at a time.
6. Validate the hypothesis with a focused test, log, or minimal experiment.
7. Implement the smallest fix at the correct layer.
8. Add a regression test.
9. Run focused and relevant broader checks.
10. Review for collateral behavior changes.

## Rules
- Do not treat symptoms as root causes.
- Do not change several layers simultaneously without evidence.
- Do not suppress exceptions or loosen validation to hide a failure.
- Distinguish code defects from environment/configuration/service failures.
- Preserve API response contracts and provider interfaces.
- Do not use live LLM calls where a mocked provider can reproduce the behavior.
- For vector/database failures, inspect schema, migrations, connection settings, and transaction behavior before proposing resets.

## Anti-loop
Keep a hypothesis log: hypothesis, evidence, result, next hypothesis. Do not retry a failed command unchanged. Stop when a root cause is demonstrated and a regression test captures it.

## Report
Root cause, evidence, fix, regression test, commands/results, and remaining uncertainty.
