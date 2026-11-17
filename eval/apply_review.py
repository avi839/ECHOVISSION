"""Apply review decisions to the manifest.

  python eval/apply_review.py --manifest eval/data/manifest.csv --decisions eval/data/review_decisions.csv

Rows listed with decision=exclude get exclude_reason set (evlib skips them).
Every other collected (non-swapped) row that is not excluded is marked
label_verified=visual_only: a reviewer checked the picture on the contact
sheets, but nobody listened to the audio. Keeping this separate from "yes"
stops weak labels from being reported as fully verified ground truth.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--decisions", type=Path, required=True)
    ap.add_argument("--reviewed-upto", type=int, default=None,
                    help="only mark the first N collected rows as visually reviewed")
    args = ap.parse_args()
    with open(args.decisions, encoding="utf-8") as fh:
        dec = {r["clip_id"]: r for r in csv.DictReader(fh)}
    with open(args.manifest, encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    for col in ("label_verified", "exclude_reason"):
        if col not in fields:
            fields.append(col)
    n_ex = n_vis = 0
    collected = [r for r in rows if r.get("group") != "mismatched"]
    reviewed = collected if args.reviewed_upto is None else collected[:args.reviewed_upto]
    reviewed_ids = {r["clip_id"] for r in reviewed}
    for r in rows:
        d = dec.get(r["clip_id"])
        if d and d["decision"] == "exclude":
            r["exclude_reason"] = d["reason"]
            n_ex += 1
        elif r["clip_id"] in reviewed_ids and r.get("label_verified") in ("", "no", None):
            r["label_verified"] = "visual_only"
            n_vis += 1
    with open(args.manifest, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(rows)
    print(f"excluded {n_ex}, marked visual_only {n_vis}, total rows {len(rows)}")


if __name__ == "__main__":
    main()
