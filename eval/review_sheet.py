"""Contact sheets for reviewing weak labels: 4 frames per clip plus its label.

  python eval/review_sheet.py --manifest eval/data/manifest.csv --out eval/data/review

The sheets only check the *picture* (is the claimed source visible?). Audio
still has to be checked by listening; this tool cannot do that.
"""
from __future__ import annotations

import argparse
import csv
import subprocess
from pathlib import Path

import cv2
import numpy as np

PER_SHEET = 6
W, H = 240, 135


def frames(path: Path, n: int = 4) -> list[np.ndarray]:
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                "csv=p=0", str(path)], capture_output=True, text=True).stdout or 0)
    out = []
    for k in range(n):
        t = dur * (k + 0.5) / n
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        img = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR) if r.stdout else None
        out.append(cv2.resize(img, (W, H)) if img is not None else np.zeros((H, W, 3), np.uint8))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.manifest, encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["group"] != "mismatched"]
    for s in range(0, len(rows), PER_SHEET):
        tiles = []
        for i, r in enumerate(rows[s:s + PER_SHEET], start=s):
            strip = np.hstack(frames(args.manifest.parent / r["path"]))
            bar = np.full((26, strip.shape[1], 3), 30, np.uint8)
            cv2.putText(bar, f"#{i} {r['clip_id'][:48]} | {r['label']} | {r['query']}", (6, 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (105, 255, 250), 1, cv2.LINE_AA)
            tiles.append(np.vstack([bar, strip]))
        sheet = np.vstack(tiles)
        p = args.out / f"sheet_{s // PER_SHEET:02d}.jpg"
        cv2.imwrite(str(p), sheet, [cv2.IMWRITE_JPEG_QUALITY, 80])
        print(p)


if __name__ == "__main__":
    main()
