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
    import whisper

    return whisper.load_model(name, device="cpu", download_root=str(models_dir))


def _detect_language(model, wav: np.ndarray, region: tuple[float, float]) -> tuple[str, float]:
    import whisper

    a, b = int(region[0] * SAMPLE_RATE), int(min(region[1], region[0] + 30) * SAMPLE_RATE)
    clip = whisper.pad_or_trim(wav[a:b])
    mel = whisper.log_mel_spectrogram(clip, n_mels=model.dims.n_mels).to(model.device)
    _, probs = model.detect_language(mel)
    code = max(probs, key=probs.get)
    return code, float(probs[code])


def transcribe(model, model_name: str, wav: np.ndarray, regions: list[tuple[float, float]],
               language: str = "auto", task: str = "transcribe") -> Transcript:
    t0 = time.perf_counter()
    langs = whisper_languages()
    # Whisper's clip_timestamps loop never terminates if a clip ends past the
    # audio, so clamp every region to the real audio length.
    audio_end = round(len(wav) / SAMPLE_RATE - 0.02, 2)
    regions = [(a, min(b, audio_end)) for a, b in regions if a < audio_end - 0.2]
    if not regions:
        return Transcript(status="skipped", reason="Speech regions fall outside the audio track.")
    forced = language != "auto"
    if forced:
        lang, lang_p = language, None
    else:
        lang, lang_p = _detect_language(model, wav, regions[0])
    clip_ts = ",".join(f"{x:.2f}" for r in regions for x in r)
    out = model.transcribe(
        wav.astype(np.float32), language=lang, task=task, fp16=False, verbose=None,
        condition_on_previous_text=False, clip_timestamps=clip_ts,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        compression_ratio_threshold=COMPRESSION_HIGH, logprob_threshold=LOGPROB_LOW,
        no_speech_threshold=NO_SPEECH_HIGH,
    )
    segs: list[TranscriptSegment] = []
    for s in out.get("segments", []):
        text = s["text"].strip()
        if not text:
            continue
        flags = []
        if s["avg_logprob"] < LOGPROB_LOW:
            flags.append("low_avg_logprob")
        if s["no_speech_prob"] > NO_SPEECH_HIGH:
            flags.append("possible_no_speech")
        if s["compression_ratio"] > COMPRESSION_HIGH:
            flags.append("repetitive_text")
        segs.append(TranscriptSegment(
            id=len(segs), start=round(float(s["start"]), 2), end=round(float(s["end"]), 2),
            text=text, avg_logprob=round(float(s["avg_logprob"]), 3),
            no_speech_prob=round(float(s["no_speech_prob"]), 3),
            compression_ratio=round(float(s["compression_ratio"]), 2),
            confidence=round(math.exp(float(s["avg_logprob"])), 3),
            low_confidence=bool(flags), flags=flags))
    return Transcript(
        status="completed", model=f"openai-whisper {model_name} (local, CPU)", task=task,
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
