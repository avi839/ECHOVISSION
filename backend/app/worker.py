"""Analysis worker. Runs in its own process: `python -m app.worker <job_id>`.

A separate process per job means all model memory (PyTorch, YOLO, YAMNet) is
returned to the OS when the job ends, and a crash cannot take down the API.
"""
from __future__ import annotations

import json
import logging
import sys
import traceback
from pathlib import Path

from app.config import AnalysisOptions, get_settings
from app.db import Database
from app.pipeline.media import MediaError
from app.pipeline.runner import analyze_video
from app.reports.objects_pdf import build_objects_pdf
from app.reports.pdf_report import build_pdf

log = logging.getLogger("echovision.worker")


def job_dir(job_id: str) -> Path:
    return get_settings().processed_dir / job_id


def run_job(job_id: str) -> int:
    settings = get_settings()
    db = Database(settings.database_path)
    job = db.get_job(job_id)
    if job is None:
        log.error("job %s not found", job_id)
        return 2
    opts = AnalysisOptions(**json.loads(job["options_json"] or "{}"))
    out = job_dir(job_id)

    def progress(stage: str, p: float) -> None:
        db.update_job(job_id, stage=stage, progress=round(p, 3))

    db.update_job(job_id, status="running", stage="starting", progress=0.01, error=None)
    try:
        result = analyze_video(Path(job["stored_path"]), out, settings, opts, job_id, progress)
        (out / "result.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
        progress("building_report", 0.98)
        build_pdf(result, out / "report.pdf", out / "annotated", job["original_filename"])
        build_objects_pdf(result, out / "objects.pdf", out / "annotated", job["original_filename"])
        db.update_job(job_id, status="completed", stage="completed", progress=1.0,
                      overall_outcome=result.overall_outcome.value,
                      duration=result.media.duration,
                      media_json=result.media.model_dump_json())
        return 0
    except MediaError as exc:
        db.update_job(job_id, status="failed", stage="failed", error=str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - report any failure to the user
        log.error("job %s failed\n%s", job_id, traceback.format_exc())
        db.update_job(job_id, status="failed", stage="failed",
                      error=f"Internal error during analysis: {type(exc).__name__}: {exc}"[:1000])
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if len(sys.argv) != 2:
        print("usage: python -m app.worker <job_id>")
        sys.exit(2)
    sys.exit(run_job(sys.argv[1]))
