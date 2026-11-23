"""REST API (v1)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from app.config import AnalysisOptions, get_settings, whisper_languages
from app.models.loaders import yolo_weights_path
from app.pipeline import media, translator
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


def _job_out(job: dict, preview: bool = False) -> JobOut:
    return JobOut(job_id=job["id"], status=job["status"], stage=job["stage"],
                  progress=job["progress"], original_filename=job["original_filename"],
                  created_at=job["created_at"], updated_at=job["updated_at"],
                  error=job["error"], overall_outcome=job["overall_outcome"],
                  duration=job["duration"], options=json.loads(job["options_json"] or "{}"),
                  preview=_preview(job) if preview else None)


def _preview(job: dict) -> dict | None:
    """Card summary for the dashboard, computed once from result.json and cached."""
    if job["status"] != "completed":
        return None
    d = get_settings().processed_dir / job["id"]
    cached = d / "preview.json"
    if cached.exists():
        try:
            return json.loads(cached.read_text(encoding="utf-8"))
        except ValueError:
            pass
    try:
        r = json.loads((d / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    tr = r.get("transcript") or {}
    quote = None
    if tr.get("status") == "completed" and tr.get("segments"):
        good = [s for s in tr["segments"] if not s.get("low_confidence")] or tr["segments"]
        text = " ".join(s["text"] for s in good).strip()
        quote = (text[:180].rsplit(" ", 1)[0] + "…") if len(text) > 180 else text
    classes = (r.get("object_report") or {}).get("classes") or []
    summary = r.get("summary") or {}
    out = {
        "quote": quote or None,
        "language": tr.get("language_name") if quote else None,
        "objects": [{"label": c["label"], "max_at_once": c["max_at_once"]}
                    for c in classes if not c.get("brief_only")][:3],
        "sounds": [a["label"] for a in summary.get("top_audio_labels", [])[:3]],
        "flagged_segments": summary.get("flagged_segments", 0),
    }
    try:
        cached.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return out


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
    return [_job_out(j, preview=True) for j in db.list_jobs(limit)]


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
def get_report(job_id: str, request: Request,
               format: str = Query("pdf", pattern="^(pdf|json|objects)$")):
    """format=pdf (full report), json (all data), objects (separate object-inventory PDF)."""
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    if job["status"] != "completed":
        raise HTTPException(409, "Report not available until the job is completed.")
    stem = Path(job["original_filename"]).stem[:60] or "video"
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", stem)
    d = _job_dir(job_id)
    if format == "json":
        return FileResponse(d / "result.json", media_type="application/json",
                            filename=f"echovision_{safe}_{job_id[:8]}.json")
    if format == "objects":
        pdf = d / "objects.pdf"
        if not pdf.exists():  # results from before this feature: build on demand
            from app.reports.objects_pdf import build_objects_pdf
            from app.schemas import AnalysisResult
            res = AnalysisResult.model_validate_json((d / "result.json").read_text(encoding="utf-8"))
            if res.object_report is None:
                raise HTTPException(404, "This analysis predates the object report. Re-upload the video.")
            build_objects_pdf(res, pdf, d / "annotated", job["original_filename"])
        return FileResponse(pdf, media_type="application/pdf",
                            filename=f"echovision_objects_{safe}_{job_id[:8]}.pdf")
    pdf = d / "report.pdf"
    if not pdf.exists():
        raise HTTPException(404, "PDF report missing")
    return FileResponse(pdf, media_type="application/pdf",
                        filename=f"echovision_{safe}_{job_id[:8]}.pdf")


LANG_RE = re.compile(r"^[a-z]{2,3}$")


class TranslationIn(BaseModel):
    target: str = Field(..., min_length=2, max_length=3)


def _translation_state(job_id: str, lang: str) -> dict | None:
    d = _job_dir(job_id) / "translations"
    st = d / f"{lang}.status.json"
    if not st.exists():
        return None
    state = json.loads(st.read_text(encoding="utf-8"))
    out = d / f"{lang}.json"
    if state.get("status") == "completed" and out.exists():
        state["result"] = json.loads(out.read_text(encoding="utf-8"))
    return state


@router.get("/translation/languages")
def translation_languages():
    s = get_settings()
    return {"languages": {k: v[1] for k, v in translator.LANGS.items()},
            "model": translator.MODEL_LABEL, "downloaded": translator.is_downloaded(s.models_dir),
            "download_mb": 2400}


@router.get("/jobs/{job_id}/translations")
def list_translations(job_id: str, request: Request):
    db, _ = _state(request)
    _job_or_404(db, job_id)
    d = _job_dir(job_id) / "translations"
    langs = sorted(p.name.split(".")[0] for p in d.glob("*.status.json")) if d.exists() else []
    return {lang: _translation_state(job_id, lang) for lang in langs}


@router.post("/jobs/{job_id}/translations", status_code=202)
def request_translation(job_id: str, body: TranslationIn, request: Request):
    db, q = _state(request)
    job = _job_or_404(db, job_id)
    lang = body.target.lower()
    if not LANG_RE.match(lang) or lang not in translator.LANGS:
        raise HTTPException(422, f"Unsupported target language '{body.target}'.")
    if job["status"] != "completed":
        raise HTTPException(409, "Translate after the analysis has completed.")
    res = json.loads((_job_dir(job_id) / "result.json").read_text(encoding="utf-8"))
    tr = res.get("transcript") or {}
    if tr.get("status") != "completed" or not tr.get("segments"):
        raise HTTPException(409, "This video has no transcript to translate.")
    if tr.get("language") == lang:
        raise HTTPException(422, "The transcript is already in that language.")
    if tr.get("language") not in translator.LANGS:
        raise HTTPException(422, f"Translation from '{tr.get('language')}' is not supported.")
    state = _translation_state(job_id, lang)
    if state and state.get("status") in ("queued", "running", "completed"):
        return state
    from app.translate_worker import write_status
    write_status(job_id, lang, status="queued", stage="queued", progress=0.0)
    q.submit_translation(job_id, lang)
    return _translation_state(job_id, lang)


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


@router.get("/jobs/{job_id}/thumbnail")
def get_thumbnail(job_id: str, request: Request):
    """One frame from about 30% into the video, 640 px wide, cached as thumb.jpg.

    Made on demand straight from the stored video, so it also works for queued and
    running jobs and for analyses made before this endpoint existed.
    """
    db, _ = _state(request)
    job = _job_or_404(db, job_id)
    d = _job_dir(job_id)
    thumb = d / "thumb.jpg"
    if not thumb.exists():
        src = Path(job["stored_path"])
        if not src.exists():
            raise HTTPException(404, "Media was deleted")
        d.mkdir(parents=True, exist_ok=True)
        dur = float(job["duration"] or 0)
        tmp = d / f"thumb_{uuid.uuid4().hex[:8]}.jpg"
        for t in (max(0.0, min(dur * 0.3, dur - 0.5)), 0.0):  # retry at 0 if the seek misses
            subprocess.run([media._bin("ffmpeg"), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(src),
                            "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-q:v", "4", str(tmp)],
                           capture_output=True, timeout=60, check=False)
            if tmp.exists() and tmp.stat().st_size > 0:
                break
        if not tmp.exists():
            raise HTTPException(404, "Could not create a thumbnail")
        tmp.replace(thumb)
    return FileResponse(thumb, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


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
