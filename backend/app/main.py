from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uuid

from app.core.config import settings
from app.core.errors import APIError
import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from app.core.database import delete_expired_sessions
from app.api import sessions, datasets, analysis
from app.core.logging import setup_logging
import time

setup_logging()
logger = logging.getLogger(__name__)

async def cleanup_loop():
    while True:
        try:
            await asyncio.to_thread(delete_expired_sessions)
        except Exception:
            logger.exception("Session cleanup failed")
        await asyncio.sleep(3600)

@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_task = asyncio.create_task(cleanup_loop())
    
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task

app = FastAPI(
    title="AI Data Analyst Backend",
    description="Backend service for AI Data Analyst",
    version="1.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    logger.info(f"Request: {request.method} {request.url.path} - Status: {response.status_code} - Time: {process_time:.4f}s")
    return response

@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.error_code,
            "message": exc.message,
            "correlation_id": exc.correlation_id or str(uuid.uuid4()),
            "retryable": exc.retryable
        },
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import logging
    logging.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred. Please try again.",
            "correlation_id": str(uuid.uuid4()),
            "retryable": True
        },
    )

@app.get("/health")
async def health_check():
    return {"status": "ok", "version": "1.0.0"}

@app.get("/ready")
async def ready_check():
    from app.core.database import engine
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as e:
        import logging
        logging.error(f"Ready check failed: {e}")
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Database unavailable")

@app.get("/api/config/auth")
async def get_auth_config():
    return {"auth_required": bool(settings.APP_API_KEY)}

from fastapi import Depends
from app.core.security import verify_api_key

app.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"], dependencies=[Depends(verify_api_key)])
app.include_router(datasets.router, prefix="/api/datasets", tags=["datasets"], dependencies=[Depends(verify_api_key)])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"], dependencies=[Depends(verify_api_key)])
