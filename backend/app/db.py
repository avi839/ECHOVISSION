"""SQLite persistence for jobs and reviewer feedback.

A new connection is opened per operation so the API process and the worker
subprocess can both write safely (SQLite WAL mode + busy timeout).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    options_json TEXT NOT NULL DEFAULT '{}',
    media_json TEXT,
    overall_outcome TEXT,
    duration REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    segment_index INTEGER,
    verdict TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_job ON feedback(job_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # --- jobs -------------------------------------------------------------
    def create_job(self, job_id: str, original_filename: str, stored_path: str,
                   options: dict[str, Any]) -> None:
        ts = now_iso()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO jobs (id, original_filename, stored_path, status, stage, progress,"
                " options_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (job_id, original_filename, stored_path, "queued", "queued", 0.0,
                 json.dumps(options), ts, ts),
            )

    def update_job(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        allowed = {"status", "stage", "progress", "error", "media_json",
                   "overall_outcome", "duration"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Unknown job fields: {bad}")
        fields["updated_at"] = now_iso()
        cols = ", ".join(f"{k}=?" for k in fields)
        with self.connect() as conn:
            conn.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list_jobs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def jobs_with_status(self, *statuses: str) -> list[dict[str, Any]]:
        q = ",".join("?" for _ in statuses)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM jobs WHERE status IN ({q}) ORDER BY created_at", statuses
            ).fetchall()
        return [dict(r) for r in rows]

    def jobs_older_than(self, iso_ts: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE created_at < ? AND status IN ('completed','failed')",
                (iso_ts,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_job(self, job_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM feedback WHERE job_id=?", (job_id,))
            conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))

    # --- feedback -----------------------------------------------------------
    def add_feedback(self, job_id: str, segment_index: Optional[int], verdict: str,
                     comment: str) -> dict[str, Any]:
        ts = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO feedback (job_id, segment_index, verdict, comment, created_at)"
                " VALUES (?,?,?,?,?)",
                (job_id, segment_index, verdict, comment, ts),
            )
            fid = cur.lastrowid
        return {"id": fid, "job_id": job_id, "segment_index": segment_index,
                "verdict": verdict, "comment": comment, "created_at": ts}

    def list_feedback(self, job_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM feedback WHERE job_id=? ORDER BY id", (job_id,)
            ).fetchall()
        return [dict(r) for r in rows]
