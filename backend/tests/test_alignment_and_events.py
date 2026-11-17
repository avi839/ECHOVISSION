import numpy as np

from app.pipeline.alignment import align, build_windows
from app.pipeline.audio_analyzer import patch_interval, scores_to_events
from app.pipeline.media import SampledFrame
from app.pipeline.ontology import load_ontology
from app.pipeline.visual_analyzer import detections_to_events
from app.schemas import BBox, Detection
from tests.helpers import audio, visual

ONTO = load_ontology()


def test_build_windows_covers_duration_and_merges_tiny_tail():
    w = build_windows(3.1, 1.0)
    assert w[0] == (0.0, 1.0)
    assert w[-1][1] == 3.1
    assert len(w) == 3  # 0.1 s tail merged into the last window


def test_alignment_uses_tolerance_for_visual_only():
    a = audio("Bark", 0.9, start=2.1, end=2.9)
    v_near = visual("dog", 0.9, start=3.2, end=3.4)
    v_far = visual("cat", 0.9, start=4.0, end=4.5, i=1)
    ws = align([a], [v_near, v_far], [(0, 3.3)], duration=5.0, window=1.0, tolerance=0.5)
    w2 = ws[2]
    assert [e.label for e in w2.audio] == ["Bark"]
    assert [e.label for e in w2.visual] == ["dog"]  # 3.2 is within 3.0 + 0.5
    assert w2.frame_indices == [0]


def test_patch_intervals_tile_without_overlap():
    n = 5
    spans = [patch_interval(i, n) for i in range(n)]
    assert spans[0][0] == 0.0
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        assert abs(a1 - b0) < 1e-6
    assert spans[-1][1] == round(4 * 0.48 + 0.96, 3)


def test_scores_to_events_groups_and_bridges_gaps():
    labels = ONTO.yamnet_labels
    j = labels.index("Bark")
    s = np.zeros((8, len(labels)), np.float32)
    s[[1, 2, 4], j] = [0.6, 0.8, 0.5]  # one-patch gap at 3 is bridged
    s[7, j] = 0.7  # separate event
    ev = [e for e in scores_to_events(s, labels, ONTO, threshold=0.3) if e.label == "Bark"]
    assert len(ev) == 2
    assert ev[0].confidence == 0.8 and ev[0].category == "dog"
    assert ev[0].start_time < ev[1].start_time


def test_detections_to_events_merges_frames_per_class():
    frames = [SampledFrame(index=i, timestamp=i * 0.5, path=None) for i in range(6)]
    box = BBox(x1=0.1, y1=0.1, x2=0.5, y2=0.5)

    def det(label, c, k):
        return Detection(label=label, confidence=c, bbox=box, timestamp=k * 0.5, frame_index=k)
    dets = [[det("dog", 0.8, 0)], [det("dog", 0.9, 1)], [], [det("dog", 0.7, 3)], [], []]
    ev = detections_to_events(frames, dets, 0.5, ONTO, source="t")
    assert len(ev) == 1  # one missed frame bridged
    assert ev[0].start_time == 0.0 and ev[0].end_time == 1.75
    assert ev[0].confidence == 0.9 and ev[0].details["frame_hits"] == 3
