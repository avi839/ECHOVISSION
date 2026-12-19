"""Draws the architecture and pipeline diagrams used in the project report (PNG)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parents[1] / "screenshots"
INK, PANEL, EDGE, TEXT, MUTED = "#141413", "#222220", "#55554f", "#f7f7f5", "#9d9d95"
YEL, VIO, GRN = "#faff69", "#a78bfa", "#10b981"


def box(ax, x, y, w, h, title, sub="", color=PANEL, edge=EDGE, tcolor=TEXT, fs=10.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=color, ec=edge, lw=1.4))
    ax.text(x + w / 2, y + h / 2 + (0.13 if sub else 0), title, ha="center", va="center",
            color=tcolor, fontsize=fs, fontweight="bold")
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.2, sub, ha="center", va="center", color=MUTED if tcolor == TEXT else tcolor,
                fontsize=8.2)


def arrow(ax, a, b, color=MUTED, text="", style="-|>", ls="-", dy=0.14, side=False):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=13, color=color, lw=1.5, ls=ls))
    if text:
        if side:  # vertical arrow: label to the right
            ax.text(a[0] + 0.1, (a[1] + b[1]) / 2, text, color=MUTED, fontsize=7.8, va="center")
        else:     # horizontal arrow: label centred above (dy>0) or below (dy<0)
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy, text, color=MUTED, fontsize=7.8,
                    ha="center", va="bottom" if dy > 0 else "top")


def architecture():
    fig, ax = plt.subplots(figsize=(13, 8.2), dpi=150)
    fig.patch.set_facecolor(INK); ax.set_facecolor(INK)
    ax.set_xlim(0, 13); ax.set_ylim(0, 8.2); ax.axis("off")
    ax.text(0.2, 7.85, "EchoVision system architecture", color=TEXT, fontsize=15, fontweight="bold")

    box(ax, 0.3, 6.2, 2.9, 1.0, "Browser", "React 19 + Vite  (port 5173)", color=YEL, edge=YEL, tcolor=INK)
    box(ax, 5.0, 6.2, 3.3, 1.0, "FastAPI server", "REST API /api/v1  (port 8000)")
    box(ax, 9.9, 6.2, 2.7, 1.0, "SQLite (WAL)", "jobs · feedback")
    arrow(ax, (3.2, 6.9), (5.0, 6.9), text="upload, poll status")
    arrow(ax, (5.0, 6.5), (3.2, 6.5), text="results, video, frames, PDF", dy=-0.14)
    arrow(ax, (8.3, 6.7), (9.9, 6.7), style="<|-|>", text="read / write")

    box(ax, 5.0, 4.75, 3.3, 0.95, "Job queue thread", "one job at a time")
    arrow(ax, (6.65, 6.2), (6.65, 5.7), text="job_id returned at once (HTTP 202)", side=True)
    box(ax, 9.9, 4.75, 2.7, 0.95, "Translation worker", "NLLB-200 · own process")
    arrow(ax, (8.3, 5.22), (9.9, 5.22), text="translation jobs")

    # worker process
    ax.add_patch(FancyBboxPatch((0.3, 0.3), 12.3, 4.0, boxstyle="round,pad=0.02,rounding_size=0.15",
                                fc="#1c1c1a", ec=YEL, lw=1.6, ls="--"))
    ax.text(0.55, 4.0, "Analysis worker process  (python -m app.worker <job_id>)", color=YEL, fontsize=10.5,
            fontweight="bold")
    arrow(ax, (6.65, 4.75), (6.65, 4.3))
    steps = [
        ("1 Inspect", "FFprobe + decode"), ("2 Audio", "16 kHz mono WAV"), ("3 Frames", "every 0.5 s"),
        ("4 YAMNet", "521 sound classes"), ("5 Whisper", "speech → text"), ("6 YOLO11n", "80 object classes"),
    ]
    for k, (t, s) in enumerate(steps):
        box(ax, 0.6 + k * 2.0, 2.65, 1.8, 0.95, t, s, color=PANEL, edge=VIO if k in (3, 4) else (YEL if k == 5 else EDGE))
        if k:
            arrow(ax, (0.6 + k * 2.0 - 0.2, 3.12), (0.6 + k * 2.0, 3.12))
    steps2 = [("7 Quality", "light · blur · level"), ("8 Align", "1 s windows ±0.5 s"),
              ("9 Fusion engine", "consistent / mismatch / review"), ("10 Outputs", "result.json · PDFs · keyframes")]
    xs = [0.6, 2.6, 4.6, 8.0]
    ws = [1.8, 1.8, 3.2, 4.3]
    for k, ((t, s), x, w) in enumerate(zip(steps2, xs, ws)):
        box(ax, x, 0.8, w, 0.95, t, s, color=YEL if k == 2 else PANEL, edge=YEL if k == 2 else EDGE,
            tcolor=INK if k == 2 else TEXT)
        if k:
            arrow(ax, (xs[k - 1] + ws[k - 1], 1.27), (x, 1.27))
    arrow(ax, (11.5, 2.65), (1.5, 1.75), ls=(0, (3, 3)))
    fig.savefig(OUT / "00_architecture.png", facecolor=INK, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def fusion():
    fig, ax = plt.subplots(figsize=(13, 4.6), dpi=150)
    fig.patch.set_facecolor(INK); ax.set_facecolor(INK)
    ax.set_xlim(0, 13); ax.set_ylim(0, 4.6); ax.axis("off")
    ax.text(0.2, 4.25, "Fusion engine: one decision per 1-second window", color=TEXT, fontsize=14, fontweight="bold")
    box(ax, 0.3, 2.35, 2.6, 1.2, "Sound events", "YAMNet labels + scores", edge=VIO)
    box(ax, 0.3, 0.6, 2.6, 1.2, "Object events", "YOLO labels + confidence", edge=YEL)
    box(ax, 3.7, 1.45, 3.1, 1.25, "Compatibility ontology", "sources · off-screen prior · groundable")
    box(ax, 7.6, 1.45, 2.4, 1.25, "Scores", "M = mismatch\nS = support")
    arrow(ax, (2.9, 2.95), (3.7, 2.3)); arrow(ax, (2.9, 1.2), (3.7, 1.85)); arrow(ax, (6.8, 2.07), (7.6, 2.07))
    outs = [("Consistent", GRN), ("Potential mismatch", "#f43f5e"), ("Insufficient evidence", "#f59e0b")]
    for k, (t, c) in enumerate(outs):
        y = 2.9 - k * 1.05
        box(ax, 10.6, y, 2.2, 0.8, t, color=PANEL, edge=c, tcolor=c, fs=9.5)
        arrow(ax, (10.0, 2.07), (10.6, y + 0.4))
    ax.text(3.7, 0.55, "contradiction k = s · (1 − u) · (1 − p) · g · V        M = 1 − ∏(1 − k)        S = 1 − ∏(1 − s·u)",
            color=YEL, fontsize=9.5, family="monospace")
    fig.savefig(OUT / "00_fusion.png", facecolor=INK, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    architecture()
    fusion()
    print("diagrams saved")
