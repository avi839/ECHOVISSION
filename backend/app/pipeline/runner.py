"""End-to-end analysis pipeline (used by the worker process and by eval/)."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import psutil

from app.config import AnalysisOptions, Settings
from app.models import indic_whisper, loaders
from app.pipeline import (alignment, audio_analyzer, fusion, media, object_report,
                          speech_analyzer, visual_analyzer)
from app.pipeline.ontology import load_ontology
from app.schemas import AnalysisResult, JobStatus, Outcome, QualityFlags, Transcript

ProgressCB = Callable[[str, float], None]

LIMITATIONS = [
    "Model outputs are probabilistic estimates, not proof of manipulation or authenticity.",
    "YOLO detects objects from the 80 COCO classes; it does not recognise actions, so a visible "
    "person is only treated as a plausible sound source.",
    "YAMNet recognises 521 AudioSet classes; overlapping sounds, music and noise reduce reliability.",
    "Sounds whose sources the visual model cannot detect (doors, tools, gunshots, insects) cannot "
    "be confirmed or contradicted.",
    "Off-screen sources are common; 'potential mismatch' intervals require human review.",
    "Speech transcripts come from a small local Whisper model. Expect word errors, especially with "
    "accents, background music, overlapping speakers or non-English speech, and occasional invented "
    "text. Transcripts are shown as evidence only and do not affect the outcome.",
    "Compatibility weights, off-screen priors and decision thresholds are design hypotheses "
    "until tuned and evaluated on a held-out dataset.",
]

LOW_LIGHT = 40.0       # mean grey level 0-255
BLURRY = 25.0          # variance of Laplacian on <=640 px frames
QUIET_DB = -55.0       # dBFS
CLIP_RATIO = 0.01


def _noop(stage: str, p: float) -> None:  # pragma: no cover
    pass


def analyze_video(video_path: Path, work_dir: Path, settings: Settings,
                  opts: AnalysisOptions, job_id: str = "local",
                  progress: Optional[ProgressCB] = None) -> AnalysisResult:
    progress = progress or _noop
    t0 = time.perf_counter()
    proc = psutil.Process(os.getpid())
    peak_rss = proc.memory_info().rss
    timings: dict[str, float] = {}

    def mark(name: str, start: float) -> None:
        nonlocal peak_rss
        timings[name] = round(time.perf_counter() - start, 3)
        peak_rss = max(peak_rss, proc.memory_info().rss)

    import torch
    n_threads = max(1, min(settings.torch_threads, os.cpu_count() or 4))
    torch.set_num_threads(n_threads)

    onto = load_ontology()
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. inspect -----------------------------------------------------------
    progress("inspecting_media", 0.03)
    s = time.perf_counter()
    info = media.probe(video_path)
    media.verify_decodable(video_path)
    mark("inspect", s)

    # 2. audio extraction ---------------------------------------------------
    progress("extracting_audio", 0.06)
    s = time.perf_counter()
    wav = None
    if info.has_audio:
        try:
            wav = media.extract_audio(video_path, work_dir / "audio.wav")
        except media.MediaError:
            wav = None
    mark("extract_audio", s)

    # 3. frame sampling -----------------------------------------------------
    progress("sampling_frames", 0.1)
    s = time.perf_counter()
    v_off = media.video_start_on_timeline(info)
    frames = media.extract_frames(video_path, work_dir / "frames", opts.frame_interval_sec,
                                  info.duration, time_offset=v_off)
    mark("extract_frames", s)
    timeline_end = max(info.duration, frames[-1].timestamp + opts.frame_interval_sec / 2)
    if wav is not None:
        timeline_end = max(timeline_end, len(wav) / media.AUDIO_SAMPLE_RATE)
    timeline_end = round(min(timeline_end, info.duration + 1.0), 3)

    # 4. audio analysis -----------------------------------------------------
    audio_events, audio_timeline = [], []
    if wav is not None and wav.size:
        progress("audio_analysis", 0.18)
        s = time.perf_counter()
        model = loaders.load_audio_model(settings)
        scores, _ = model.infer(wav)
        del model
        loaders.release()
        labels = onto.yamnet_labels
        audio_events = audio_analyzer.scores_to_events(
            scores, labels, onto, opts.audio_event_threshold, duration=timeline_end)
        audio_timeline = audio_analyzer.top_k_timeline(
            scores, labels, settings.max_audio_labels_per_frame)
        mark("audio_model", s)
    progress("audio_analysis", 0.22)

    # 4b. optional speech-to-text (loaded and freed before YOLO to cap RAM) --
    s = time.perf_counter()
    rss_probe = _PeakSampler(proc)
    with rss_probe:
        transcript = _speech_to_text(wav, audio_events, timeline_end, settings, opts, progress)
    peak_rss = max(peak_rss, rss_probe.peak)
    if transcript.status == "completed":
        mark("speech_to_text", s)

    # 5. visual analysis ----------------------------------------------------
    progress("visual_analysis", 0.35)
    s = time.perf_counter()
    with _PeakSampler(proc) as vis_probe:
        yolo = loaders.load_visual_model(settings)
        torch.set_num_threads(n_threads)  # Ultralytics resets the thread count on load
        yolo_name = Path(str(getattr(yolo, "ckpt_path", settings.yolo_model)
                             or settings.yolo_model)).name
        dets = visual_analyzer.detect_frames(
            yolo, frames, opts.visual_conf_threshold, settings.yolo_imgsz, settings.yolo_device,
            progress_cb=lambda p: progress("visual_analysis", 0.35 + 0.4 * p))
        del yolo
    peak_rss = max(peak_rss, vis_probe.peak)
    loaders.release()
    visual_events = visual_analyzer.detections_to_events(
        frames, dets, opts.frame_interval_sec, onto, source=f"Ultralytics YOLO ({yolo_name})")
    mark("visual_model", s)

    # 6. quality ----------------------------------------------------------------
    progress("quality_checks", 0.78)
    s = time.perf_counter()
    fq = {f.index: visual_analyzer.frame_quality(f.path) for f in frames}
    mark("quality", s)

    # 7. alignment + fusion -------------------------------------------------
    progress("alignment_and_fusion", 0.82)
    s = time.perf_counter()
    windows = alignment.align(audio_events, visual_events,
                              [(f.index, f.timestamp) for f in frames], timeline_end,
                              opts.analysis_window_sec, opts.alignment_tolerance_sec)
    decisions = []
    for w in windows:
        qf = QualityFlags()
        if wav is not None:
            db, clip = audio_analyzer.window_quality(wav, media.AUDIO_SAMPLE_RATE, w.start, w.end)
            qf.audio_rms_db, qf.audio_clipping_ratio = db, clip
            if db is not None and db < QUIET_DB and any(
                    onto.categories[a.category].kind != "non_informative" for a in w.audio):
                qf.issues.append("low_audio_level")
            if clip is not None and clip > CLIP_RATIO:
                qf.issues.append("audio_clipping")
        if w.frame_indices:
            br = float(np.mean([fq[i][0] for i in w.frame_indices]))
            sh = float(np.mean([fq[i][1] for i in w.frame_indices]))
            qf.mean_brightness, qf.sharpness = round(br, 2), round(sh, 2)
            if br < LOW_LIGHT:
                qf.issues.append("low_light")
            if sh < BLURRY:
                qf.issues.append("blurry_frames")
        decisions.append(fusion.decide_window(w, onto, opts, qf, has_audio=wav is not None))
    segments, key_windows = fusion.merge_segments(decisions)
    overall, overall_expl = fusion.overall_outcome(decisions)
    mark("fusion", s)

    # 8. annotated keyframes -------------------------------------------------
    progress("rendering_evidence", 0.9)
    s = time.perf_counter()
    ann_dir = work_dir / "annotated"
    det_by_frame = {f.index: d for f, d in zip(frames, dets)}
    frame_by_index = {f.index: f for f in frames}
    for f in frames:
        visual_analyzer.annotate_frame(f.path, ann_dir / f.path.name, det_by_frame[f.index])
    for seg, kw in zip(segments, key_windows):
        mid = (kw.start + kw.end) / 2
        cands = kw.frame_indices or [min(frames, key=lambda f: abs(f.timestamp - mid)).index]
        best = min(cands, key=lambda i: abs(frame_by_index[i].timestamp - mid))
        seg.keyframe = frame_by_index[best].path.name
        seg.speech_text = speech_analyzer.text_for_interval(transcript, seg.start_time,
                                                            seg.end_time)
    mark("annotate", s)
    s = time.perf_counter()
    objects = object_report.build_object_report(frames, dets, opts.frame_interval_sec,
                                                info.duration)
    mark("object_report", s)

    outcome_counts = {o.value: sum(d.outcome == o for d in decisions) for o in Outcome}
    summary = {
        "window_count": len(decisions),
        "window_outcomes": outcome_counts,
        "segment_count": len(segments),
        "flagged_segments": sum(sg.outcome == Outcome.potential_mismatch for sg in segments),
        "audio_event_count": len(audio_events),
        "visual_event_count": len(visual_events),
        "sampled_frames": len(frames),
        "top_audio_labels": _top_labels(audio_events),
        "top_visual_labels": _top_labels(visual_events),
        "baseline_top_label_outcome": fusion.top_label_baseline(
            audio_events, visual_events, onto).value,
    }
    result = AnalysisResult(
        job_id=job_id, status=JobStatus.completed,
        overall_outcome=overall, overall_explanation=overall_expl,
        media=info, options=opts.model_dump(), segments=segments,
        windows=[{"index": d.window.index, "start_time": d.window.start,
                  "end_time": d.window.end, "outcome": d.outcome.value,
                  "mismatch_score": d.mismatch, "support_score": d.support,
                  "reasons": d.reasons, "quality_issues": d.quality.issues}
                 for d in decisions],
        events=audio_events + visual_events, audio_timeline=audio_timeline,
        transcript=transcript, object_report=objects,
        sampled_frames=[{"index": f.index, "timestamp": f.timestamp, "file": f.path.name,
                         "detections": [d.model_dump() for d in det_by_frame[f.index]]}
                        for f in frames],
        summary=summary,
        models={"audio": audio_analyzer.SOURCE, "visual": f"Ultralytics YOLO ({yolo_name})",
                "speech": transcript.model or "not run",
                "ontology": "EchoVision compatibility ontology v1 (AudioSet -> COCO)"},
        processing={"total_sec": round(time.perf_counter() - t0, 2), "stages_sec": timings,
                    "peak_rss_mb": round(peak_rss / 2**20, 1),
                    "torch_threads": torch.get_num_threads(), "device": settings.yolo_device},
        limitations=LIMITATIONS,
    )
    progress("finalizing", 0.97)
    return result


class _PeakSampler:
    """Samples process RSS every 100 ms in a background thread (model loads spike)."""

    def __init__(self, proc: psutil.Process):
        self.proc, self.peak = proc, proc.memory_info().rss
        self._stop = threading.Event()

    def _run(self) -> None:
        while not self._stop.wait(0.1):
            self.peak = max(self.peak, self.proc.memory_info().rss)

    def __enter__(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()
        self.peak = max(self.peak, self.proc.memory_info().rss)


def _speech_to_text(wav, audio_events, duration, settings: Settings, opts: AnalysisOptions,
                    progress: ProgressCB) -> Transcript:
    """Run Whisper if enabled and (in auto mode) if speech was heard.

    Failures never fail the job: speech-to-text is an optional module.
    """
    if opts.transcription == "off":
        return Transcript(status="skipped", reason="Speech-to-text is turned off in Settings.")
    if wav is None or not wav.size:
        return Transcript(status="skipped", reason="The video has no audio track.")
    if opts.transcription == "auto":
        regions = speech_analyzer.speech_regions(audio_events, duration)
        if not regions:
            return Transcript(status="skipped",
                              reason="The sound classifier did not hear speech in this video.")
    else:
        regions = [(0.0, round(duration, 2))]
    progress("speech_to_text", 0.24)
    model = None
    try:
        sa = speech_analyzer
        regions = sa.clamp_regions(wav, regions)
        if not regions:
            return Transcript(status="skipped", reason="Speech regions fall outside the audio track.")
        notes: list[str] = []
        model = sa.load_whisper(opts.whisper_model, settings.models_dir)
        stock_name = f"openai-whisper {opts.whisper_model} (local, CPU)"
        # 1. language: forced by the user, or detected by the stock model
        detected = None
        if opts.transcription_language == "auto":
            code, p = sa._detect_language(model, wav, regions[0])
            mapped = sa.resolve_hindustani(code, opts.hindustani_script)
            if mapped != code:
                notes.append(f"Detected '{code}'; Hindi and Urdu sound alike, so the "
                             f"{opts.hindustani_script.title()} script setting was applied.")
            detected = (mapped, p)
            lang = mapped
        else:
            lang = opts.transcription_language  # an explicit choice is never overridden
        lang_arg = lang if opts.transcription_language != "auto" else "auto"
        # 2. language-specific checkpoint for supported Indian languages
        use_indic = (opts.indic_models and lang in indic_whisper.INDIC_MODELS
                     and opts.transcription_task == "transcribe")
        if use_indic:
            try:
                progress("speech_to_text", 0.26)
                path = indic_whisper.ensure_checkpoint(lang, settings.models_dir)
                model = None
                loaders.release()
                from app.models.whisper_compat import import_whisper
                whisper = import_whisper()
                model = whisper.load_model(str(path), device="cpu")
                progress("speech_to_text", 0.28)
                tr = sa.transcribe(model, f"{indic_whisper.INDIC_MODELS[lang]} (Whisper-small "
                                   "fine-tuned, local, CPU)", wav, regions, lang_arg,
                                   "transcribe", chunked=True, detected=detected)
                tr.notes = notes + ["Transcribed with a model fine-tuned for this language. "
                                    "Line times are speech chunks of up to 10 s."]
                sa.flag_music_overlap(tr, audio_events)
                return tr
            except Exception as exc:  # noqa: BLE001 - fall back to the stock model
                notes.append(f"Language-specific model unavailable ({type(exc).__name__}); "
                             "used the general model, which is much less accurate here.")
                if model is None:
                    model = sa.load_whisper(opts.whisper_model, settings.models_dir)
        elif lang in indic_whisper.INDIC_MODELS and opts.transcription_task == "translate":
            notes.append("Translation uses the general model; expect weak results for this language.")
        elif lang in sa.WEAK_LANGS:
            notes.append(f"The general Whisper {opts.whisper_model} model is weak for this "
                         "language; treat the text as rough.")
        progress("speech_to_text", 0.28)
        tr = sa.transcribe(model, stock_name, wav, regions, lang_arg, opts.transcription_task,
                           detected=detected)
        tr.notes = notes
        sa.flag_music_overlap(tr, audio_events)
        return tr
    except Exception as exc:  # noqa: BLE001 - optional module
        return Transcript(status="failed",
                          reason=f"Speech-to-text failed: {type(exc).__name__}: {exc}"[:500])
    finally:
        model = None
        loaders.release()


def _top_labels(events, n: int = 8) -> list[dict]:
    agg: dict[str, float] = {}
    dur: dict[str, float] = {}
    for e in events:
        agg[e.label] = max(agg.get(e.label, 0.0), e.confidence)
        dur[e.label] = dur.get(e.label, 0.0) + (e.end_time - e.start_time)
    top = sorted(agg, key=lambda k: -dur[k])[:n]
    return [{"label": k, "max_confidence": round(agg[k], 3), "total_sec": round(dur[k], 2)}
            for k in top]
