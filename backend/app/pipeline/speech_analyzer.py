"""Optional speech-to-text with OpenAI Whisper (local, CPU, PyTorch).

Design choices:
* Gated by the sound classifier: in 'auto' mode Whisper only runs if YAMNet
  heard speech, and it only decodes the speech regions (`clip_timestamps`).
  Whisper is known to invent text on music, noise and silence, so decoding
  only where speech was heard reduces those hallucinations and saves time.
* `condition_on_previous_text=False` avoids repetition loops on short clips.
* Each segment keeps Whisper's own quality signals (avg log-prob, no-speech
  probability, compression ratio) and is flagged when they cross Whisper's
  default fallback thresholds. These signals are not calibrated probabilities.
* The transcript is evidence for the reviewer only. It does not change the
  consistency decision.
"""
from __future__ import annotations

import math
import time

import numpy as np

from app.config import whisper_languages
from app.schemas import Event, Transcript, TranscriptSegment

SAMPLE_RATE = 16000
SPEECH_GATE = 0.30        # min YAMNet speech score to run Whisper in auto mode
REGION_PAD = 0.5          # seconds of context added around speech regions
REGION_MERGE_GAP = 1.0    # merge speech regions closer than this
LOGPROB_LOW = -1.0        # Whisper's default logprob_threshold
NO_SPEECH_HIGH = 0.6      # Whisper's default no_speech_threshold
COMPRESSION_HIGH = 2.4    # Whisper's default compression_ratio_threshold
SPEECH_CATEGORIES = {"speech"}
# Languages where stock base/small measured WER > 50% on FLEURS (eval/stt_eval.py)
# or which share those scripts and have similar training-data coverage.
WEAK_LANGS = {"hi", "ur", "ta", "te", "kn", "ml", "bn", "mr", "gu", "pa", "or", "as", "ne", "si"}


def speech_regions(events: list[Event], duration: float,
                   gate: float = SPEECH_GATE) -> list[tuple[float, float]]:
    spans = sorted((max(0.0, e.start_time - REGION_PAD), min(duration, e.end_time + REGION_PAD))
                   for e in events
                   if e.modality.value == "audio" and e.category in SPEECH_CATEGORIES
                   and e.confidence >= gate)
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= REGION_MERGE_GAP:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(round(a, 2), round(b, 2)) for a, b in merged if b - a > 0.2]


def load_whisper(name: str, models_dir):
    from app.models.whisper_compat import import_whisper
    whisper = import_whisper()

    return whisper.load_model(name, device="cpu", download_root=str(models_dir))


# Unicode blocks of the script each language is normally written in.
SCRIPTS = {
    "hi": [(0x0900, 0x097F)], "mr": [(0x0900, 0x097F)], "ne": [(0x0900, 0x097F)],
    "sa": [(0x0900, 0x097F)], "bn": [(0x0980, 0x09FF)], "as": [(0x0980, 0x09FF)],
    "pa": [(0x0A00, 0x0A7F)], "gu": [(0x0A80, 0x0AFF)], "or": [(0x0B00, 0x0B7F)],
    "ta": [(0x0B80, 0x0BFF)], "te": [(0x0C00, 0x0C7F)], "kn": [(0x0C80, 0x0CFF)],
    "ml": [(0x0D00, 0x0D7F)], "si": [(0x0D80, 0x0DFF)],
    "ur": [(0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)],
    "ar": [(0x0600, 0x06FF)], "fa": [(0x0600, 0x06FF)],
    "ru": [(0x0400, 0x04FF)], "uk": [(0x0400, 0x04FF)],
    "zh": [(0x4E00, 0x9FFF)], "ja": [(0x3040, 0x30FF), (0x4E00, 0x9FFF)], "ko": [(0xAC00, 0xD7AF)],
}
LATIN = [(0x0041, 0x024F)]
SCRIPT_MIN_SHARE = 0.6


def script_share(text: str, lang: str) -> float | None:
    """Share of letters written in the language's own script (Latin counts for Latin-script
    languages; for others, Latin letters count as half because code-mixed English words are
    common in Indian speech). Returns None when there are no letters or the script is unknown."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    ranges = SCRIPTS.get(lang)
    if ranges is None:  # Latin-script language (en, fr, de, ...)
        ranges = LATIN
        latin_weight = 1.0
    else:
        latin_weight = 0.5

    def score(c: str) -> float:
        o = ord(c)
        if any(a <= o <= b for a, b in ranges):
            return 1.0
        if any(a <= o <= b for a, b in LATIN):
            return latin_weight
        return 0.0
    return sum(score(c) for c in letters) / len(letters)


def resolve_hindustani(lang: str, preference: str) -> str:
    """Spoken Hindi and Urdu are very close and Whisper's language ID mixes them up.
    The script is the user's choice, so map the detected code to the preferred one."""
    if lang in ("hi", "ur"):
        return "hi" if preference == "devanagari" else "ur"
    return lang


