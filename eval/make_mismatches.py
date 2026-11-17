"""Create deliberately mismatched clips by swapping audio between matched clips.

  python eval/make_mismatches.py --manifest eval/data/manifest.csv --out-dir eval/data/swapped

For each matched clip, the audio is replaced by the audio of a matched clip
from a *different domain* and a different source group. New rows are
appended to the manifest with label=potential_mismatch, the same split and
source_group as the video donor (so no leakage), and a mismatch interval
covering the whole clip.

Caveat: audio swaps are easier to detect than real-world mismatches such as
subtle dubbing or local edits. Report swapped and naturally collected
mismatches separately.
"""
from __future__ import annotations

import argparse
import csv
import random
import subprocess
from pathlib import Path

from evlib import MANIFEST_FIELDS, load_manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    clips = load_manifest(args.manifest)
    matched = [c for c in clips if c.group == "matched"]
    existing = {c.clip_id for c in clips}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    new_rows = []
    for v in matched:
        donors = [a for a in matched if a.split == v.split and a.domain != v.domain
                  and a.source_group != v.source_group]
        if not donors:
            print(f"skip {v.clip_id}: no donor from another domain in split {v.split}")
            continue
        a = rng.choice(donors)
        cid = f"swap_{v.clip_id}__{a.clip_id}"
        if cid in existing:
            continue
        out = args.out_dir / f"{cid}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(v.path), "-stream_loop", "-1",
                        "-i", str(a.path), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                        "-c:a", "aac", "-shortest", str(out)], check=True)
        dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(out)], capture_output=True, text=True,
                             check=True).stdout.strip()
        new_rows.append({
            "clip_id": cid, "path": str(out.resolve()), "split": v.split, "group": "mismatched",
            "label": "potential_mismatch", "domain": v.domain, "conditions": "audio_swap",
            "source": f"video:{v.clip_id} audio:{a.clip_id}", "source_group": v.source_group,
            "license": "derived; inherits source licences", "mismatch_intervals": f"0-{float(dur):.2f}",
            "notes": "synthetic audio swap",
            "label_basis": "constructed: audio from a clip of another domain",
            "label_verified": "by construction", "query": "",
        })
    # Append using the manifest's own header so extra columns (licence, review
    # status, ...) stay aligned.
    with open(args.manifest, newline="", encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    with open(args.manifest, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore", restval="")
        for r in new_rows:
            w.writerow(r)
    print(f"Added {len(new_rows)} swapped clips to {args.manifest}")


if __name__ == "__main__":
    main()
