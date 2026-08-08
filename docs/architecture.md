# Architecture

AI Data Analyst is a two-service application with a strict frontend/backend boundary.

```mermaid
flowchart LR
    USER["Browser"] --> UI["Streamlit frontend"]
    UI --> API["FastAPI backend"]
    API --> DB["PostgreSQL / SQLite"]
    API --> SQL["DuckDB sandbox"]
    API --> LLM["Google Gemini"]
```

## Request flow

1. Streamlit creates or restores an opaque backend session.
2. CSV uploads are validated by FastAPI and persisted through the configured storage layer.
3. Quick Actions use deterministic server-side analysis.
4. Natural-language questions send schema and conversation context to Gemini for a typed analysis plan.
5. The backend compiles the plan to SQL, validates it with SQLGlot, and executes it in DuckDB.
6. The API returns a bounded result preview, explanation, SQL, Pandas equivalent, and chart specification.

## Service responsibilities

### Streamlit frontend

- Upload and dataset-selection interface
- Chat and Quick Start actions
- Tables, charts, downloads, and dashboard presentation
- Reconnect recovery using the opaque session identifier
- Internal authentication using a server-provided credential

The frontend does not execute analytical SQL or hold authoritative dataset state.

### FastAPI backend

- Session and dataset lifecycle
- Upload validation and schema profiling
- LLM planning and typed-contract validation
- SQL compilation, policy enforcement, and execution
- Result shaping, error sanitization, and health/readiness endpoints
- Persistent session recovery

## Persistence

| Environment | Metadata and CSV content |
| --- | --- |
| Local Docker | SQLite volume |
| Render | PostgreSQL |
| Google Cloud | PostgreSQL plus optional Cloud Storage |

Production dataset content is persisted so a backend restart does not invalidate an active session.

## Security boundaries

- Frontend-to-backend calls use an internal service credential.
- Raw CSV rows are not intentionally included in LLM planning requests.
- SQL is parsed and restricted to approved, read-only analytical operations.
- Queries are row-limited, memory-bounded, and time-limited.
- Client-facing errors exclude backend stack traces and secrets.

## Deployment

- `render.yaml` defines the Render backend, frontend, and PostgreSQL database.
- `scripts/gcp/` contains optional Google Cloud setup and Cloud Run deployment helpers.
- GitHub Actions runs linting and tests for pull requests and pushes to `main`.
