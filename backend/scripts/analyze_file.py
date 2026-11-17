"""Run the full pipeline on one local video without the API.

Usage (from backend/):  .venv\\Scripts\\python -m scripts.analyze_file <video> [out_dir]
"""
from __future__ import annotations

import sys
from pathlib import Path

from app.config import AnalysisOptions, get_settings
from app.pipeline.runner import analyze_video


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    video = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("storage/cli") / video.stem
    s = get_settings()
    res = analyze_video(video, out, s, AnalysisOptions.defaults_from(s), job_id=video.stem,
                        progress=lambda st, p: print(f"  [{p:4.0%}] {st}", flush=True))
    (out / "result.json").write_text(res.model_dump_json(indent=2), encoding="utf-8")
    print(f"\nOverall: {res.overall_outcome.value}: {res.overall_explanation}")
    for sg in res.segments:
        print(f"  {sg.start_time:6.2f}-{sg.end_time:6.2f}  {sg.outcome.value:22s} "
              f"M={sg.mismatch_score:.2f} S={sg.support_score:.2f}  {sg.explanation}")
    print(f"Top audio: {res.summary['top_audio_labels'][:4]}")
    print(f"Top visual: {res.summary['top_visual_labels'][:4]}")
    print(f"Processing: {res.processing}")


if __name__ == "__main__":
    main()
