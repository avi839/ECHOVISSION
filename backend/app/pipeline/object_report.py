"""Object inventory over time: how many of each object, and when the scene changes.

What this measures:
* Per sampled frame, the number of YOLO detections of each class.
* "Scenes": runs of consecutive frames whose (smoothed) object counts stay the
  same. A new scene starts when an object class appears or disappears, or when a
  class count changes.
* Per class over the whole video: the maximum number visible *at the same time*,
  first/last time seen, and how long it was present.

What it does NOT measure: identities. The same person seen in two scenes is not
recognised as the same person (no tracking; frames are sampled every 0.5 s, which
is too sparse for reliable tracking). "Max at once" is therefore a lower bound
on the number of distinct objects, not an exact count of unique individuals.

Smoothing: YOLO often misses an object in a single frame or adds a one-frame
false detection. Each class count is median-filtered over 3 frames, and scenes
shorter than `min_frames` are merged into a neighbour, so one flicker does not
create two extra "scenes".
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from app.pipeline.media import SampledFrame
from app.schemas import Detection, ObjectClassSummary, ObjectReport, ObjectScene

SMOOTH = 3


def frame_counts(dets: list[list[Detection]]) -> list[Counter]:
    return [Counter(d.label for d in ds) for ds in dets]


def smooth_counts(counts: list[Counter], k: int = SMOOTH) -> list[dict[str, int]]:
    labels = sorted({lab for c in counts for lab in c})
    n = len(counts)
    out: list[dict[str, int]] = [dict() for _ in range(n)]
    if n == 0:
        return out
    h = k // 2
    for lab in labels:
        series = np.array([c.get(lab, 0) for c in counts])
        padded = np.pad(series, (h, h), mode="edge")
        med = np.array([int(np.median(padded[i:i + k])) for i in range(n)])
        for i, v in enumerate(med):
            if v > 0:
                out[i][lab] = int(v)
    return out


def _runs(sigs: list[tuple]) -> list[list[int]]:
    runs: list[list[int]] = []
    for i, s in enumerate(sigs):
        if runs and sigs[runs[-1][0]] == s:
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def _merge_short(runs: list[list[int]], min_frames: int) -> list[list[int]]:
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for j, r in enumerate(runs):
            if len(r) < min_frames:
                # merge into the longer neighbour (previous one on ties)
                prev = runs[j - 1] if j > 0 else None
                nxt = runs[j + 1] if j + 1 < len(runs) else None
                tgt = j - 1 if nxt is None or (prev is not None and len(prev) >= len(nxt)) else j + 1
                lo, hi = sorted((j, tgt))
                runs[lo:hi + 1] = [sorted(runs[lo] + runs[hi])]
                changed = True
                break
    return runs


def build_object_report(frames: list[SampledFrame], dets: list[list[Detection]], interval: float,
                        duration: float, min_frames: int = 2) -> ObjectReport:
    if not frames:
        return ObjectReport(scenes=[], classes=[], frames_analysed=0, interval_sec=interval)
    raw = frame_counts(dets)
    smooth = smooth_counts(raw)
    sigs = [tuple(sorted(s.items())) for s in smooth]
    runs = _merge_short(_runs(sigs), min_frames)

    def typical_of(r: list[int]) -> dict[str, int]:
        # Typical count = median of the smoothed counts over the scene's frames.
        out = {}
        for lab in {lab for i in r for lab in smooth[i]}:
            med = int(np.median([smooth[i].get(lab, 0) for i in r]))
            if med > 0:
                out[lab] = med
        return out

    # Merging short runs can leave neighbours with identical typical counts; join them.
    merged: list[list[int]] = []
    for r in runs:
        if merged and typical_of(merged[-1]) == typical_of(r):
            merged[-1] = merged[-1] + r
        else:
            merged.append(r)
    runs = merged

    scenes: list[ObjectScene] = []
    prev_counts: dict[str, int] = {}
    for r in runs:
        typical = typical_of(r)
        peak = {}
        for lab in {lab for i in r for lab in raw[i]}:
            mx = max(raw[i].get(lab, 0) for i in r)
            if mx > 0:
                peak[lab] = mx
        conf = {}
        for lab in typical:
            cs = [d.confidence for i in r for d in dets[i] if d.label == lab]
            conf[lab] = round(float(np.mean(cs)), 3) if cs else 0.0
        appeared = sorted(lab for lab in typical if lab not in prev_counts)
        disappeared = sorted(lab for lab in prev_counts if lab not in typical)
        changed = {lab: [prev_counts[lab], typical[lab]] for lab in typical
                   if lab in prev_counts and prev_counts[lab] != typical[lab]}
        key = max(r, key=lambda i: (sum(smooth[i].values()), -abs(i - r[len(r) // 2])))
        start = max(0.0, frames[r[0]].timestamp - interval / 2)
        end = min(duration, frames[r[-1]].timestamp + interval / 2)
        scenes.append(ObjectScene(
            index=len(scenes), start_time=round(start, 2), end_time=round(end, 2),
            counts=typical, peak_counts=peak, mean_confidence=conf,
            total_objects=int(sum(typical.values())), appeared=appeared,
            disappeared=disappeared, count_changes=changed,
            keyframe=frames[key].path.name, keyframe_time=frames[key].timestamp,
            frames=len(r)))
        prev_counts = typical

    classes = []
    for lab in sorted({lab for c in smooth for lab in c} | {lab for c in raw for lab in c}):
        present = [i for i, s in enumerate(smooth) if s.get(lab, 0) > 0]
        cs = [d.confidence for ds in dets for d in ds if d.label == lab]
        max_raw = max(c.get(lab, 0) for c in raw)
        if not present:
            # only ever seen in single, isolated frames: keep it, but mark as uncertain
            hits = [i for i, c in enumerate(raw) if c.get(lab, 0) > 0]
            classes.append(ObjectClassSummary(
                label=lab, max_at_once=max_raw, typical_max=0,
                first_seen=frames[hits[0]].timestamp, last_seen=frames[hits[-1]].timestamp,
                seconds_present=round(len(hits) * interval, 2), frames_seen=len(hits),
                mean_confidence=round(float(np.mean(cs)), 3), brief_only=True))
            continue
        classes.append(ObjectClassSummary(
            label=lab, max_at_once=max_raw,
            typical_max=max(s.get(lab, 0) for s in smooth),
            first_seen=frames[present[0]].timestamp, last_seen=frames[present[-1]].timestamp,
            seconds_present=round(len(present) * interval, 2), frames_seen=len(present),
            mean_confidence=round(float(np.mean(cs)), 3), brief_only=False))
    classes.sort(key=lambda c: (c.brief_only, -c.seconds_present, -c.max_at_once))
    return ObjectReport(scenes=scenes, classes=classes, frames_analysed=len(frames),
                        interval_sec=interval)
