# AI Data Analyst 📊

An intelligent, autonomous Data Analyst application powered by FastAPI, Streamlit, and Google Gemini. Upload your CSV files and ask natural-language questions to generate SQL queries, Pandas insights, and interactive Plotly charts securely and instantaneously.

## 🌐 Live Demo

### [Open AI Data Analyst →](https://ai-data-analyst-frontend-lwc2.onrender.com)

No installation or account is required. Wait for **✅ Backend Connected**, upload your own CSV using **Browse files**, then choose a Quick Start analysis or ask a natural-language question in the chat box.

> Render may take a few seconds to wake the services after a period of inactivity. Avoid uploading confidential data unless you have reviewed the deployment's privacy and retention policy.

## 🚀 Features
- **Conversational Analytics**: Ask complex analytical questions in plain English.
- **Deterministic Charting**: Automatically selects and renders the most appropriate interactive chart (Bar, Line, Pie, Scatter, Histogram).
- **Secure Sandboxing**: Executes generated SQL queries inside an in-memory DuckDB sandbox with strict AST validation (preventing `DROP`, `INSERT`, etc.) and a 1GB memory limit.
- **Explainable AI**: Every answer includes collapsible views of the generated Analysis Plan, SQL Code, and Pandas equivalency.
- **Premium UI**: Built on Streamlit with custom sleek dark-mode aesthetics, quick-start templates, and robust error boundaries.

## 🏗️ Architecture
- **Frontend**: Streamlit (Python 3.11)
- **Backend API**: FastAPI (Python 3.11)
- **Data Engine**: DuckDB (In-memory analytical execution)
- **State Management**: PostgreSQL in production; SQLite is supported locally
- **Upload Persistence**: Database-backed CSV storage by default, or Google Cloud Storage when configured
- **LLM Provider**: Google Gemini (`gemini-1.5-flash` or `pro`)

## 🛠️ Quick Start (Docker)

The easiest way to run the AI Data Analyst is using Docker Compose.

### 1. Prerequisites
- [Docker](https://docs.docker.com/get-docker/) installed.
- A [Google Gemini API Key](https://aistudio.google.com/app/apikey).

### 2. Configure Environment Variables
Before launching the containers, create a `.env` file in the root directory and add your API key:

```text
GOOGLE_API_KEY=your-api-key-here
APP_API_KEY=use-a-long-random-value-here
```

Docker Compose will automatically read this `.env` file when starting the services.
The same `APP_API_KEY` is injected into the frontend and backend as a
server-to-server credential, so users are not prompted again after a reconnect.

## ☁️ Render Blueprint

`render.yaml` provisions the backend, frontend, and a free PostgreSQL database.
It also generates one private `SERVICE_API_KEY` in the backend and references
that value from the frontend, preventing credential drift and user-facing API
key prompts. Only `GEMINI_API_KEY` must be supplied manually.

After the first Blueprint sync, both services deploy on every commit to `main`.
Render probes `/health` for liveness, while the frontend checks `/ready` before
allowing uploads or analysis. Sessions and uploaded CSV bytes remain available
across service restarts through PostgreSQL.

### 3. Launch the Stack
From the root directory of this repository, run:
```bash
docker-compose up --build
```

### 4. Access the Application
Once the containers are running:
- **Frontend UI**: [http://localhost:8501](http://localhost:8501)
- **Backend Swagger API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

## 🔒 Security & Privacy
This application is designed with security in mind:
- **No Data Exfiltration**: Only the *schema* of your uploaded CSV is sent to the LLM for query planning. The raw data *never* leaves your machine.
- **Strict AST Validation**: Generated SQL is parsed using `sqlglot`. If it contains any potentially destructive commands, the backend rejects it before execution.
- **Resource Constraints**: Queries are hard-limited to 5,000 rows and memory-bounded to prevent local OOM (Out-of-Memory) crashes on complex groupings.
- **Sanitized Errors**: Backend stack traces are isolated. The frontend only receives clean, user-friendly warnings.

## 📚 Development
To run the services natively without Docker:

**Backend:**
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd frontend
pip install -r requirements.txt
export BACKEND_URL=http://localhost:8000
streamlit run app.py
```\n\n## © Copyright and Ownership

Copyright © 2026 **Shrey Srivastava, B.Tech AIML**. All rights reserved.

This project is created, owned, and maintained by **Shrey Srivastava**.

