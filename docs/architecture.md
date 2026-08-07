# Architecture

```mermaid
flowchart TD
    U["User"] --> FE["Streamlit frontend"]
    FE --> API["FastAPI backend"]
    API --> ORCH["Planner and orchestrator"]
    ORCH --> LLM["LLM adapter"]
    ORCH --> TOOLS["Typed analytics tools"]
    TOOLS --> DATA["DuckDB and session files"]
    API --> META["SQLite metadata and artifacts"]
```

## Service ownership

### FastAPI (Backend)
Owns all authoritative state and behavior:
- Session creation and validation.
- Upload and dataset lifecycle.
- Schema profiling.
- LLM calls and structured-plan validation.
- SQL compilation, policy checks, and execution.
- Anomaly and insight tools.
- Result artifacts and cleanup.

### Streamlit (Frontend)
Owns presentation only:
- File upload interface.
- Dataset selector.
- Chat UI.
- Tables, charts, code blocks, explanations, and errors.
- The opaque session token returned by FastAPI.
