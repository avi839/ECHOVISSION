# EchoVision

EchoVision is an explainable audio-visual mismatch detector. It analyses the sound and the
picture of a video separately, aligns the timestamped events, and labels each interval as
**Consistent**, **Potential mismatch** or **Insufficient evidence / needs review**. Each label
comes with the evidence behind it.

> EchoVision flags potential inconsistencies for human review. It does not prove that a video is
> fake, manipulated, staged or authentic. No accuracy figure has been measured yet; see Evaluation.

- Backend: Python 3.10, FastAPI, FFmpeg, PyTorch (CPU), Ultralytics YOLO11n, YAMNet (PyTorch port of the official weights), OpenAI Whisper (local), SQLite, ReportLab
- Frontend: React 19, Vite, Tailwind CSS 4, Framer Motion, Recharts, Inter (bundled locally). The visual
  style (dark warm surfaces, one yellow accent, bold headlines, scroll reveals, marquee, hover spotlight) is
  modelled on clickhouse.com. No ClickHouse assets or copy are used.
- Design details: [docs/architecture.md](docs/architecture.md)

## Setup (Windows, PowerShell)

Requirements: Python 3.10, Node 20 or newer, and FFmpeg/FFprobe on PATH.

```powershell
# backend
py -3.10 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
# frontend
cd frontend; npm install; cd ..
```

On first use the model weights download into `backend/models_cache/`: `yolo11n.pt` (5.4 MB),
`yamnet.h5` (15 MB) and the Whisper model you pick (`base.pt` 139 MB by default; `tiny` 72 MB,
`small` 461 MB). After that, analysis runs fully offline.

## Run

Use two terminals:

```powershell
.\backend\run.ps1                 # API on http://127.0.0.1:8000  (docs at /docs)
cd frontend; npm run dev          # UI  on http://127.0.0.1:5173
```

Analyse a file without the UI:
`cd backend; .venv\Scripts\python -m scripts.analyze_file path\to\video.mp4`

## Features

- Upload validation: extension, streamed size limit, magic bytes, FFprobe parse, a real decode of
  the first frame, plus duration and resolution limits. Files are stored under server-generated names.
- Multi-label sound events (all 521 AudioSet classes) and per-class object presence events.
- Timestamp alignment with a configurable tolerance and A/V start-offset correction.
- A custom fusion engine with off-screen priors, scene context, "not visually groundable" handling,
  conflict detection and media-quality penalties.
