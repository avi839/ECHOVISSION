from pathlib import Path

from app.pipeline.media import SampledFrame
from app.pipeline.object_report import build_object_report, smooth_counts
from app.schemas import BBox, Detection

BOX = BBox(x1=0, y1=0, x2=0.1, y2=0.1)


def make(spec: list[dict[str, int]], interval: float = 0.5):
    frames = [SampledFrame(index=i, timestamp=i * interval, path=Path(f"f_{i + 1:06d}.jpg"))
              for i in range(len(spec))]
    dets = [[Detection(label=lab, confidence=0.8, bbox=BOX, timestamp=i * interval, frame_index=i)
             for lab, n in s.items() for _ in range(n)] for i, s in enumerate(spec)]
    return frames, dets


def test_scenes_split_on_new_objects_and_count_changes():
    spec = [{"person": 2}] * 4 + [{"person": 2, "dog": 1}] * 4 + [{"person": 4, "dog": 1}] * 4
    frames, dets = make(spec)
    rep = build_object_report(frames, dets, 0.5, duration=6.0)
    assert [s.counts for s in rep.scenes] == [
        {"person": 2}, {"person": 2, "dog": 1}, {"person": 4, "dog": 1}]
    assert rep.scenes[1].appeared == ["dog"]
    assert rep.scenes[2].count_changes == {"person": [2, 4]}
    assert rep.scenes[0].start_time == 0.0 and rep.scenes[-1].end_time == 5.75
    person = next(c for c in rep.classes if c.label == "person")
    assert person.max_at_once == 4 and person.first_seen == 0.0


def test_single_frame_flicker_does_not_create_scenes():
    # person missed in one frame, and a one-frame false 'cat'
    spec = [{"person": 1}] * 3 + [{}] + [{"person": 1}] * 3 + [{"person": 1, "cat": 1}] + [{"person": 1}] * 3
    frames, dets = make(spec)
    rep = build_object_report(frames, dets, 0.5, duration=5.5)
    assert len(rep.scenes) == 1
    assert rep.scenes[0].counts == {"person": 1}
    assert rep.scenes[0].peak_counts["cat"] == 1           # still visible as a peak
    cat = next(c for c in rep.classes if c.label == "cat")
    assert cat.brief_only is True


def test_disappeared_objects_are_reported():
    spec = [{"car": 3}] * 4 + [{"person": 1}] * 4
    frames, dets = make(spec)
    rep = build_object_report(frames, dets, 0.5, duration=4.0)
    assert rep.scenes[1].disappeared == ["car"] and rep.scenes[1].appeared == ["person"]


def test_smooth_counts_median():
    from collections import Counter
    s = smooth_counts([Counter(a=1), Counter(a=3), Counter(a=1)])
    assert [x.get("a") for x in s] == [1, 1, 1]


def test_empty_video():
    rep = build_object_report([], [], 0.5, duration=0.0)
    assert rep.scenes == [] and rep.classes == []


def test_adjacent_scenes_never_have_identical_counts():
    # alternating short runs that the merge step folds back to the same counts
    spec = ([{"person": 3}] * 4 + [{"person": 4}] + [{"person": 3}] * 2 + [{"person": 2}]
            + [{"person": 3}] * 5 + [{"person": 5}] * 3)
    frames, dets = make(spec)
    rep = build_object_report(frames, dets, 0.5, duration=8.0)
    for a, b in zip(rep.scenes, rep.scenes[1:]):
        assert a.counts != b.counts
    assert sum(s.frames for s in rep.scenes) == len(spec)
