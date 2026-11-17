"""PDF summary report (ReportLab)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from app.schemas import AnalysisResult

OUTCOME_COLORS = {
    "consistent": colors.HexColor("#15803d"),
    "potential_mismatch": colors.HexColor("#b91c1c"),
    "insufficient_evidence": colors.HexColor("#a16207"),
}
OUTCOME_TEXT = {
    "consistent": "Consistent",
    "potential_mismatch": "Potential mismatch",
    "insufficient_evidence": "Insufficient evidence / needs review",
}


LATIN_SCRIPT_LANGS = {"en", "fr", "de", "es", "it", "pt", "nl", "sv", "no", "da", "fi", "pl",
                      "cs", "ro", "hu", "tr", "id", "ms", "vi", "sw", "tl", "ca", "hr", "sk"}
FONT_CANDIDATES = [  # (name, path, subfont index for .ttc)
    ("NirmalaUI", r"C:\Windows\Fonts\Nirmala.ttc", 0),   # Latin + Indic scripts
    ("SegoeUI", r"C:\Windows\Fonts\segoeui.ttf", None),
    ("ArialUni", r"C:\Windows\Fonts\arial.ttf", None),
    ("DejaVuSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", None),
]


@lru_cache
def _unicode_font() -> str:
    """Register a TrueType font so non-ASCII transcript text is not drawn as boxes."""
    for name, path, idx in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                kw = {"subfontIndex": idx} if idx is not None else {}
                pdfmetrics.registerFont(TTFont(name, path, **kw))
                return name
            except Exception:  # noqa: BLE001 - try the next font
                continue
    return "Helvetica"


def _ts(t: float) -> str:
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:05.2f}"


def build_pdf(result: AnalysisResult, out_path: Path, frames_dir: Path,
              original_filename: str, max_segment_pages: int = 25) -> Path:
    uni = _unicode_font()
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8.5, leading=11)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=13)
    h = styles["Heading2"]
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=16 * mm,
                            rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="EchoVision analysis report")
    el = []
    el.append(Paragraph("EchoVision: audio-visual consistency report", styles["Title"]))
    oc = result.overall_outcome.value
    el.append(Paragraph(
        f'<font color="{OUTCOME_COLORS[oc].hexval()}"><b>Overall: {OUTCOME_TEXT[oc]}</b></font>',
        styles["Heading2"]))
    el.append(Paragraph(escape(result.overall_explanation), body))
    el.append(Spacer(1, 6))

    m = result.media
    meta = [
        ["File", escape(original_filename)], ["Job ID", result.job_id],
        ["Duration", f"{m.duration:.2f} s"], ["Resolution", f"{m.width}x{m.height} @ {m.fps} fps"],
        ["Codecs", f"video {m.video_codec}, audio {m.audio_codec or 'none'}"],
        ["Windows analysed", str(result.summary["window_count"])],
        ["Window outcomes", ", ".join(f"{OUTCOME_TEXT[k]}: {v}"
                                      for k, v in result.summary["window_outcomes"].items())],
        ["Models", f"{result.models['audio']}; {result.models['visual']}"],
        ["Processing time", f"{result.processing['total_sec']} s, peak RAM "
                            f"{result.processing['peak_rss_mb']} MB"],
    ]
    t = Table([[Paragraph(f"<b>{a}</b>", small), Paragraph(str(b), small)] for a, b in meta],
              colWidths=[38 * mm, 140 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [t, Spacer(1, 8)]

    el.append(Paragraph("Segments", h))
    rows = [["#", "Interval", "Outcome", "Mismatch", "Support", "Reasons"]]
    for s in result.segments:
        rows.append([str(s.index), f"{_ts(s.start_time)}-{_ts(s.end_time)}",
                     Paragraph(f'<font color="{OUTCOME_COLORS[s.outcome.value].hexval()}">'
                               f"{OUTCOME_TEXT[s.outcome.value]}</font>", small),
                     f"{s.mismatch_score:.2f}", f"{s.support_score:.2f}",
                     Paragraph(escape(", ".join(s.uncertainty_reasons) or "-"), small)])
    st = Table(rows, colWidths=[8 * mm, 30 * mm, 42 * mm, 18 * mm, 18 * mm, 62 * mm],
               repeatRows=1)
    st.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                            ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    el += [st, Spacer(1, 8)]

    detail = [s for s in result.segments if s.outcome.value != "consistent"] or result.segments
    detail = sorted(detail, key=lambda s: -s.mismatch_score)[:max_segment_pages]
    el.append(Paragraph("Evidence for flagged and uncertain segments", h))
    for s in sorted(detail, key=lambda s: s.start_time):
        block = [Paragraph(
            f'<b>Segment {s.index}: {_ts(s.start_time)}-{_ts(s.end_time)}</b>, '
            f'<font color="{OUTCOME_COLORS[s.outcome.value].hexval()}">'
            f"{OUTCOME_TEXT[s.outcome.value]}</font>", body),
            Paragraph(escape(s.explanation), small)]
        vis = ", ".join(f"{e.label} {e.confidence:.2f}" for e in s.visual_events[:8]) or "none"
        aud = ", ".join(f"{e.label} {e.confidence:.2f}" for e in s.audio_events[:8]) or "none"
        block.append(Paragraph(f"<b>Visual:</b> {escape(vis)}", small))
        block.append(Paragraph(f"<b>Audio:</b> {escape(aud)}", small))
        if s.speech_text:
            block.append(Paragraph(f"<b>Speech:</b> <font name='{uni}'>\u201c{escape(s.speech_text)}"
                                   "\u201d</font>", small))
        if s.uncertainty_reasons:
            block.append(Paragraph(f"<b>Uncertainty:</b> {escape(', '.join(s.uncertainty_reasons))}",
                                   small))
        if s.keyframe and (frames_dir / s.keyframe).exists():
            block.append(Image(str(frames_dir / s.keyframe), width=80 * mm, height=45 * mm,
                               kind="proportional"))
        block.append(Spacer(1, 8))
        el.append(KeepTogether(block))

    tr = result.transcript
    el.append(Paragraph("Speech transcript", h))
    if tr is None or tr.status != "completed":
        el.append(Paragraph(escape(tr.reason if tr and tr.reason else "Not available."), small))
    elif not tr.segments:
        el.append(Paragraph("Whisper ran but produced no text.", small))
    else:
        lang = tr.language_name or tr.language
        if tr.language_probability is not None:
            lang += f" (detected, p={tr.language_probability:.2f})"
        el.append(Paragraph(escape(f"{tr.model}; {tr.task}; language: {lang}. Lines marked * "
                                   "have low decoding confidence."), small))
        trows = [["Time", "Text", "Conf."]]
        for t in tr.segments:
            trows.append([f"{_ts(t.start)}-{_ts(t.end)}",
                          Paragraph(f"<font name='{uni}'>{escape(t.text)}</font>"
                                    + (" *" if t.low_confidence else ""), small),
                          f"{t.confidence:.2f}"])
        tt = Table(trows, colWidths=[30 * mm, 132 * mm, 16 * mm], repeatRows=1)
        tt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                                ("FONTSIZE", (0, 0), (-1, -1), 8),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(tt)
        if uni == "Helvetica" or tr.language not in LATIN_SCRIPT_LANGS:
            el.append(Paragraph("Note: the PDF renderer does not shape complex scripts (for example "
                                "Tamil or Hindi) correctly. The web workspace and the JSON export "
                                "contain the exact text.", small))
    el.append(Spacer(1, 8))

    # Translations made on demand from the workspace (translations/<lang>.json)
    for tp in sorted((frames_dir.parent / "translations").glob("*.json")):
        if tp.name.endswith(".status.json"):
            continue
        try:
            t = json.loads(tp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        el.append(Paragraph(f"Translation: {escape(t.get('target_name', tp.stem))}", h))
        el.append(Paragraph(escape(f"{t.get('model', '')}. Machine translation can change meaning; "
                                   "check important lines against the original."), small))
        rows = [["Time", "Translated text"]]
        for sgm in t.get("segments", []):
            rows.append([f"{_ts(sgm['start'])}-{_ts(sgm['end'])}",
                         Paragraph(f"<font name='{uni}'>{escape(sgm['text'])}</font>", small)])
        tt = Table(rows, colWidths=[30 * mm, 148 * mm], repeatRows=1)
        tt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                                ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el += [tt, Spacer(1, 8)]

    if result.object_report and result.object_report.classes:
        el.append(Paragraph("Objects (summary)", h))
        el.append(Paragraph("Most of each object visible at the same time. Per-interval counts, "
                            "appearances and keyframes are in the separate object report.", small))
        orows = [["Object", "Max at once", "Present", "First seen"]]
        for c in result.object_report.classes[:20]:
            orows.append([c.label + (" *" if c.brief_only else ""), str(c.max_at_once),
                          f"{c.seconds_present:.1f} s", _ts(c.first_seen)])
        ot = Table(orows, colWidths=[50 * mm, 30 * mm, 30 * mm, 30 * mm], repeatRows=1)
        ot.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                                ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        el += [ot, Spacer(1, 8)]

    el.append(Paragraph("Limitations", h))
    for lim in result.limitations:
        el.append(Paragraph(f"&bull; {escape(lim)}", small))
    el.append(Spacer(1, 6))
    el.append(Paragraph("<i>EchoVision flags potential inconsistencies for human review. It does "
                        "not prove that a video is fake, manipulated, staged or authentic.</i>", small))
    doc.build(el)
    return out_path
