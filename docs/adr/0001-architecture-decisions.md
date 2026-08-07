# ADR 0001: Core Architecture Decisions

## Context
We need to build a secure, explainable AI data analyst application capable of handling CSV uploads and answering natural-language analytical questions.

## Decisions

| Area | Decision | Reason |
|---|---|---|
| Frontend | Streamlit | Fastest route to a clean interactive analytical UI |
| Backend | FastAPI | Typed API boundary, clear separation, testability, and health endpoints |
| LLM | OpenAI API through one thin adapter | One implementation avoids multi-provider complexity while keeping model selection configurable |
| Orchestration | Native structured output/tool calling | Avoids unnecessary orchestration-framework complexity |
| Analytical engine | DuckDB using immutable session files | Efficient analytical SQL without duplicating the entire CSV in Pandas |
| Metadata | SQLite | Stores sessions, datasets, context, and artifact metadata without an external service |
| Result storage | Bounded JSON (small) / Parquet (large) | Keeps LLM previews small while preserving UI data |
| Charts | Plotly | Interactive charts supported directly by Streamlit |
| Validation | Pydantic typed contracts | Enforces structure at every LLM/backend boundary |
| Tests | pytest plus mocked-LLM and live-evaluation | Separates deterministic CI from variable provider behavior |
| Deployment | Streamlit and FastAPI via Docker Compose | Makes service ownership explicit |
| Production constraint | Single backend instance | SQLite, temporary files, and local DuckDB are single-instance for this assignment |

## Status
Accepted.
