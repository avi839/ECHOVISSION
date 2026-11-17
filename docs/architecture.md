# EchoVision architecture

## Processing flow

```
React (Vite dev server :5173) --/api proxy--> FastAPI (:8000)
  POST /api/v1/videos
    -> extension check, streamed size limit, magic-byte sniff, FFprobe parse,
       first-frame decode, duration/resolution limits     (app/services/uploads.py)
    -> job row in SQLite (status=queued), returns job_id immediately
  JobQueue thread (one job at a time)                       (app/services/job_queue.py)
    -> subprocess: python -m app.worker <job_id>            (app/worker.py)
         runner.analyze_video                               (app/pipeline/runner.py)
           1 probe + decode check                           media.py
           2 audio -> 16 kHz mono WAV on the shared timeline
           3 frames every N s (FFmpeg fps filter), timestamps include video start offset
           4 YAMNet (PyTorch port) -> 521 scores / 0.96 s patch, 0.48 s hop
             -> multi-label audio events                    audio_analyzer.py
           4b Whisper (optional) on YAMNet speech regions -> timestamped transcript
             (model loaded and freed before YOLO, so one model in RAM at a time)
                                                            speech_analyzer.py
           5 YOLO11n on frames -> detections -> per-class presence events
                                                            visual_analyzer.py
           6 quality: RMS dBFS, clipping, brightness, Laplacian sharpness
           7 windows (default 1 s) + tolerance alignment    alignment.py
             -> fusion per window -> merged segments        fusion.py
           8 annotated keyframes, result.json, report.pdf  reports/pdf_report.py
  Frontend polls GET /jobs/{id} (1 s), then loads /results, /video, /frames/*
```

The worker process exits after each job, so PyTorch, YOLO and YAMNet memory goes back to
the OS. The API process never loads models. The measured peak RSS of the worker on the sample
clips was about 350-510 MB.

## Timeline and alignment

