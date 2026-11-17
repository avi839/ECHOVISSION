"""Sound-event analysis: YAMNet scores -> timestamped multi-label audio events."""
from __future__ import annotations

import numpy as np

from app.models.yamnet_torch import PATCH_HOP_SEC, PATCH_WIN_SEC
from app.pipeline.ontology import Ontology
from app.schemas import AudioFrameScores, Event, Modality

SOURCE = "YAMNet (AudioSet, PyTorch port of official weights)"


def patch_interval(i: int, n: int) -> tuple[float, float]:
    """Time span 'owned' by patch i.

    Patches are 0.96 s long with a 0.48 s hop, so they overlap by half. To get a
    non-overlapping tiling we assign each patch its central 0.48 s
    ([start+0.24, start+0.72)); the first patch also owns [0, 0.24).
    """
    start = i * PATCH_HOP_SEC
    lo = 0.0 if i == 0 else start + (PATCH_WIN_SEC - PATCH_HOP_SEC) / 2
    hi = start + (PATCH_WIN_SEC + PATCH_HOP_SEC) / 2
    if i == n - 1:
        hi = start + PATCH_WIN_SEC
    return round(lo, 3), round(hi, 3)


def scores_to_events(scores: np.ndarray, labels: list[str], ontology: Ontology,
                     threshold: float, offset: float = 0.0, max_gap: int = 1,
                     duration: float | None = None) -> list[Event]:
    """Group consecutive above-threshold patches per label into events.

    `max_gap` patches below threshold are bridged so a flickering score does
    not split one sound into many events. `offset` shifts audio time onto the
    video timeline (audio stream start - video stream start).
    """
    n = scores.shape[0]
    events: list[Event] = []
    if n == 0:
        return events
    above = scores >= threshold
    for j in np.where(above.any(axis=0))[0]:
        idx = np.where(above[:, j])[0]
        groups: list[list[int]] = [[int(idx[0])]]
        for k in idx[1:]:
            if k - groups[-1][-1] <= max_gap + 1:
                groups[-1].append(int(k))
            else:
                groups.append([int(k)])
        label = labels[j]
        cat = ontology.category_of(label)
        for g in groups:
            a, b = g[0], g[-1]
            start = patch_interval(a, n)[0] + offset
            end = patch_interval(b, n)[1] + offset
            if duration is not None:
                end = min(end, duration)
            if end <= start or start >= (duration if duration is not None else float("inf")):
                continue
            seg = scores[a:b + 1, j]
            events.append(Event(
                id=f"a{len(events)}",
                modality=Modality.audio,
                label=label,
                category=cat.name,
                start_time=round(max(0.0, start), 3),
                end_time=round(end, 3),
                confidence=round(float(seg.max()), 4),
                mean_confidence=round(float(seg.mean()), 4),
                source=SOURCE,
                details={"class_index": int(j), "patches": [a, b], "category_kind": cat.kind},
            ))
    events.sort(key=lambda e: (e.start_time, -e.confidence))
    for i, e in enumerate(events):
        e.id = f"a{i}"
    return events


def top_k_timeline(scores: np.ndarray, labels: list[str], k: int,
                   offset: float = 0.0) -> list[AudioFrameScores]:
    out = []
    n = scores.shape[0]
    for i in range(n):
        top = np.argsort(-scores[i])[:k]
        start = i * PATCH_HOP_SEC + offset
        out.append(AudioFrameScores(
            start_time=round(max(0.0, start), 3),
            end_time=round(start + PATCH_WIN_SEC, 3),
            labels=[(labels[t], round(float(scores[i, t]), 4)) for t in top],
        ))
    return out


def window_quality(wav: np.ndarray, sr: int, start: float, end: float,
                   offset: float = 0.0) -> tuple[float | None, float | None]:
    """RMS level (dBFS) and clipping ratio of the audio inside [start, end)."""
    a = int(max(0.0, start - offset) * sr)
    b = int(max(0.0, end - offset) * sr)
    seg = wav[a:b]
    if seg.size == 0:
        return None, None
    rms = float(np.sqrt(np.mean(seg.astype(np.float64) ** 2)))
    db = 20 * np.log10(rms + 1e-10)
    clip = float(np.mean(np.abs(seg) >= 0.99))
    return round(db, 2), round(clip, 4)
