# EchoVision build progress

## Status (2026-11-17)
- Core MVP: backend pipeline, API, worker/queue, PDF/JSON reports, feedback, retention. Done.
- Speech-to-text (Whisper, local, CPU). Done and checked in the browser:
  - transcript panel, per-segment speech text in the inspector, Settings options, PDF transcript table
  - known TTS sentence transcribed word for word
  - a real clip with music gave readable text with word errors
- Frontend redesign modelled on clickhouse.com (dark warm palette, yellow accent, bold hero, animated
  bars, scroll reveals, capability grid with cursor spotlight, label marquee, count-up stats, yellow step
  cards, sliding nav underline, page transitions, striped progress bars). Pages checked with
  `scripts/ui-check` (headless Edge): no console errors on any page, desktop and 390 px mobile.
- 50 backend tests pass. The frontend builds.
- Fix: a quality issue in one window no longer labels a whole merged segment
  (for example "audio is very quiet" on a normal speech clip).

## Environment notes
- Windows Application Control blocks TensorFlow and ctranslate2 DLLs. YAMNet runs as a PyTorch port,
  and Whisper uses openai-whisper (PyTorch).
- CPU only. One worker subprocess per job, one model in memory at a time.
  Peak worker RAM on the speech clip was about 680 MB.

## Not done yet
- Real dataset collection (blueprint pilot: 20 matched / 20 mismatched / 20 ambiguous), threshold
  tuning on val, held-out test results. There are no accuracy claims until this is done.
- Speech-to-text on Tamil/Hindi or other Indian languages (untested).
- CLIP (optional). Lip-sync detection (out of scope for YOLO).
- Numerical comparison of the YAMNet port against TensorFlow (needs a machine where TF runs).
- Git repository not initialised (awaiting user decision).
