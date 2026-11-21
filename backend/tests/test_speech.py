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


def test_script_share_detects_wrong_script():
    assert sa.script_share("मैं पेमेंट कर दूंगा", "hi") == 1.0
    assert sa.script_share("وہ اس دلکی حقدہ نہیں ہے", "hi") == 0.0
    assert sa.script_share("मैं payment कर दूंगा", "hi") > 0.6  # code-mixed English is fine
    assert sa.script_share("hello world", "en") == 1.0
    assert sa.script_share("123 ...", "hi") is None


def test_resolve_hindustani():
    assert sa.resolve_hindustani("ur", "devanagari") == "hi"
    assert sa.resolve_hindustani("hi", "urdu") == "ur"
    assert sa.resolve_hindustani("ta", "devanagari") == "ta"


def test_chunk_regions_cuts_long_speech_at_quiet_points():
    wav = (np.random.default_rng(0).normal(0, 0.3, 16000 * 25)).astype(np.float32)
    wav[int(8.5 * 16000):int(8.7 * 16000)] = 0.0  # a pause inside the search window
    chunks = sa.chunk_regions(wav, [(0.0, 25.0)])
    assert all(b - a <= 10.0 + 1e-6 for a, b in chunks)
    assert chunks[0][1] == pytest.approx(8.55, abs=0.1)
    assert chunks[0][0] == 0.0 and chunks[-1][1] == 25.0
    assert all(abs(x[1] - y[0]) < 1e-6 for x, y in zip(chunks, chunks[1:]))


def test_hf_key_mapping():
    from app.models.indic_whisper import hf_to_openai_key as m
    assert m("model.encoder.layers.3.self_attn.k_proj.weight") == "encoder.blocks.3.attn.key.weight"
    assert m("model.decoder.layers.0.encoder_attn.out_proj.bias") == "decoder.blocks.0.cross_attn.out.bias"
    assert m("model.decoder.layers.1.fc2.weight") == "decoder.blocks.1.mlp.2.weight"
    assert m("model.decoder.embed_tokens.weight") == "decoder.token_embedding.weight"
    assert m("model.encoder.layer_norm.weight") == "encoder.ln_post.weight"
    assert m("proj_out.weight") is None


HI_CKPT = MODELS / "whisper-hi-small-vasista22.pt"


@pytest.mark.skipif(not HI_CKPT.exists(), reason="Hindi checkpoint not converted")
def test_converted_hindi_checkpoint_matches_openai_architecture():
    import torch
    from app.models.indic_whisper import _verify
    _verify(torch.load(HI_CKPT, map_location="cpu", weights_only=True))


def test_translation_repetition_flag():
    from app.pipeline.translator import is_repetitive
    loop = "சரி. " * 30
    assert is_repetitive(loop, "ठीक है")
    assert not is_repetitive("I don't even know why you gave me the number.", "x")
    src = "एक कैटलेट चाहिए " * 6
    assert not is_repetitive("ஒரு கேட்லெட் வேண்டும் " * 6, src)  # source repeats too


def test_translation_language_table_is_consistent():
    from app.pipeline.translator import LANGS
    from app.config import whisper_languages
    target_only = {"or"}  # Odia: NLLB can translate into it, Whisper cannot transcribe it
    assert set(LANGS) - target_only <= set(whisper_languages())
    assert all(code.count("_") == 1 for code, _ in LANGS.values())


@needs_whisper
def test_whisper_works_when_numba_is_blocked():
    # Regression: Windows Application Control sometimes blocks numba's _devicearray DLL,
    # which made `import whisper` fail. Simulate that in a fresh interpreter.
    import subprocess
    import sys
    code = (
        "import sys; sys.modules['numba'] = None\n"  # any 'import numba' now raises ImportError
        "from app.models.whisper_compat import import_whisper, numba_stubbed\n"
        "import numpy as np\n"
        "w = import_whisper(); assert numba_stubbed()\n"
        "m = w.load_model('base', device='cpu', download_root=r'%s')\n"
        "m.transcribe(np.zeros(16000 * 2, np.float32), language='en', fp16=False, verbose=None)\n"
        "print('OK')\n" % MODELS)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300,
                       cwd=str(Path(__file__).resolve().parents[1]))
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr[-1500:]
