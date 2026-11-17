"""Fusion engine behaviour on the blueprint's reference scenarios (section 6.2).

These check the *designed* behaviour of the rules with default thresholds.
They are not accuracy measurements.
"""
from app.config import AnalysisOptions
from app.pipeline.alignment import AlignedWindow
from app.pipeline.fusion import decide_window, merge_segments, overall_outcome
from app.pipeline.ontology import load_ontology
from app.schemas import Outcome, QualityFlags
from tests.helpers import audio, visual

ONTO = load_ontology()
OPTS = AnalysisOptions()


def decide(audio_events, visual_events, quality=None, has_audio=True):
    w = AlignedWindow(index=0, start=0.0, end=1.0, audio=audio_events, visual=visual_events)
    return decide_window(w, ONTO, OPTS, quality or QualityFlags(), has_audio)


def test_dog_and_barking_is_consistent():
    d = decide([audio("Bark", 0.85), audio("Dog", 0.9, i=1), audio("Animal", 0.9, i=2)],
               [visual("dog", 0.9)])
    assert d.outcome == Outcome.consistent
    assert d.support >= OPTS.consistent_support_threshold


def test_person_and_car_horn_on_street_is_not_flagged():
    # Person walking + traffic horn: horn may be off-screen; street context visible.
    d = decide([audio("Vehicle horn, car horn, honking", 0.8)],
               [visual("person", 0.9), visual("traffic light", 0.7, i=1)])
    assert d.outcome != Outcome.potential_mismatch


def test_person_only_and_car_horn_needs_review_or_flag_with_offscreen_reason():
    # Clapping person + car horn: may be a mismatch, but the horn could be off-screen.
    d = decide([audio("Vehicle horn, car horn, honking", 0.9)], [visual("person", 0.95)])
    assert d.outcome in (Outcome.potential_mismatch, Outcome.insufficient_evidence)
    if d.outcome == Outcome.potential_mismatch:
        assert "possible_off_screen_source" in d.reasons


def test_strong_contradiction_is_flagged():
    d = decide([audio("Meow", 0.9), audio("Cat", 0.95, i=1)],
               [visual("car", 0.9), visual("truck", 0.8, i=1)])
    assert d.outcome == Outcome.potential_mismatch
    assert d.mismatch >= OPTS.mismatch_threshold


def test_unknown_audio_and_unknown_visual_is_insufficient():
    d = decide([audio("Whoosh, swoosh, swish", 0.6)], [])
    assert d.outcome == Outcome.insufficient_evidence
    assert "no_visual_detections" in d.reasons


def test_non_groundable_sound_never_contradicts():
    d = decide([audio("Gunshot, gunfire", 0.95)], [visual("person", 0.95)])
    assert d.outcome == Outcome.insufficient_evidence
    assert d.mismatch == 0.0
    assert "audio_not_visually_groundable" in d.reasons


def test_music_soundtrack_is_not_flagged():
    d = decide([audio("Music", 0.95), audio("Pop music", 0.7, i=1)], [visual("dog", 0.9)])
    assert d.outcome != Outcome.potential_mismatch


def test_silence_and_ambient_are_insufficient():
    d = decide([audio("Silence", 0.99)], [visual("person", 0.9)])
    assert d.outcome == Outcome.insufficient_evidence
    d = decide([audio("Inside, small room", 0.6)], [visual("person", 0.9)])
    assert "only_ambient_or_unknown_audio" in d.reasons


def test_no_audio_stream():
    d = decide([], [visual("person", 0.9)], has_audio=False)
    assert d.outcome == Outcome.insufficient_evidence
    assert d.reasons == ["no_audio_stream"]


def test_conflicting_evidence_abstains():
    # Speech from a visible person, plus a strong cat sound with no cat visible.
    d = decide([audio("Speech", 0.95), audio("Meow", 0.9, i=1), audio("Cat", 0.92, i=2)],
               [visual("person", 0.95)])
    assert d.outcome == Outcome.insufficient_evidence
    assert "conflicting_evidence" in d.reasons


def test_visible_tv_raises_offscreen_prior():
    no_tv = decide([audio("Bark", 0.8)], [visual("person", 0.9)])
    with_tv = decide([audio("Bark", 0.8)], [visual("person", 0.9), visual("tv", 0.9, i=1)])
    assert with_tv.mismatch < no_tv.mismatch
    assert "media_device_visible" in with_tv.reasons


def test_quality_issues_reduce_scores():
    clean = decide([audio("Meow", 0.9)], [visual("car", 0.9)])
    noisy = decide([audio("Meow", 0.9)], [visual("car", 0.9)],
                   QualityFlags(issues=["low_light", "audio_clipping"]))
    assert noisy.mismatch < clean.mismatch
    assert "low_light" in noisy.reasons


def test_generic_parent_label_is_explained_by_specific_child():
    # 'Animal' fires with 'Bird'; the bird is plausibly off-screen, so the
    # generic label must not create its own stronger contradiction.
    d = decide([audio("Bird", 0.6), audio("Animal", 0.6, i=1)], [visual("person", 0.9)])
    assert all(a.label != "Animal" for a in d.assessments)
    assert d.outcome != Outcome.potential_mismatch


def test_low_salience_audio_is_ignored():
    d = decide([audio("Meow", 0.1)], [visual("car", 0.9)])
    assert d.outcome == Outcome.insufficient_evidence
    assert d.mismatch == 0.0


def test_segment_quality_issue_needs_half_of_windows():
    ds = [decide([audio("Bark", 0.9)], [visual("dog", 0.9)]) for _ in range(3)]
    ds.append(decide([audio("Bark", 0.9)], [visual("dog", 0.9)], QualityFlags(issues=["low_audio_level"])))
    for i, d in enumerate(ds):
        d.window.index, d.window.start, d.window.end = i, float(i), float(i + 1)
    segs, _ = merge_segments(ds)
    assert len(segs) == 1
    assert "low_audio_level" not in segs[0].uncertainty_reasons
    assert segs[0].quality.issues == []


def test_merge_segments_and_overall():
    ds = [decide([audio("Bark", 0.9)], [visual("dog", 0.9)]) for _ in range(3)]
    ds.append(decide([audio("Meow", 0.9)], [visual("car", 0.9)]))
    for i, d in enumerate(ds):
        d.window.index, d.window.start, d.window.end = i, float(i), float(i + 1)
    segs, keys = merge_segments(ds)
    assert [s.outcome for s in segs] == [Outcome.consistent, Outcome.potential_mismatch]
    assert (segs[0].start_time, segs[0].end_time) == (0.0, 3.0)
    assert len(keys) == 2
    oc, _ = overall_outcome(ds)
    assert oc == Outcome.potential_mismatch
