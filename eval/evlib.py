"""Shared evaluation helpers: manifest loading, cached analysis, re-fusion, metrics.

The expensive model inference runs once per clip and is cached as result.json.
Fusion is then re-run from the cached events with any thresholds, which makes
threshold tuning on the validation split cheap and reproducible.
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import AnalysisOptions, get_settings  # noqa: E402
from app.pipeline import alignment, fusion  # noqa: E402
from app.pipeline.ontology import load_ontology  # noqa: E402
from app.schemas import AnalysisResult, Event, Outcome, QualityFlags  # noqa: E402

CLASSES = [o.value for o in Outcome]
MISMATCH = Outcome.potential_mismatch.value
MANIFEST_FIELDS = ["clip_id", "path", "split", "group", "label", "domain", "conditions",
                   "source", "source_group", "license", "mismatch_intervals", "notes"]


@dataclass
class Clip:
    clip_id: str
    path: Path
    split: str
    group: str
    label: str
    domain: str
    conditions: list[str]
    source_group: str
    mismatch_intervals: list[tuple[float, float]]


def parse_intervals(text: str) -> list[tuple[float, float]]:
    out = []
    for part in (text or "").split(";"):
        part = part.strip()
        if part:
            a, b = part.split("-")
            out.append((float(a), float(b)))
    return out


def load_manifest(path: Path, split: str | None = None) -> list[Clip]:
    clips = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if (row.get("exclude_reason") or "").strip():
                continue  # removed during review; reason kept in the manifest
            if split and row["split"] != split:
                continue
            if row["label"] not in CLASSES:
                raise ValueError(f"{row['clip_id']}: unknown label {row['label']}")
            p = Path(row["path"])
            clips.append(Clip(
                clip_id=row["clip_id"], path=p if p.is_absolute() else (path.parent / p).resolve(),
                split=row["split"], group=row.get("group", ""), label=row["label"],
                domain=row.get("domain", "") or "unspecified",
                conditions=[c for c in (row.get("conditions") or "").split(";") if c],
                source_group=row.get("source_group") or row["clip_id"],
                mismatch_intervals=parse_intervals(row.get("mismatch_intervals", ""))))
    return clips


def check_leakage(clips: list[Clip]) -> list[str]:
    """Source groups (recordings/sessions) must not appear in more than one split."""
    seen: dict[str, set[str]] = {}
    for c in clips:
        seen.setdefault(c.source_group, set()).add(c.split)
    return [g for g, s in seen.items() if len(s) > 1]


def analyse_cached(clip: Clip, cache_dir: Path, force: bool = False) -> AnalysisResult:
    from app.pipeline.runner import analyze_video

    out = cache_dir / clip.clip_id
    res_path = out / "result.json"
    if res_path.exists() and not force:
        return AnalysisResult.model_validate_json(res_path.read_text(encoding="utf-8"))
    s = get_settings()
    res = analyze_video(clip.path, out, s, AnalysisOptions.defaults_from(s), job_id=clip.clip_id)
    res_path.write_text(res.model_dump_json(indent=2), encoding="utf-8")
    return res


def refuse(res: AnalysisResult, opts: AnalysisOptions):
    """Re-run alignment + fusion on cached events with new decision thresholds.

    Only threshold-type options can change here; frame interval and audio
    threshold affect inference and require re-running the pipeline.
    """
    onto = load_ontology()
    events = [Event.model_validate(e) if isinstance(e, dict) else e for e in res.events]
    audio = [e for e in events if e.modality.value == "audio"]
    visual = [e for e in events if e.modality.value == "visual"]
    end = res.windows[-1]["end_time"] if res.windows else res.media.duration
    frames = [(f["index"], f["timestamp"]) for f in res.sampled_frames]
    wins = alignment.align(audio, visual, frames, end, res.options["analysis_window_sec"],
                           opts.alignment_tolerance_sec)
    by_idx = {w["index"]: w for w in res.windows}
    decisions = []
    for w in wins:
        cached = by_idx.get(w.index, {})
        has_audio = "no_audio_stream" not in cached.get("reasons", [])
        q = QualityFlags(issues=list(cached.get("quality_issues", [])))
        decisions.append(fusion.decide_window(w, onto, opts, q, has_audio))
    overall, _ = fusion.overall_outcome(decisions)
    return overall.value, decisions


# --------------------------------------------------------------------------- metrics
def confusion(y_true: list[str], y_pred: list[str]) -> dict[str, dict[str, int]]:
    m = {t: {p: 0 for p in CLASSES} for t in CLASSES}
    for t, p in zip(y_true, y_pred):
        m[t][p] += 1
    return m


def prf(m, cls: str) -> tuple[float, float, float]:
    tp = m[cls][cls]
    fp = sum(m[t][cls] for t in CLASSES if t != cls)
    fn = sum(m[cls][p] for p in CLASSES if p != cls)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def summary_metrics(y_true: list[str], y_pred: list[str]) -> dict:
    m = confusion(y_true, y_pred)
    per = {c: dict(zip(("precision", "recall", "f1"), prf(m, c))) for c in CLASSES}
    present = [c for c in CLASSES if any(t == c for t in y_true)]
    neg = [i for i, t in enumerate(y_true) if t != MISMATCH]
    fpr = (sum(y_pred[i] == MISMATCH for i in neg) / len(neg)) if neg else None
    return {
        "n": len(y_true),
        "accuracy": sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true) if y_true else None,
        "macro_f1": sum(per[c]["f1"] for c in present) / len(present) if present else None,
        "mismatch_precision": per[MISMATCH]["precision"],
        "mismatch_recall": per[MISMATCH]["recall"],
        "mismatch_f1": per[MISMATCH]["f1"],
        "false_positive_rate": fpr,
        "per_class": per,
        "confusion": m,
    }


def interval_iou(pred: list[tuple[float, float]], gold: list[tuple[float, float]],
                 step: float = 0.05) -> float | None:
    """Time-IoU between predicted flagged intervals and annotated mismatch intervals."""
    if not gold:
        return None
    end = max([b for _, b in pred + gold] or [0])
    inter = union = 0
    t = 0.0
    while t < end:
        a = any(s <= t < e for s, e in pred)
        g = any(s <= t < e for s, e in gold)
        inter += a and g
        union += a or g
        t += step
    return inter / union if union else 0.0
