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
- Speech-to-text with Whisper, run locally. By default it only runs when YAMNet hears speech, and only on
  those regions. Lines get Whisper's own confidence signals and are flagged when they are low-confidence,
  possibly not speech, repetitive, or spoken over loud music. The transcript is evidence only and never
  changes the outcome. Language (auto or one of about 100), model size and translate-to-English are set in Settings.
- Workspace: video player, time-synced transcript (click a line to seek), clickable outcome/audio/visual timeline that seeks the video,
  evidence inspector (annotated keyframe, per-sound judgement table, uncertainty reasons, quality),
  audio confidence chart, and reviewer feedback (stored only, never used to retrain automatically).
- PDF and JSON reports, job deletion, and a retention policy (default 7 days, `backend/.env`).
- One job runs at a time in its own worker process, which keeps memory bounded on 8 GB RAM.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/videos` | multipart `file` + optional `options` JSON → 202 with `job_id` |
| GET | `/api/v1/jobs`, `/api/v1/jobs/{id}` | list jobs / job status, stage, progress |
| GET | `/api/v1/jobs/{id}/results` | segments, windows, events, evidence |
| GET | `/api/v1/jobs/{id}/report?format=pdf\|json` | report download |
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

**Current status:** the pipeline has only been run on four synthetic smoke-test clips
(`eval/samples/`, still images with swapped audio). All four were classified correctly, but that
says nothing about real-world accuracy. The blueprint's pilot dataset (60 clips) has not been collected yet.

Measured on the dev laptop (i5-12450HX, CPU only), for 4-7 s clips at the default 0.5 s frame
interval: about 1.6-3.5 s per clip and 350-510 MB peak worker RAM. Most of that time is YOLO.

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
- Speech-to-text accuracy has not been measured. A synthetic English sentence came back word for word;
  on a real clip with background music the `base` model produced "virtual trion with Fidik" for what was
  likely "virtual try-on with <brand>". Expect word errors with music, accents, overlapping voices and
  non-English speech (Tamil, Hindi and other Indian languages are untested). The PDF cannot shape
  complex scripts; the workspace and JSON show the exact text.
- `faster-whisper` would be lighter, but its ctranslate2 DLL is also blocked by Application Control
  on the dev machine, so the PyTorch `openai-whisper` package is used.
- CLIP (optional in the blueprint) is not implemented.
- Ultralytics YOLO is AGPL-3.0, which matters if this project is ever distributed as closed source.
