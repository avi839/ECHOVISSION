"""Grid-search fusion thresholds on the validation split only.

  python eval/tune_thresholds.py --manifest eval/data/manifest.csv --split val

Objective: macro F1 over the three outcomes, with ties broken by a lower
false-positive rate (wrongly flagging a consistent or ambiguous clip is the
costlier error). Writes eval/runs/tuned.json, which run_eval.py --thresholds
then applies to the held-out test split. Never tune on the test split.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np

from evlib import AnalysisOptions, analyse_cached, get_settings, load_manifest, refuse, summary_metrics

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--split", default="val")
    ap.add_argument("--cache", type=Path, default=HERE / "runs" / "cache")
    ap.add_argument("--out", type=Path, default=HERE / "runs" / "tuned.json")
    args = ap.parse_args()
    if args.split == "test":
        raise SystemExit("Refusing to tune on the test split.")

    clips = load_manifest(args.manifest, args.split)
    if len(clips) < 10:
        print(f"WARNING: only {len(clips)} validation clips; tuned thresholds will be unreliable.")
    results = [analyse_cached(c, args.cache) for c in clips]
    y = [c.label for c in clips]
    base = AnalysisOptions.defaults_from(get_settings()).model_dump()

    grid = {
        "mismatch_threshold": np.round(np.arange(0.20, 0.81, 0.05), 2),
        "consistent_support_threshold": np.round(np.arange(0.15, 0.61, 0.05), 2),
        "min_audio_salience": [0.15, 0.20, 0.30],
        "alignment_tolerance_sec": [0.25, 0.5, 1.0],
    }
    best = None
    for vals in itertools.product(*grid.values()):
        o = AnalysisOptions(**{**base, **dict(zip(grid, map(float, vals)))})
        pred = [refuse(r, o)[0] for r in results]
        m = summary_metrics(y, pred)
        key = (m["macro_f1"] or 0.0, -(m["false_positive_rate"] or 0.0))
        if best is None or key > best[0]:
            best = (key, dict(zip(grid, map(float, vals))), m)
    (macro, neg_fpr), params, m = best
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(params, indent=2), encoding="utf-8")
    print(f"Best on '{args.split}' ({len(clips)} clips): macro F1 {macro:.3f}, FPR {-neg_fpr:.3f}")
    print(json.dumps(params, indent=2))
    print(f"Saved to {args.out}. Evaluate on the held-out split with run_eval.py --thresholds.")


if __name__ == "__main__":
    main()
