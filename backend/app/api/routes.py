"""REST API (v1)."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError

from app.config import AnalysisOptions, get_settings, whisper_languages
from app.models.loaders import yolo_weights_path
from app.pipeline import media
from app.pipeline.ontology import load_ontology
from app.schemas import FeedbackIn, FeedbackOut, JobOut
from app.services.uploads import save_and_validate

router = APIRouter(prefix="/api/v1")
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
FRAME_RE = re.compile(r"^f_\d{6}\.jpg$")


def _state(request: Request):
    return request.app.state.db, request.app.state.queue


def _job_or_404(db, job_id: str) -> dict:
    if not JOB_ID_RE.match(job_id):
        raise HTTPException(404, "Job not found")
    job = db.get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _job_out(job: dict) -> JobOut:
    return JobOut(job_id=job["id"], status=job["status"], stage=job["stage"],
                  progress=job["progress"], original_filename=job["original_filename"],
                  created_at=job["created_at"], updated_at=job["updated_at"],
                  error=job["error"], overall_outcome=job["overall_outcome"],
                  duration=job["duration"], options=json.loads(job["options_json"] or "{}"))


@router.get("/health")
def health(request: Request):
    s = get_settings()
    onto = load_ontology()
    checks = {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "yamnet_weights": (s.models_dir / "yamnet.h5").exists(),
        "yolo_weights": yolo_weights_path(s).exists(),
        "ontology_classes": len(onto.label_to_category),
    }
    ok = all(v for k, v in checks.items() if k != "ontology_classes")
    return {"status": "ok" if ok else "degraded", "checks": checks,
            "queue_pending": request.app.state.queue.pending(),
            "models": {"audio": "YAMNet (PyTorch port)", "visual": s.yolo_model},
            "optional_modules": {
                "clip": "not enabled",
                "whisper": {"default_model": s.whisper_model, "mode": s.transcription,
                            "downloaded": sorted(p.stem for p in s.models_dir.glob("*.pt")
                                                 if p.stem in ("tiny", "base", "small"))}}}


@router.get("/config")
def config():
    s = get_settings()
    defaults = AnalysisOptions.defaults_from(s)
    schema = AnalysisOptions.model_json_schema()["properties"]
    return {"defaults": defaults.model_dump(),
            "ranges": {k: {"min": v.get("minimum"), "max": v.get("maximum")}
                       for k, v in schema.items() if "minimum" in v},
            "transcription": {
                "modes": ["auto", "always", "off"], "models": ["tiny", "base", "small"],
                "tasks": ["transcribe", "translate"],
                "languages": {"auto": "Detect automatically",
                              **{k: v.title() for k, v in sorted(whisper_languages().items(),
                                                                 key=lambda kv: kv[1])}}},
            "limits": {"max_upload_mb": s.max_upload_mb, "max_duration_sec": s.max_duration_sec,
                       "allowed_extensions": s.allowed_extensions,
                       "retention_days": s.retention_days}}


@router.post("/videos", status_code=202, response_model=JobOut)
async def upload_video(request: Request, file: UploadFile = File(...),
                       options: Optional[str] = Form(None)):
    db, q = _state(request)
    s = get_settings()
    try:
        raw = json.loads(options) if options else {}
        if not isinstance(raw, dict):
            raise ValueError("options must be a JSON object")
        opts = AnalysisOptions(**{**AnalysisOptions.defaults_from(s).model_dump(), **raw})
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid analysis options: {exc}") from exc
    job_id, path, info = await save_and_validate(file, s)
    db.create_job(job_id, Path(file.filename or "upload").name[:200], str(path), opts.model_dump())
    db.update_job(job_id, duration=info.duration, media_json=info.model_dump_json())
    q.submit(job_id)
    return _job_out(db.get_job(job_id))


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(request: Request, limit: int = Query(100, ge=1, le=500)):
    db, _ = _state(request)
    return [_job_out(j) for j in db.list_jobs(limit)]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, request: Request):
    db, _ = _state(request)
    return _job_out(_job_or_404(db, job_id))


def _job_dir(job_id: str) -> Path:
    return get_settings().processed_dir / job_id


@router.get("/jobs/{job_id}/results")
def get_results(job_id: str, request: Request):
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    if job["status"] != "completed":
        raise HTTPException(409, f"Job is {job['status']}; results are not available yet.")
    path = _job_dir(job_id) / "result.json"
    if not path.exists():
        raise HTTPException(404, "Result file missing")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["original_filename"] = job["original_filename"]
    data["feedback"] = db.list_feedback(job_id)
    return data


@router.get("/jobs/{job_id}/report")
def get_report(job_id: str, request: Request, format: str = Query("pdf", pattern="^(pdf|json)$")):
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    if job["status"] != "completed":
        raise HTTPException(409, "Report not available until the job is completed.")
    stem = Path(job["original_filename"]).stem[:60] or "video"
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", stem)
    if format == "json":
        return FileResponse(_job_dir(job_id) / "result.json", media_type="application/json",
                            filename=f"echovision_{safe}_{job_id[:8]}.json")
    pdf = _job_dir(job_id) / "report.pdf"
    if not pdf.exists():
        raise HTTPException(404, "PDF report missing")
    return FileResponse(pdf, media_type="application/pdf",
                        filename=f"echovision_{safe}_{job_id[:8]}.pdf")


@router.get("/jobs/{job_id}/video")
def get_video(job_id: str, request: Request):
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    path = Path(job["stored_path"])
    if not path.exists():
        raise HTTPException(404, "Media was deleted")
    mt = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime",
          ".webm": "video/webm", ".mkv": "video/x-matroska", ".avi": "video/x-msvideo"}
    return FileResponse(path, media_type=mt.get(path.suffix.lower(), "application/octet-stream"))


@router.get("/jobs/{job_id}/frames/{name}")
def get_frame(job_id: str, name: str, request: Request,
              annotated: bool = Query(True)):
    db, _ = _state(request)
    _job_or_404(db, job_id)
    if not FRAME_RE.match(name):
        raise HTTPException(404, "Frame not found")
    path = _job_dir(job_id) / ("annotated" if annotated else "frames") / name
    if not path.exists():
        raise HTTPException(404, "Frame not found")
    return FileResponse(path, media_type="image/jpeg")


@router.post("/jobs/{job_id}/feedback", response_model=FeedbackOut, status_code=201)
def add_feedback(job_id: str, body: FeedbackIn, request: Request):
    db, _ = _state(request)
    _job_or_404(db, job_id)
    return db.add_feedback(job_id, body.segment_index, body.verdict.value, body.comment)


@router.get("/jobs/{job_id}/feedback", response_model=list[FeedbackOut])
def list_feedback(job_id: str, request: Request):
    db, _ = _state(request)
    _job_or_404(db, job_id)
    return db.list_feedback(job_id)


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, request: Request):
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    if job["status"] == "running":
        raise HTTPException(409, "Cannot delete a job while it is running.")
    delete_job_files(job)
    db.delete_job(job_id)


def delete_job_files(job: dict) -> None:
    s = get_settings()
    p = Path(job["stored_path"])
    if p.exists() and p.resolve().parent == s.uploads_dir.resolve():
        p.unlink()
    d = s.processed_dir / job["id"]
    if d.exists() and d.resolve().parent == s.processed_dir.resolve():
        shutil.rmtree(d, ignore_errors=True)


__all__ = ["router", "delete_job_files", "media"]
