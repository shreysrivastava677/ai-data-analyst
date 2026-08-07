FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Backend port will be assigned dynamically by Cloud Run

# Run FastAPI as a non-root user
RUN mkdir -p /app/data/uploads /app/data/artifacts \
    && useradd -m appuser \
    && chown -R appuser:appuser /app
USER appuser

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
