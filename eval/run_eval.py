"""Evaluate EchoVision on a labelled manifest.

  python eval/run_eval.py --manifest eval/data/manifest.csv --split test
  python eval/run_eval.py --manifest eval/data/manifest.csv --split test --thresholds eval/runs/tuned.json

Reports (clip level): accuracy, macro F1, confusion matrix, mismatch
precision/recall/F1, false-positive rate, the same for the top-label baseline,
temporal IoU on clips with annotated mismatch intervals, per-domain and
per-condition breakdowns, a reliability table for the mismatch score, and
processing time / peak RAM. Use the backend venv's Python.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from evlib import (MISMATCH, AnalysisOptions, check_leakage, get_settings, interval_iou,
                   load_manifest, analyse_cached, refuse, summary_metrics)

HERE = Path(__file__).resolve().parent


def fmt(v) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--split", default="test")
    ap.add_argument("--cache", type=Path, default=HERE / "runs" / "cache")
    ap.add_argument("--thresholds", type=Path, help="JSON with tuned fusion options")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--force", action="store_true", help="re-run inference even if cached")
    args = ap.parse_args()

    all_clips = load_manifest(args.manifest)
    leaks = check_leakage(all_clips)
    if leaks:
        print(f"WARNING: source groups appear in more than one split (leakage): {leaks[:10]}")
    clips = [c for c in all_clips if c.split == args.split]
    if not clips:
        raise SystemExit(f"No clips with split={args.split}")

    s = get_settings()
    opts = AnalysisOptions.defaults_from(s)
    if args.thresholds:
        opts = AnalysisOptions(**{**opts.model_dump(), **json.loads(args.thresholds.read_text())})

    rows = []
    for i, c in enumerate(clips, 1):
        print(f"[{i}/{len(clips)}] {c.clip_id}", flush=True)
        res = analyse_cached(c, args.cache, force=args.force)
        pred, decisions = refuse(res, opts)
        flagged = [(d.window.start, d.window.end) for d in decisions
                   if d.outcome.value == MISMATCH]
        rows.append({
            "clip_id": c.clip_id, "label": c.label, "pred": pred,
            "baseline": res.summary["baseline_top_label_outcome"],
            "domain": c.domain, "conditions": c.conditions, "group": c.group,
            "max_mismatch": max((d.mismatch for d in decisions), default=0.0),
            "iou": interval_iou(flagged, c.mismatch_intervals),
            "sec": res.processing["total_sec"], "rss": res.processing["peak_rss_mb"],
            "duration": res.media.duration,
        })

    y = [r["label"] for r in rows]
    report = {
        "manifest": str(args.manifest), "split": args.split, "options": opts.model_dump(),
        "leakage_groups": leaks,
        "echovision": summary_metrics(y, [r["pred"] for r in rows]),
        "baseline_top_label": summary_metrics(y, [r["baseline"] for r in rows]),
    }
    by_dom, by_cond = defaultdict(list), defaultdict(list)
    for r in rows:
        by_dom[r["domain"]].append(r)
        for cnd in r["conditions"] or ["none"]:
            by_cond[cnd].append(r)
    report["by_domain"] = {k: summary_metrics([r["label"] for r in v], [r["pred"] for r in v])
                           for k, v in by_dom.items()}
    report["by_condition"] = {k: summary_metrics([r["label"] for r in v], [r["pred"] for r in v])
                              for k, v in by_cond.items()}
    ious = [r["iou"] for r in rows if r["iou"] is not None]
    report["temporal_iou_mean"] = statistics.mean(ious) if ious else None
    report["temporal_iou_clips"] = len(ious)
    # Reliability: does a higher max mismatch score mean the clip really is a mismatch?
    bins = defaultdict(lambda: [0, 0])
    for r in rows:
        b = min(4, int(r["max_mismatch"] * 5))
        bins[b][0] += 1
        bins[b][1] += r["label"] == MISMATCH
    report["mismatch_score_reliability"] = [
        {"bin": f"{b / 5:.1f}-{(b + 1) / 5:.1f}", "clips": n, "true_mismatch_rate": k / n}
        for b, (n, k) in sorted(bins.items())]
    report["performance"] = {
        "mean_sec_per_clip": statistics.mean(r["sec"] for r in rows),
        "mean_realtime_factor": statistics.mean(r["sec"] / max(r["duration"], 1e-6) for r in rows),
        "max_peak_rss_mb": max(r["rss"] for r in rows),
        "note": "Peak RSS is measured inside the analysis process only.",
    }
    report["clips"] = rows

    out = args.out or HERE / "runs" / f"report_{args.split}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    ev, bl = report["echovision"], report["baseline_top_label"]
    print(f"\nSplit '{args.split}': {ev['n']} clips")
    print(f"{'metric':22s} {'EchoVision':>11s} {'baseline':>9s}")
    for k in ("accuracy", "macro_f1", "mismatch_precision", "mismatch_recall", "mismatch_f1",
              "false_positive_rate"):
        print(f"{k:22s} {fmt(ev[k]):>11s} {fmt(bl[k]):>9s}")
    print("Confusion (rows = truth, cols = prediction):")
    for t, row in ev["confusion"].items():
        print(f"  {t:22s} " + " ".join(f"{row[p]:4d}" for p in row))
    print(f"Temporal IoU: {fmt(report['temporal_iou_mean'])} over {len(ious)} clips")
    print(f"Performance: {report['performance']}")
    print(f"Full report: {out}")


if __name__ == "__main__":
    main()