- t = 0 is the earliest stream start (FFmpeg's convention). Audio is extracted with
  `aresample=async=1:first_pts=0`, so sample index equals timeline time. Frame timestamps are
  `video_start_offset + k * interval`.
- Each YAMNet patch "owns" its central 0.48 s, so audio events tile the timeline without
  double counting.
- A visual event spans from half a sampling interval before its first frame to half an
  interval after its last frame. One missed frame is bridged.
- A window gets every audio event that overlaps it, plus every visual event that overlaps
  the window widened by `alignment_tolerance_sec`.

## Compatibility ontology

`app/ontology_data/compatibility.json` defines about 60 categories. Each category has:
- anchors: AudioSet ontology nodes. All 521 YAMNet classes are assigned to the nearest
  anchored ancestor in the official AudioSet graph (`ontology.py`). Coverage is checked by tests.
- `kind`: `informative` (can support or contradict the visuals), `context` (usually ambient;
  contradictions are down-weighted by 0.5), or `non_informative` (silence or noise; ignored).
- `sources`: COCO classes that can produce the sound, each with a weight in [0, 1].
- `offscreen_prior`: a hand-set prior that the sound comes from outside the frame. It is raised
  when street context (cars, traffic lights) is visible, and when a TV, laptop or phone is
  visible, since a screen can play any sound.

**All weights and priors are design hypotheses, not measured values.**

## Fusion (per window)

For each salient sound category c (salience s = mean of the max and mean score, s ≥ `min_audio_salience`):

| term | definition |
|---|---|
| support u_c | max over visible objects of compat(c, object) × object confidence |
| off-screen p_c | prior + context boosts, capped at 0.95 |
| groundable g_c | 1 if informative and has COCO sources, 0.5 if context, 0 if no COCO class can show the source |
| contradiction k_c | s · (1 − u) · (1 − p) · g · V, where V = noisy-OR of object confidences |

Categories are grouped into families (human, animal, vehicle, nature, domestic) because
AudioSet parent and child labels fire together. The engine takes the max inside a family and
combines families with noisy-OR. A generic parent label ('Animal', 'Vehicle') is skipped when a
specific sibling ('Bird', 'Car') is present. A quality factor of 0.85 per issue scales both scores.

Decision: no audio, no salient sound, or no detections → insufficient evidence;
M ≥ T_m and S < T_s → potential mismatch; M ≥ T_m and S ≥ T_s → insufficient (conflicting);
S ≥ T_s → consistent; otherwise → insufficient evidence. Consecutive windows with the same
outcome are merged into segments.

These cases never produce a contradiction:
- silent visible objects, since a visible dog doesn't have to bark
- sounds whose source YOLO cannot detect (doors, tools, gunshots, insects)

## Speech-to-text

- Mode `auto` (default): YAMNet "speech" events with score ≥ 0.30 are padded by 0.5 s, merged when
  closer than 1 s, and passed to Whisper as `clip_timestamps`. No speech heard means Whisper does not run.
  Mode `always` decodes the whole track. Mode `off` skips it.
- Regions are clamped to the audio length. openai-whisper loops forever if a clip ends past the audio.
- `condition_on_previous_text=False` avoids repetition loops. The standard temperature fallback is kept.
- Each line keeps `avg_logprob`, `no_speech_prob` and `compression_ratio`, and is flagged using
  Whisper's default thresholds (-1.0, 0.6, 2.4), plus `overlaps_music` when YAMNet music ≥ 0.5 covers
  more than half the line. `confidence = exp(avg_logprob)` is shown, but it is not a calibrated accuracy.
- Language: the stock model detects the language (or the user forces one). `ur` and `hi` are mapped
  to the script chosen in Settings (default Devanagari). An explicit language choice is never overridden.
- Hindi, Tamil, Telugu and Kannada use vasista22 Whisper-small fine-tunes (`app/models/indic_whisper.py`).
  The Hugging Face weights are renamed into openai-whisper keys, checked against the model's state
  dict, and saved as `models_cache/whisper-<lang>-small-vasista22.pt`. These checkpoints do not
  predict timestamps, so speech regions are cut into chunks of at most 10 s at the quietest 100 ms
  frame, and each chunk is decoded with `without_timestamps=True`. Line times are therefore chunk
  boundaries. If the download or load fails, the stock model is used and a note is added to the transcript.
- Lines whose letters are mostly outside the language's script are flagged `wrong_script`
  (Latin letters count as half for Indic languages, because code-mixed English is common).
- Text overlapping each segment is attached as `speech_text`. The transcript never enters the fusion score.
- A Whisper failure marks only the transcript as failed. The job still completes.

## Object report (`app/pipeline/object_report.py`)

1. Count YOLO detections per class in every sampled frame.
2. Median-filter each class count over 3 frames, so a one-frame miss or false detection does not change the scene.
3. Split into runs of identical smoothed counts. Merge runs shorter than 2 frames (1 s) into the
   longer neighbour, then join neighbours that end up with identical typical counts.
4. Per interval: typical count (median), peak count in one frame, new, gone and changed classes
   versus the previous interval, and the keyframe with the most objects.
5. Per class over the video: max at once, first and last seen, seconds present. Classes seen only
   in isolated frames are marked `brief_only`.

There is no tracking: at 2 frames per second, ID tracking would be unreliable. The report never
claims to count unique individuals.

## Translation (`app/pipeline/translator.py`, `app/translate_worker.py`)

- NLLB-200 distilled 600M through `transformers`, with the `tokenizer.json` fast tokenizer.
  `sentencepiece` is blocked by Application Control and is not installed.
- Requested from the workspace. It goes through the same single-slot job queue as analyses, in
  its own subprocess, so it never shares RAM with YOLO or Whisper.
- Beam 4, `no_repeat_ngram_size=4`, `repetition_penalty=1.2`, output capped at 1.8× the input
  tokens + 16. These were added after the first test produced "சரி. சரி. சரி. ..." loops. A
  translation that is clearly more repetitive than its source (gzip ratio > 2.4 and > 1.5× the
  source's) is flagged `repetitive`.
- fp32 is used. bf16 was measured as 2.5-3× slower on this CPU and did not use less peak RAM.
- Output: `processed/<job>/translations/<lang>.json` plus a status file. The PDF is rebuilt so it
  includes the translation.

## Segment-level quality issues

A quality issue (`low_light`, `low_audio_level`, ...) is shown for a merged segment only if at least
half of its windows have it. Per-window issues remain in `result.windows`.

## Known design limits

- YOLO detects 80 COCO object classes, not actions. A visible "person" counts as a
  plausible source for any human sound, so the system can't tell that a person is silent
  while speech plays (lip-sync is out of scope).
- Off-screen priors come from intuition, not data.
- Clip-level outcome rule: any flagged window makes the clip "potential mismatch". This makes
  long clips more likely to be flagged. Evaluate per-window or by duration if that matters.
- The YAMNet PyTorch port matches the official architecture and weights, and it produces the
  expected labels on the official samples (cat → Cat/Meow, silence → Silence). It has not been
  compared numerically with TensorFlow, because TensorFlow is blocked on the development machine.