def chunk_regions(wav: np.ndarray, regions: list[tuple[float, float]], max_len: float = 10.0,
                  search: float = 3.0) -> list[tuple[float, float]]:
    """Split speech regions into chunks of at most `max_len` seconds, cutting at the
    quietest 100 ms frame within the last `search` seconds of each chunk.
    Used for fine-tuned checkpoints that do not emit timestamp tokens."""
    out: list[tuple[float, float]] = []
    hop = SAMPLE_RATE // 10
    for a, b in regions:
        t = a
        while b - t > max_len:
            lo, hi = t + max_len - search, t + max_len
            seg = wav[int(lo * SAMPLE_RATE):int(hi * SAMPLE_RATE)]
            n = len(seg) // hop
            if n == 0:
                break
            energy = (seg[:n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(axis=1)
            cut = round(lo + 0.1 * int(energy.argmin()) + 0.05, 2)
            out.append((round(t, 2), cut))
            t = cut
        if b - t > 0.2:
            out.append((round(t, 2), round(b, 2)))
    return out


def _detect_language(model, wav: np.ndarray, region: tuple[float, float]) -> tuple[str, float]:
    from app.models.whisper_compat import import_whisper
    whisper = import_whisper()

    a, b = int(region[0] * SAMPLE_RATE), int(min(region[1], region[0] + 30) * SAMPLE_RATE)
    clip = whisper.pad_or_trim(wav[a:b])
    mel = whisper.log_mel_spectrogram(clip, n_mels=model.dims.n_mels).to(model.device)
    _, probs = model.detect_language(mel)
    code = max(probs, key=probs.get)
    return code, float(probs[code])


def clamp_regions(wav: np.ndarray, regions: list[tuple[float, float]]) -> list[tuple[float, float]]:
    # Whisper's clip_timestamps loop never terminates if a clip ends past the
    # audio, so clamp every region to the real audio length.
    audio_end = round(len(wav) / SAMPLE_RATE - 0.02, 2)
    return [(a, min(b, audio_end)) for a, b in regions if a < audio_end - 0.2]


DECODE = dict(fp16=False, condition_on_previous_text=False,
              temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
              compression_ratio_threshold=COMPRESSION_HIGH, logprob_threshold=LOGPROB_LOW,
              no_speech_threshold=NO_SPEECH_HIGH)


def _make_segment(i: int, start: float, end: float, text: str, lp: float, nsp: float, cr: float,
                  lang: str) -> TranscriptSegment:
    flags = []
    if lp < LOGPROB_LOW:
        flags.append("low_avg_logprob")
    if nsp > NO_SPEECH_HIGH:
        flags.append("possible_no_speech")
    if cr > COMPRESSION_HIGH:
        flags.append("repetitive_text")
    share = script_share(text, lang)
    if share is not None and share < SCRIPT_MIN_SHARE:
        flags.append("wrong_script")
    return TranscriptSegment(
        id=i, start=round(start, 2), end=round(end, 2), text=text,
        avg_logprob=round(lp, 3), no_speech_prob=round(nsp, 3), compression_ratio=round(cr, 2),
        confidence=round(math.exp(lp), 3), low_confidence=bool(flags), flags=flags)


def transcribe(model, model_name: str, wav: np.ndarray, regions: list[tuple[float, float]],
               language: str = "auto", task: str = "transcribe", *, chunked: bool = False,
               detected: tuple[str, float] | None = None) -> Transcript:
    """Transcribe speech regions.

    chunked=False: one Whisper pass with clip_timestamps (stock models, which
    emit segment timestamps). chunked=True: regions are cut into <=10 s chunks at
    quiet points and each chunk is decoded without timestamps (fine-tuned
    checkpoints, which lost timestamp prediction during fine-tuning).
    """
    t0 = time.perf_counter()
    langs = whisper_languages()
    regions = clamp_regions(wav, regions)
    if not regions:
        return Transcript(status="skipped", reason="Speech regions fall outside the audio track.")
    forced = language != "auto"
    if forced:
        lang, lang_p = language, None
    elif detected:
        lang, lang_p = detected
    else:
        lang, lang_p = _detect_language(model, wav, regions[0])
    wav = wav.astype(np.float32)
    segs: list[TranscriptSegment] = []
    if not chunked:
        clip_ts = ",".join(f"{x:.2f}" for r in regions for x in r)
        out = model.transcribe(wav, language=lang, task=task, verbose=None, clip_timestamps=clip_ts,
                               **DECODE)
        for s in out.get("segments", []):
            text = s["text"].strip()
            if text:
                segs.append(_make_segment(len(segs), float(s["start"]), float(s["end"]), text,
                                          float(s["avg_logprob"]), float(s["no_speech_prob"]),
                                          float(s["compression_ratio"]), lang))
    else:
        for a, b in chunk_regions(wav, regions):
            piece = wav[int(a * SAMPLE_RATE):int(b * SAMPLE_RATE)]
            out = model.transcribe(piece, language=lang, task=task, verbose=None,
                                   without_timestamps=True, **DECODE)
            parts = [s for s in out.get("segments", []) if s["text"].strip()]
            if not parts:
                continue
            text = " ".join(s["text"].strip() for s in parts)
            segs.append(_make_segment(
                len(segs), a, b, text,
                float(np.mean([s["avg_logprob"] for s in parts])),
                float(max(s["no_speech_prob"] for s in parts)),
                float(max(s["compression_ratio"] for s in parts)), lang))
    return Transcript(
        status="completed", model=model_name, task=task,
        language=lang, language_name=langs.get(lang, lang).title(),
        language_probability=None if lang_p is None else round(lang_p, 3),
        language_forced=forced, segments=segs, text=" ".join(s.text for s in segs),
        processing_sec=round(time.perf_counter() - t0, 2))


def flag_music_overlap(transcript: Transcript, events: list[Event], min_score: float = 0.5) -> None:
    """Mark transcript lines that overlap loud music, where Whisper is less reliable."""
    music = [(e.start_time, e.end_time) for e in events
             if e.modality.value == "audio" and e.category in ("music", "singing")
             and e.confidence >= min_score]
    for s in transcript.segments:
        if any(min(s.end, b) - max(s.start, a) > 0.5 * (s.end - s.start) for a, b in music):
            if "overlaps_music" not in s.flags:
                s.flags.append("overlaps_music")


def text_for_interval(transcript: Transcript | None, start: float, end: float) -> str | None:
    if not transcript or not transcript.segments:
        return None
    parts = [s.text for s in transcript.segments if min(end, s.end) - max(start, s.start) > 0]
    return " ".join(parts) or None
