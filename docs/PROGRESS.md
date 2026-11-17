# EchoVision build progress

## Status (2026-11-17, end of session)

Done:
- Core pipeline, API, reports, ClickHouse-style frontend, local Whisper speech-to-text.
- Git repository (`main`). The initial commit plus a commit for the evaluation and Indic work.
- Pilot evaluation on 57 real Wikimedia Commons clips. Threshold tuning on val, results on the
  held-out test split, bootstrap CIs and error analysis are in `docs/evaluation.md`.
- Indian-language speech-to-text: fine-tuned Whisper-small models for Hindi, Tamil, Telugu and
  Kannada (vasista22, Apache-2.0), Hindi/Urdu script handling and a `wrong_script` flag.
  The user's Hindi clip went from Urdu-script garbage to readable Devanagari.
- 55 backend tests pass. The frontend builds.

Still open (next session):
1. The FLEURS test benchmark for the Telugu and Kannada fine-tuned models was still running.
   When `eval/runs/stt_report_test.json` exists, copy the te/kn rows into docs/evaluation.md.
2. Re-run `scripts/ui-check` to screenshot the new Settings options and transcript notes.
   They build, but I have not checked them in the browser.
3. Known model weaknesses, documented and not fixed:
   - audio label confusions (steam hiss vs. cat hiss, jet engine vs. truck) cause most false flags
   - lip-sync (speech swapped onto another visible speaker) is not detected
   - pilot labels are visual-only reviewed, and the mismatches are synthetic swaps
   - test set has 30 clips; EchoVision is not measurably better than the baseline on macro F1
4. Possible next improvements (must be designed on val, then tested on a NEW test set):
   a confusion-aware ontology; more and audio-verified clips; natural (non-swap) mismatches.
