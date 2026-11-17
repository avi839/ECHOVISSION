"""Visual analysis: YOLO detections on sampled frames -> per-class visual events.

YOLO detects *objects*, not actions. A visible 'person' does not tell us the
person is clapping or talking; the fusion engine treats object presence only
as a plausible sound source.
"""
from __future__ import annotations

import zlib
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from app.pipeline.media import SampledFrame
from app.pipeline.ontology import Ontology
from app.schemas import BBox, Detection, Event, Modality

PALETTE = [(56, 56, 255), (151, 157, 255), (31, 112, 255), (29, 178, 255), (49, 210, 207),
           (10, 249, 72), (23, 204, 146), (134, 219, 61), (211, 188, 0), (209, 99, 106)]


def detect_frames(model, frames: list[SampledFrame], conf: float, imgsz: int,
                  device: str, progress_cb=None) -> list[list[Detection]]:
    """Run YOLO frame-by-frame (sequential, small batches) to bound memory."""
    results: list[list[Detection]] = []
    names = model.names
    batch = 8
    for i in range(0, len(frames), batch):
        chunk = frames[i:i + batch]
        preds = model.predict([str(f.path) for f in chunk], conf=conf, imgsz=imgsz,
                              device=device, verbose=False)
        for f, p in zip(chunk, preds):
            dets: list[Detection] = []
            if p.boxes is not None and len(p.boxes):
                xyxyn = p.boxes.xyxyn.cpu().numpy()
                cls = p.boxes.cls.cpu().numpy().astype(int)
                cf = p.boxes.conf.cpu().numpy()
                for b, c, s in zip(xyxyn, cls, cf):
                    dets.append(Detection(
                        label=str(names[int(c)]), confidence=round(float(s), 4),
                        bbox=BBox(x1=float(b[0]), y1=float(b[1]), x2=float(b[2]), y2=float(b[3])),
                        timestamp=f.timestamp, frame_index=f.index))
            results.append(dets)
        if progress_cb:
            progress_cb(min(1.0, (i + len(chunk)) / len(frames)))
    return results


def detections_to_events(frames: list[SampledFrame], dets: list[list[Detection]],
                         interval: float, ontology: Ontology, source: str,
                         max_gap_frames: int = 1) -> list[Event]:
    """Merge per-frame detections of the same class into presence intervals.

    An event spans from half an interval before its first frame to half an
    interval after its last frame. Up to `max_gap_frames` missed frames are
    bridged (YOLO commonly misses an object for a single frame).
    """
    per_class: dict[str, list[tuple[int, float, int, float]]] = defaultdict(list)
    for f, ds in zip(frames, dets):
        by_label: dict[str, list[Detection]] = defaultdict(list)
        for d in ds:
            by_label[d.label].append(d)
        for label, items in by_label.items():
            best = max(items, key=lambda d: d.confidence)
            area = (best.bbox.x2 - best.bbox.x1) * (best.bbox.y2 - best.bbox.y1)
            per_class[label].append((f.index, best.confidence, len(items), area))

    ts = {f.index: f.timestamp for f in frames}
    events: list[Event] = []
    for label, rows in per_class.items():
        rows.sort()
        groups = [[rows[0]]]
        for r in rows[1:]:
            if r[0] - groups[-1][-1][0] <= max_gap_frames + 1:
                groups[-1].append(r)
            else:
                groups.append([r])
        for g in groups:
            confs = np.array([r[1] for r in g])
            start = max(0.0, ts[g[0][0]] - interval / 2)
            end = ts[g[-1][0]] + interval / 2
            events.append(Event(
                id="", modality=Modality.visual, label=label,
                category=ontology.visual_category(label),
                start_time=round(start, 3), end_time=round(end, 3),
                confidence=round(float(confs.max()), 4),
                mean_confidence=round(float(confs.mean()), 4),
                source=source,
                details={"frames": [r[0] for r in g], "max_count": int(max(r[2] for r in g)),
                         "max_area": round(float(max(r[3] for r in g)), 4),
                         "frame_hits": len(g)},
            ))
    events.sort(key=lambda e: (e.start_time, -e.confidence))
    for i, e in enumerate(events):
        e.id = f"v{i}"
    return events


def frame_quality(path: Path) -> tuple[float, float]:
    """Mean brightness (0-255) and sharpness (variance of Laplacian)."""
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0.0, 0.0
    return float(img.mean()), float(cv2.Laplacian(img, cv2.CV_64F).var())


def annotate_frame(src: Path, dst: Path, dets: list[Detection]) -> None:
    img = cv2.imread(str(src))
    if img is None:
        return
    h, w = img.shape[:2]
    for d in dets:
        color = PALETTE[zlib.crc32(d.label.encode()) % len(PALETTE)]
        x1, y1 = int(d.bbox.x1 * w), int(d.bbox.y1 * h)
        x2, y2 = int(d.bbox.x2 * w), int(d.bbox.y2 * h)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        txt = f"{d.label} {d.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(img, (x1, max(0, y1 - th - 6)), (x1 + tw + 4, y1), color, -1)
        cv2.putText(img, txt, (x1 + 2, max(th, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dst), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