- Indian languages: when Hindi, Tamil, Telugu or Kannada is detected or chosen, EchoVision switches
  to a Whisper-small checkpoint fine-tuned for that language by the IIT Madras Speech Lab
  ([vasista22](https://huggingface.co/vasista22), Apache-2.0). The checkpoint is converted once into
  openai-whisper format, with every tensor name and shape checked. Speech detected as Urdu is
  written in Devanagari unless the Settings say otherwise, because spoken Hindi and Urdu are very
  close. Lines written mostly in the wrong script are flagged `wrong_script`.
  Measured results: [docs/evaluation.md](docs/evaluation.md).
- Speech-to-text with Whisper, run locally. By default it only runs when YAMNet hears speech, and only on
  those regions. Lines get Whisper's own confidence signals and are flagged when they are low-confidence,
  possibly not speech, repetitive, or spoken over loud music. The transcript is evidence only and never
  changes the outcome. Language (auto or one of about 100), model size and translate-to-English are set in Settings.
- Object report: per object class, the most visible at once, how long it was present, and when it
  was first and last seen. The video is split into intervals: a new interval starts when an object
  appears, leaves, or its count changes. Each interval gets an annotated keyframe and lists what is
  new, gone and changed. YOLO flicker is smoothed with a 3-frame median, and intervals under 1 s are
  merged. The report is shown in the workspace and also comes as a separate PDF
  (`/report?format=objects`). Limitation: objects are counted per frame, not tracked, so the same
  person in two intervals is not recognised as one individual, and "max at once" is a lower bound
  on distinct objects.
- Translation of the transcript into 28 languages (Indian languages, major European and Asian
  languages, Arabic), on demand from the workspace. It uses Meta's NLLB-200 distilled 600M locally:
  2.3 GB download on first use, about 3 GB of RAM while it runs, in its own worker process. The
  translated lines appear under the originals and are added to the PDF. **The NLLB weights are
  CC-BY-NC-4.0 (non-commercial use only).** Translation errors add to transcription errors, and
  loops are flagged.
- Workspace: video player, time-synced transcript (click a line to seek), clickable outcome/audio/visual timeline that seeks the video,
  evidence panel (what was said, scores, per-sound judgement table, uncertainty reasons, object counts, quality;
  annotated keyframes are in the object report, and the written explanation per segment is in the PDF),
  audio confidence chart, and reviewer feedback (stored only, never used to retrain automatically).
- PDF and JSON reports, job deletion, and a retention policy (default 7 days, `backend/.env`).
- One job runs at a time in its own worker process, which keeps memory bounded on 8 GB RAM.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/videos` | multipart `file` + optional `options` JSON → 202 with `job_id` |
| GET | `/api/v1/jobs`, `/api/v1/jobs/{id}` | list jobs / job status, stage, progress |
| GET | `/api/v1/jobs/{id}/results` | segments, windows, events, evidence |
| GET | `/api/v1/jobs/{id}/report?format=pdf\|json\|objects` | full report, all data, or the separate object report |
| GET/POST | `/api/v1/jobs/{id}/translations` | list translations / request one (`{"target": "ta"}`) |
| GET | `/api/v1/translation/languages` | supported target languages and model status |
| GET | `/api/v1/jobs/{id}/video`, `/frames/{name}` | media for the workspace |
| POST/GET | `/api/v1/jobs/{id}/feedback` | reviewer feedback |
| DELETE | `/api/v1/jobs/{id}` | delete job, media and results |
| GET | `/api/v1/health`, `/api/v1/config` | model/FFmpeg checks, defaults and limits |

## Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q
```

There are 50 tests. They cover upload validation (including disguised and corrupt files), path
traversal, the full job lifecycle, alignment, event grouping, ontology coverage, a YAMNet port
sanity check, the blueprint's reference scenarios for the fusion engine, and speech-to-text
(region gating, option validation, a regression test for a Whisper hang, and a known-sentence
transcription). The fusion tests check the designed behaviour. They are not accuracy measurements.

UI check (dev only): with both servers running,
`cd scripts\ui-check; npm install; node check.mjs <job_id>` opens every page in headless Edge,
scrolls to trigger the animations, fails on any browser console error, and saves screenshots to
`docs/screenshots/`.

## Evaluation

Scripts are in `eval/` and run with the backend venv's Python.

1. Collect clips and write `eval/data/manifest.csv`. Use the format in
   [docs/dataset_manifest_template.csv](docs/dataset_manifest_template.csv), with labels
   `consistent | potential_mismatch | insufficient_evidence` and splits `train | val | test`.
   Give clips from the same recording the same `source_group`. The scripts warn if a group
   appears in more than one split.
2. Optional: `python eval/make_mismatches.py --manifest eval/data/manifest.csv --out-dir eval/data/swapped`
   creates audio-swap mismatches. Report these separately from natural mismatches, because they are easier.
3. `python eval/tune_thresholds.py --manifest eval/data/manifest.csv --split val`
   grid-searches the thresholds on the validation split only. It refuses to tune on the test split.
4. `python eval/run_eval.py --manifest eval/data/manifest.csv --split test --thresholds eval/runs/tuned.json`
   reports accuracy, macro F1, the confusion matrix, mismatch precision/recall/F1, false-positive rate,
   the top-label baseline, temporal IoU, per-domain and per-condition results, a mismatch-score
   reliability table, and time and RAM per clip.

Inference results are cached in `eval/runs/cache/`, so tuning only re-runs the fusion step.

**Current status:** a 57-clip pilot set (19 matched, 19 audio-swap mismatches, 19 ambiguous)
built from openly licensed Wikimedia Commons videos has been evaluated. Full results, error
analysis and caveats are in [docs/evaluation.md](docs/evaluation.md). In short, on the 30-clip
held-out test split:

- Tuned EchoVision reaches macro F1 0.64 (95% CI 0.45-0.80). The top-label baseline reaches 0.63,
  so **there is no measurable difference** on this small set.
- With default thresholds, EchoVision wrongly flags 9.5% of non-mismatch clips, against 47.6% for
  the baseline. It catches 44% of the swaps.
- Labels are weak (picture checked, audio not listened to). The mismatches are synthetic audio swaps.
- This is a pilot, not a claim about arbitrary videos.

Measured on the dev laptop (i5-12450HX, CPU only): 15 s clips take about 5 s on average,
including Whisper `base` (peak worker RAM about 1 GB). With a fine-tuned Indic speech model, a 66 s
Hindi clip took 100 s in total (87 s of it speech-to-text), with about 2 GB peak RAM.

## Limitations

- YOLO detects objects (80 COCO classes), not actions. A visible person counts as a plausible
  source for any human sound. Lip-sync and dubbing of a visible speaker are not detected.
- Sounds whose source can't be detected visually (doors, tools, gunshots, insects, pigs) can never be flagged.
- Ontology weights, off-screen priors and thresholds are hypotheses until tuned on real data.
- Music, overlapping sources, noise, low light and compression reduce reliability. Quality issues
  are detected and lower the confidence.
- On the development machine, TensorFlow is blocked by Windows Application Control. YAMNet
  therefore runs as a PyTorch port. It produces the expected labels on Google's sample files but has
  not been compared numerically with the TensorFlow original.
- Speech-to-text was measured on 10 FLEURS read sentences per language (see docs/evaluation.md).
  Real videos with music, crowds or overlapping voices are worse: shayari spoken over music came out
  partly garbled even with the fine-tuned Hindi model. Malayalam, Bengali, Marathi and other Indian
  languages without a fine-tuned checkpoint fall back to the general model, which is weak for them.
  The PDF cannot shape complex scripts; the workspace and JSON show the exact text.
- Fine-tuned Indic models are about 970 MB each and need about 2 GB of RAM while running. On an
  8 GB machine, close other heavy apps before analysing long Indian-language clips.
- `faster-whisper` would be lighter, but its ctranslate2 DLL is also blocked by Application Control
  on the dev machine, so the PyTorch `openai-whisper` package is used.
- CLIP (optional in the blueprint) is not implemented.
- Ultralytics YOLO is AGPL-3.0, which matters if this project is ever distributed as closed source.
