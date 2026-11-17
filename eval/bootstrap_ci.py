"""95% bootstrap confidence intervals for a run_eval.py report.

  python eval/bootstrap_ci.py eval/runs/report_test_tuned.json

Resamples clips with replacement (2000 rounds) and reports the 2.5/97.5
percentiles of macro F1, mismatch F1 and false-positive rate for EchoVision
and the top-label baseline, plus how often EchoVision beats the baseline on
macro F1. On a 30-clip test set these intervals are wide; read them before
reading any single number.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from evlib import summary_metrics


def ci(values):
    v = sorted(x for x in values if x is not None)
    return v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]


def main() -> None:
    rep = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    clips = rep["clips"]
    rng = random.Random(7)
    keys = ("macro_f1", "mismatch_f1", "false_positive_rate")
    out = {k: {"ev": [], "bl": []} for k in keys}
    wins = 0
    rounds = 2000
    for _ in range(rounds):
        s = [rng.choice(clips) for _ in clips]
        y = [c["label"] for c in s]
        ev = summary_metrics(y, [c["pred"] for c in s])
        bl = summary_metrics(y, [c["baseline"] for c in s])
        for k in keys:
            out[k]["ev"].append(ev[k])
            out[k]["bl"].append(bl[k])
        wins += (ev["macro_f1"] or 0) > (bl["macro_f1"] or 0)
    result = {"n_clips": len(clips), "rounds": rounds,
              "ci95": {k: {"echovision": ci(v["ev"]), "baseline": ci(v["bl"])} for k, v in out.items()},
              "p_echovision_macro_f1_better": wins / rounds}
    print(json.dumps(result, indent=2))
    Path(sys.argv[1]).with_suffix(".ci.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
