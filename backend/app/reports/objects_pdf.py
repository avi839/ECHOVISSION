"""Separate PDF: object inventory over time (counts, appearances, keyframes)."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.reports.pdf_report import _ts
from app.schemas import AnalysisResult

GREEN = colors.HexColor("#15803d")
RED = colors.HexColor("#b91c1c")
AMBER = colors.HexColor("#a16207")


def _counts(d: dict[str, int]) -> str:
    return ", ".join(f"{n} {lab}" for lab, n in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))) or "none"


def build_objects_pdf(result: AnalysisResult, out_path: Path, frames_dir: Path,
                      original_filename: str, max_scenes: int = 60) -> Path:
    rep = result.object_report
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8.5, leading=11)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=13)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title="EchoVision object report")
    el = [Paragraph("EchoVision: object report", styles["Title"]),
          Paragraph(escape(f"{original_filename} | {result.media.duration:.1f} s | "
                           f"{rep.frames_analysed if rep else 0} frames sampled every "
                           f"{rep.interval_sec if rep else '?'} s | {result.models['visual']}"), small),
          Spacer(1, 6)]
    if rep is None or not rep.classes:
        el.append(Paragraph("No supported objects were detected in this video.", body))
        doc.build(el)
        return out_path

    el.append(Paragraph(escape(rep.note), small))
    el.append(Spacer(1, 8))
    el.append(Paragraph("Objects in the whole video", styles["Heading2"]))
    rows = [["Object", "Max at once", "Present", "First seen", "Last seen", "Avg conf."]]
    for c in rep.classes:
        rows.append([c.label + (" *" if c.brief_only else ""), str(c.max_at_once),
                     f"{c.seconds_present:.1f} s", _ts(c.first_seen), _ts(c.last_seen),
                     f"{c.mean_confidence:.2f}"])
    t = Table(rows, colWidths=[42 * mm, 24 * mm, 24 * mm, 28 * mm, 28 * mm, 22 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                           ("FONTSIZE", (0, 0), (-1, -1), 8.5)]))
    el += [t, Paragraph("* seen only in isolated single frames; possibly a false detection.", small),
           Spacer(1, 10)]

    el.append(Paragraph(f"Intervals ({len(rep.scenes)}): a new interval starts when an object "
                        "appears, disappears or its count changes", styles["Heading2"]))
    rows = [["Interval", "Keyframe", "Objects"]]
    for sc in rep.scenes[:max_scenes]:
        lines = [f"<b>{sc.total_objects} objects:</b> {escape(_counts(sc.counts))}"]
        if sc.appeared:
            lines.append(f'<font color="{GREEN.hexval()}">+ new: {escape(", ".join(sc.appeared))}</font>')
        if sc.disappeared:
            lines.append(f'<font color="{RED.hexval()}">- gone: {escape(", ".join(sc.disappeared))}</font>')
        if sc.count_changes:
            ch = ", ".join(f"{lab} {a} to {b}" for lab, (a, b) in sc.count_changes.items())
            lines.append(f'<font color="{AMBER.hexval()}">count changed: {escape(ch)}</font>')
        extra = {k: v for k, v in sc.peak_counts.items() if v > sc.counts.get(k, 0)}
        if extra:
            lines.append(f"peak in one frame: {escape(_counts(extra))}")
        img = frames_dir / sc.keyframe
        cell = Image(str(img), width=55 * mm, height=31 * mm, kind="proportional") if img.exists() else ""
        rows.append([Paragraph(f"<b>{_ts(sc.start_time)}<br/>to {_ts(sc.end_time)}</b><br/>"
                               f"keyframe {_ts(sc.keyframe_time)}", small), cell,
                     Paragraph("<br/>".join(lines), small)])
    t = Table(rows, colWidths=[28 * mm, 60 * mm, 94 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, 0), 8.5)]))
    el.append(t)
    if len(rep.scenes) > max_scenes:
        el.append(Paragraph(f"{len(rep.scenes) - max_scenes} more intervals are in the JSON export.", small))
    doc.build(el)
    return out_path
