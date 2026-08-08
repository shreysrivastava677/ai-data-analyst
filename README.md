# AI Data Analyst

[![CI](https://github.com/shreysrivastava677/ai-data-analyst/actions/workflows/ci.yml/badge.svg)](https://github.com/shreysrivastava677/ai-data-analyst/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Live Demo](https://img.shields.io/badge/Live_Demo-Open-22C55E)](https://ai-data-analyst-frontend-lwc2.onrender.com)

An AI-powered CSV analytics platform built with FastAPI, Streamlit, DuckDB, PostgreSQL, and Google Gemini. Upload a CSV, ask natural-language questions, and receive SQL-backed answers, tabular results, and interactive charts.

## Live demo

**[Open AI Data Analyst](https://ai-data-analyst-frontend-lwc2.onrender.com)**

No installation or account is required. Wait for **Backend Connected**, upload a CSV with **Browse files**, then select a Quick Start action or ask a question in the chat box.

> Render's free services may need a short cold-start period. Do not upload confidential or regulated data to the public demo.

## Capabilities

- Natural-language analysis across uploaded CSV datasets
- Deterministic summary, trend, anomaly, and data-quality actions
- SQL generation with AST validation and read-only DuckDB execution
- Interactive Plotly charts and downloadable result tables
- Explainable output with generated SQL and Pandas equivalents
- Restart-safe sessions and uploaded datasets in production
- Docker-based local development and Render Blueprint deployment

## Architecture

```mermaid
flowchart LR
    UI["Streamlit UI"] --> API["FastAPI"]
    API --> DB["PostgreSQL / SQLite"]
    API --> SQL["DuckDB sandbox"]
    API --> LLM["Google Gemini"]
```

| Component | Responsibility |
| --- | --- |
| `frontend/` | Streamlit chat, uploads, tables, and charts |
| `backend/` | FastAPI endpoints, sessions, query planning, and execution |\n| `scripts/gcp/` | Optional Google Cloud setup and deployment helpers |
| PostgreSQL / SQLite | Session and dataset persistence |
| DuckDB | Sandboxed analytical SQL execution |
| Google Gemini | Schema-aware analysis planning |
| `render.yaml` | Backend, frontend, and PostgreSQL deployment on Render |

## Quick start

### Prerequisites

- Docker with Docker Compose
- A [Google Gemini API key](https://aistudio.google.com/app/apikey)

### Run with Docker

```bash
cp .env.example .env
# Add GEMINI_API_KEY and replace APP_API_KEY in .env
docker compose up --build
```

Open:

- Frontend: [http://localhost:8501](http://localhost:8501)
- API documentation: [http://localhost:8000/docs](http://localhost:8000/docs)
- Backend health: [http://localhost:8000/health](http://localhost:8000/health)

You can also use `make setup` followed by `make up`. The setup target preserves an existing `.env` file.

## Configuration

| Variable | Required | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | Yes | Google Gemini API credential |
| `LLM_MODEL` | No | Gemini model; defaults to `gemini-2.0-flash` |
| `APP_API_KEY` | Local Docker | Shared internal frontend-to-backend credential |
| `SERVICE_API_KEY` | Render | Generated internal service credential |
| `DATABASE_URL` | No | PostgreSQL or SQLite connection string |
| `MAX_FILES_PER_SESSION` | No | Upload limit per session |
| `MAX_FILE_SIZE_MB` | No | Maximum CSV size |
| `SESSION_TTL_HOURS` | No | Session lifetime |
| `QUERY_TIMEOUT_SECONDS` | No | Query execution timeout |

Never commit a real `.env` file or API key.

## Development

Install the Python dependencies:

```bash
python -m pip install -r backend/requirements.txt -r frontend/requirements.txt
```

Run the backend from the repository root:

```bash
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
```

Run the frontend in another terminal:

```bash
export BACKEND_URL=http://localhost:8000
export APP_API_KEY=replace-with-the-same-value-from-env
streamlit run frontend/app.py
```

Quality checks:

```bash
make lint
make test
# or run both
make check
```

CI runs Ruff, backend tests, and frontend resilience tests for every pull request and every push to `main`.

## Deployment

### Render

`render.yaml` provisions the backend, frontend, and PostgreSQL database. Set `GEMINI_API_KEY` in the Render dashboard; Render generates and shares the internal service credential. Both services deploy from `main`.

### Google Cloud Run

Run the Bash or PowerShell helpers from the repository root. See [`scripts/gcp/README.md`](scripts/gcp/README.md) for prerequisites, secrets, setup, and deployment commands.

## Security and data handling

- Generated SQL is parsed and validated before execution.
- Analytical queries are read-only, row-limited, memory-bounded, and time-limited.
- Uploaded CSV files are transmitted to the configured backend and may be persisted by the configured database or object storage for session recovery.
- Raw CSV rows are not intentionally included in Gemini planning requests; schema and question context are used for planning.
- The public demo is not intended for secrets, personal data, or regulated datasets.
- Report security concerns using the process in [SECURITY.md](SECURITY.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## License and ownership

Copyright © 2026 **Shrey Srivastava, B.Tech AIML**. All rights reserved.

This repository is source-available for evaluation and portfolio review. See [LICENSE](LICENSE) for terms.
