"""
SIATA Intelligence - Backend Application Entrypoint.
FastAPI service orchestrating Ingestion, ML models, Jev Agent, and REST API.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from backend.database.connection import init_db
from backend.logging_config import configure_logging
from backend.api.routes import router
from backend.api.request_context import RequestIdMiddleware
from backend.services.scheduler import periodic_worker, pipeline_jobs


configure_logging()
logger = logging.getLogger(__name__)


def _embedded_workers_enabled() -> bool:
    """Workers run inside the API only when no standalone scheduler is deployed."""
    return os.getenv("DEEPCLIMATE_EMBEDDED_WORKERS", "true").strip().lower() not in {"0", "false", "no", "off"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing SIATA Intelligence database")
    init_db()
    workers = []
    if _embedded_workers_enabled():
        jobs = pipeline_jobs()
        workers = [
            asyncio.create_task(periodic_worker(source_id, interval, job), name=f"pipeline:{source_id}")
            for source_id, interval, job in jobs
        ]
        app.state.pipeline_jobs = [source_id for source_id, _, _ in jobs]
        logger.info("Embedded pipeline workers started: %s", app.state.pipeline_jobs)
    else:
        app.state.pipeline_jobs = []
        logger.info("Embedded workers disabled; expecting a standalone scheduler process")
    app.state.pipeline_workers = workers
    yield
    for worker in workers:
        worker.cancel()
    if workers:
        await asyncio.gather(*workers, return_exceptions=True)
    logger.info("SIATA Intelligence workers stopped")


app = FastAPI(
    title="DeepClimate API",
    description="Experimental Environmental AI Platform for the Aburrá Valley consuming official SIATA data.",
    version="2.1.0",
    lifespan=lifespan
)

app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)

# CORS configuration for Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Internal-API-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestIdMiddleware)

app.include_router(router)


@app.get("/")
def root():
    return {
        "service": "DeepClimate API",
        "status": "available",
        "docs": "/docs",
        "frontend": "Start the Next.js application from frontend/.",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=os.getenv("API_RELOAD", "false").strip().lower() in {"1", "true", "yes"},
    )
