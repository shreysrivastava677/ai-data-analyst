# AI Data Analyst 📊

An intelligent, autonomous Data Analyst application powered by FastAPI, Streamlit, and Google Gemini. Upload your CSV files and ask natural-language questions to generate SQL queries, Pandas insights, and interactive Plotly charts securely and instantaneously.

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
- **State Management**: SQLite locally; PostgreSQL/Neon for cloud deployments
- **LLM Provider**: Google Gemini (`gemini-3.1-flash-lite` by default)

## 🛠️ Quick Start (Docker)

The easiest way to run the AI Data Analyst is using Docker Compose.

### 1. Prerequisites
- [Docker](https://docs.docker.com/get-docker/) installed.
- A [Google Gemini API Key](https://aistudio.google.com/app/apikey).

### 2. Configure Environment Variables
Before launching the containers, create a `.env` file in the root directory and add your API key:

```text
GEMINI_API_KEY=your-api-key-here
APP_API_KEY=replace-with-a-long-random-shared-key
LLM_MODEL=gemini-3.1-flash-lite
```

`APP_API_KEY` is shared by the frontend and backend. It is not the Gemini key.
For cloud deployments, store both values in the platform's secret manager.

Docker Compose will automatically read this `.env` file when starting the services.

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
```
