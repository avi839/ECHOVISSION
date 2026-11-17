"""Single-concurrency job queue that launches one worker subprocess at a time.

Running one job at a time keeps peak memory bounded on an 8 GB machine. Jobs
survive API restarts: queued jobs are re-enqueued on startup, and jobs that
were running when the API stopped are marked failed (they can be re-uploaded).
"""
from __future__ import annotations

import logging
import queue
import subprocess
import sys
import threading
from pathlib import Path

from app.config import Settings
from app.db import Database

log = logging.getLogger("echovision.queue")
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class JobQueue:
    def __init__(self, db: Database, settings: Settings):
        self.db = db
        self.settings = settings
        self._q: "queue.Queue[str]" = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._current: subprocess.Popen | None = None

    def start(self) -> None:
        for job in self.db.jobs_with_status("running"):
            self.db.update_job(job["id"], status="failed", stage="failed",
                               error="Analysis was interrupted because the server stopped.")
        for job in self.db.jobs_with_status("queued"):
            self._q.put(job["id"])
        self._thread = threading.Thread(target=self._loop, name="echovision-jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._q.put("")
        if self._current and self._current.poll() is None:
            self._current.terminate()

    def submit(self, job_id: str) -> None:
        self._q.put(job_id)

    def pending(self) -> int:
        return self._q.qsize()

    def _loop(self) -> None:
        while not self._stop.is_set():
            job_id = self._q.get()
            if not job_id or self._stop.is_set():
                continue
            job = self.db.get_job(job_id)
            if not job or job["status"] != "queued":
                continue
            log_path = self.settings.processed_dir / job_id / "worker.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(log_path, "ab") as lf:
                    self._current = subprocess.Popen(
                        [sys.executable, "-m", "app.worker", job_id], cwd=str(BACKEND_DIR),
                        stdout=lf, stderr=subprocess.STDOUT)
                    try:
                        code = self._current.wait(timeout=self.settings.job_timeout_sec)
                    except subprocess.TimeoutExpired:
                        self._current.kill()
                        code = -1
                        self.db.update_job(job_id, status="failed", stage="failed",
                                           error="Analysis exceeded the processing time limit.")
                job = self.db.get_job(job_id)
                if job and job["status"] not in ("completed", "failed"):
                    self.db.update_job(job_id, status="failed", stage="failed",
                                       error=f"Worker exited unexpectedly (code {code}). "
                                             "See worker.log in the job folder.")
            except Exception as exc:  # noqa: BLE001
                log.exception("failed to run job %s", job_id)
                self.db.update_job(job_id, status="failed", stage="failed", error=str(exc))
            finally:
                self._current = None
