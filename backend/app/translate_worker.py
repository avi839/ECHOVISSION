"""Translation worker: `python -m app.translate_worker <job_id> <target_lang>`.

Runs in its own process (like the analysis worker), so the translation model's
memory is released when it finishes. Status and output are files in
processed/<job_id>/translations/: <lang>.status.json and <lang>.json.
After a successful translation the PDF report is rebuilt so it includes it.
"""
from __future__ import annotations

import json
import logging
import sys
import traceback

from app.config import get_settings
from app.db import Database
from app.pipeline import translator
from app.schemas import AnalysisResult

log = logging.getLogger("echovision.translate")


def status_path(job_id: str, lang: str):
    return get_settings().processed_dir / job_id / "translations" / f"{lang}.status.json"


def write_status(job_id: str, lang: str, **fields) -> None:
    p = status_path(job_id, lang)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"target_language": lang, **fields}), encoding="utf-8")
    tmp.replace(p)


def run(job_id: str, lang: str) -> int:
    s = get_settings()
    d = s.processed_dir / job_id
    try:
        res = AnalysisResult.model_validate_json((d / "result.json").read_text(encoding="utf-8"))
        tr = res.transcript
        if tr is None or tr.status != "completed" or not tr.segments:
            raise ValueError("There is no transcript to translate.")
        write_status(job_id, lang, status="running", stage="loading model", progress=0.05)
        out = translator.translate_transcript(
            tr, lang, s.models_dir,
            progress=lambda p: write_status(job_id, lang, status="running", stage="translating",
                                            progress=round(0.1 + 0.85 * p, 3)))
        (d / "translations" / f"{lang}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                                         encoding="utf-8")
        try:
            from app.reports.pdf_report import build_pdf
            db = Database(s.database_path)
            job = db.get_job(job_id)
            build_pdf(res, d / "report.pdf", d / "annotated", job["original_filename"] if job else "video")
        except Exception:  # noqa: BLE001 - the translation itself succeeded
            log.warning("PDF rebuild failed\n%s", traceback.format_exc())
        write_status(job_id, lang, status="completed", stage="completed", progress=1.0)
        return 0
    except Exception as exc:  # noqa: BLE001
        log.error("translation failed\n%s", traceback.format_exc())
        write_status(job_id, lang, status="failed", stage="failed", progress=0.0,
                     error=f"{type(exc).__name__}: {exc}"[:500])
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) != 3:
        print("usage: python -m app.translate_worker <job_id> <lang>")
        sys.exit(2)
    sys.exit(run(sys.argv[1], sys.argv[2]))
