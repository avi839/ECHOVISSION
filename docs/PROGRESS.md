# EchoVision build progress

## Status (2026-11-17)

Done and checked end to end through the running servers:
- Core pipeline, API, reports, ClickHouse-style frontend.
- Speech-to-text, including fine-tuned Indian-language models (hi, ta, te, kn) and Hindi/Urdu script handling.
- Object report: counts per class, intervals with new, gone and changed objects, and annotated
  keyframes. Shown in the workspace, as counts (×N) in the evidence inspector, as a separate PDF,
  in the full PDF and in the JSON.
- On-demand transcript translation into 28 languages (NLLB-200 600M, local). Translated lines are
  shown under the originals and added to the PDF.
- Pilot evaluation (57 Commons clips) and the FLEURS speech benchmark: `docs/evaluation.md`.
- 64 backend tests pass. The frontend builds. `scripts/ui-check` found no console errors on any page.
- Git: `main` branch.

Open:
- The Kannada fine-tuned model's FLEURS row was still running when this was written
  (`eval/runs/stt_log_test.txt`).
- Translation quality is spot-checked only (no chrF++ benchmark).
- Known weaknesses are listed in README "Limitations" and in docs/evaluation.md:
  - audio label confusions
  - no lip-sync check
  - weak pilot labels
  - no object tracking
  - NLLB licence is non-commercial
