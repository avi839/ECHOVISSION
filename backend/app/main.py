"""FastAPI application entry point.

Run (from backend/):  .venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import delete_job_files, router
from app.config import get_settings
from app.db import Database
from app.services.job_queue import JobQueue

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("echovision")


def purge_expired(db: Database, days: int) -> int:
    if days <= 0:
        return 0
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    old = db.jobs_older_than(cutoff)
    for job in old:
        delete_job_files(job)
        db.delete_job(job["id"])
    return len(old)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = Database(settings.database_path)
    removed = purge_expired(db, settings.retention_days)
    if removed:
        log.info("Retention policy removed %d expired job(s)", removed)
    queue = JobQueue(db, settings)
    queue.start()
    app.state.db, app.state.queue = db, queue
    yield
    queue.stop()


app = FastAPI(title="EchoVision API", version="1.0.0", lifespan=lifespan,
              description="Explainable open-world audio-visual mismatch detection.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"])
app.include_router(router)
