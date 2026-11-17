import threading
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from app.config import AnalysisOptions, get_settings
from app.pipeline import speech_analyzer as sa
from app.schemas import Transcript, TranscriptSegment
from tests.helpers import audio

MODELS = get_settings().models_dir
TTS_CLIP = Path(__file__).resolve().parents[2] / "eval" / "samples" / "zidane_tts.mp4"


def seg(i, a, b, text):
    return TranscriptSegment(id=i, start=a, end=b, text=text, avg_logprob=-0.3,
                             no_speech_prob=0.1, compression_ratio=1.2, confidence=0.74,
                             low_confidence=False)


def test_speech_regions_gate_pad_and_merge():
    ev = [audio("Speech", 0.9, 1.0, 2.0), audio("Speech", 0.8, 2.5, 3.0, i=1),
          audio("Speech", 0.1, 8.0, 9.0, i=2),          # below gate
          audio("Bark", 0.9, 5.0, 6.0, i=3)]             # not speech
    assert sa.speech_regions(ev, duration=10.0) == [(0.5, 3.5)]
    assert sa.speech_regions([audio("Music", 0.9)], duration=5.0) == []


def test_text_for_interval_uses_overlap():
    tr = Transcript(status="completed", segments=[seg(0, 0.0, 2.0, "hello"), seg(1, 2.0, 4.0, "world")])
    assert sa.text_for_interval(tr, 1.5, 2.5) == "hello world"
    assert sa.text_for_interval(tr, 4.0, 5.0) is None
    assert sa.text_for_interval(None, 0, 1) is None


def test_music_overlap_flag():
    tr = Transcript(status="completed", segments=[seg(0, 0.0, 2.0, "la la")])
    sa.flag_music_overlap(tr, [audio("Music", 0.9, 0.0, 3.0)])
    assert "overlaps_music" in tr.segments[0].flags


def test_transcription_options_are_validated():
    assert AnalysisOptions(transcription_language="TA").transcription_language == "ta"
    with pytest.raises(ValidationError):
        AnalysisOptions(transcription_language="klingon")
    with pytest.raises(ValidationError):
        AnalysisOptions(whisper_model="large")  # too big for 8 GB RAM


needs_whisper = pytest.mark.skipif(not (MODELS / "base.pt").exists(), reason="Whisper base not downloaded")


@needs_whisper
def test_region_past_audio_end_does_not_hang():
    # Regression: Whisper's clip_timestamps loop never ends if a clip ends past the audio.
    model = sa.load_whisper("base", MODELS)
    wav = np.zeros(16000 * 3, np.float32)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault(
        "r", sa.transcribe(model, "base", wav, [(0.0, 3.5)], language="en")), daemon=True)
    t.start()
    t.join(60)
    assert not t.is_alive(), "transcribe hung"
    assert out["r"].status == "completed"


@needs_whisper
@pytest.mark.skipif(not TTS_CLIP.exists(), reason="TTS sample clip not generated")
def test_full_pipeline_transcribes_known_sentence(tmp_path):
    from app.pipeline.runner import analyze_video
    s = get_settings()
    res = analyze_video(TTS_CLIP, tmp_path, s, AnalysisOptions.defaults_from(s))
    tr = res.transcript
    assert tr.status == "completed" and tr.language == "en"
    words = tr.text.lower()
    for w in ("good morning", "bus", "city", "tickets"):
        assert w in words
    assert any(sg.speech_text for sg in res.segments)
