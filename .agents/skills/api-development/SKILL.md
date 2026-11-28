---
name: api-development
description: Add or modify MiniRag_26 FastAPI endpoints while preserving request/response contracts and repository conventions.
---

# API Development

## Workflow
1. Read the relevant router, controller, schemas, enums, API docs, OpenAPI artifact, and endpoint tests.
2. Define request validation and response behavior before implementation.
3. Keep HTTP parsing and response mapping in `src/routes/`.
4. Put business behavior in the existing controller layer; do not prematurely introduce an application-layer pattern unless the issue requires it.
5. Reuse data models and provider interfaces.
6. Return explicit HTTP status and `signal` for success and failure paths.
7. Preserve existing response shape and signal values unless a breaking change is authorized.
8. Add endpoint workflow tests for success, missing resources, invalid input, dependency failure, and partial outcomes.
9. Update `docs/Api.md`, regenerate/update `docs/Openapi.json` using the documented procedure, and update changelog when appropriate.

## Repository conventions
The development guide describes request flow as route -> controller -> data model/LLM/vector clients. Clients are currently initialized in `src/main.py` lifespan and accessed through `request.app`.

## Security
Validate uploaded content, size, MIME/extension consistency, and project ownership/existence as relevant. Never expose secrets or internal exception details. Treat user and retrieved content as untrusted.

## Anti-loop
Inspect the existing endpoint pattern once, then follow it. Do not redesign unrelated routes or alter all signal strings for consistency without issue scope.
