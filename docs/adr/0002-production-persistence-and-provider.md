# ADR 0002: Production Persistence and LLM Provider

## Status

Accepted — 2026-08-08. Supersedes the production assumptions in [ADR 0001](0001-architecture-decisions.md).

## Context

The original design used local SQLite metadata, temporary dataset files, and an
OpenAI-oriented adapter. That design could not reliably preserve sessions across
container restarts and did not match the deployed Gemini integration.

## Decisions

| Area | Decision |
| --- | --- |
| LLM provider | Google Gemini through a single typed adapter |
| Local persistence | SQLite for development and Docker Compose |
| Production persistence | PostgreSQL for sessions, metadata, and restart-safe CSV content |
| Optional object storage | Google Cloud Storage when configured |
| Internal authentication | One generated service credential shared by frontend and backend |
| Readiness | Backend `/health` and `/ready` endpoints gate uploads and analysis |
| Analytical execution | Read-only DuckDB queries compiled from validated analysis plans |
| CI | Ruff plus backend and frontend regression tests on pull requests and `main` |

## Consequences

- Sessions and uploaded datasets can survive backend restarts.
- The frontend no longer asks public users for the internal API key.
- Local development remains lightweight with SQLite.
- Production deployments require a durable database.
- Provider-specific behavior remains isolated behind the LLM adapter.
