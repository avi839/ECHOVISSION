"""Temporal alignment of audio and visual events into analysis windows.

Timeline: t=0 is the earliest stream start (FFmpeg convention). Audio is
extracted with leading padding so sample index == timeline time, and frame
timestamps include the video start offset, so both modalities share one clock.

An audio event is assigned to a window if it overlaps the window. A visual
event is assigned if it overlaps the window widened by `tolerance` on each
side. The tolerance absorbs frame-sampling granularity, YAMNet's 0.96 s
receptive field and small A/V sync offsets.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas import Event


@dataclass
class AlignedWindow:
    index: int
    start: float
    end: float
    audio: list[Event] = field(default_factory=list)
    visual: list[Event] = field(default_factory=list)
    frame_indices: list[int] = field(default_factory=list)


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def build_windows(duration: float, window: float) -> list[tuple[float, float]]:
    out = []
    t = 0.0
    while t < duration - 1e-6:
        end = min(duration, t + window)
        if end - t >= min(0.25, window / 2) or not out:
            out.append((round(t, 3), round(end, 3)))
        else:  # merge a tiny tail into the previous window
            out[-1] = (out[-1][0], round(end, 3))
        t += window
    return out


def align(audio_events: list[Event], visual_events: list[Event],
          frame_times: list[tuple[int, float]], duration: float, window: float,
          tolerance: float) -> list[AlignedWindow]:
    windows = []
    for i, (s, e) in enumerate(build_windows(duration, window)):
        w = AlignedWindow(index=i, start=s, end=e)
        w.audio = [a for a in audio_events if overlap(s, e, a.start_time, a.end_time) > 0]
        lo, hi = s - tolerance, e + tolerance
        w.visual = [v for v in visual_events
                    if overlap(lo, hi, v.start_time, v.end_time) > 0
                    or (v.start_time == v.end_time and lo <= v.start_time <= hi)]
        w.frame_indices = [idx for idx, t in frame_times if lo <= t <= hi]
        windows.append(w)
    return windows
