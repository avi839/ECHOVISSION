# EchoVision: presentation study guide

This guide explains the whole project in the order you would present it: what the project is,
the technology, the architecture, how each part works, the API, the results, the limitations,
and the questions you are likely to be asked. Every number here was measured on your laptop
and comes from `docs/evaluation.md` or the code.

---

## 1. The project in 30 seconds

> "EchoVision checks whether the sound and the picture of a video agree. It analyses the audio and
> the video separately with pretrained AI models, lines up their events on one timeline, and a
> custom fusion engine labels every interval as **Consistent**, **Potential mismatch** or
> **Insufficient evidence**, together with the evidence behind each label. It also transcribes
> speech (including Hindi, Tamil, Telugu and Kannada), translates the transcript, and counts the
> objects in each part of the video. Everything runs locally on a laptop CPU."

Three points to stress:
1. **It flags, it does not prove.** It helps a person review a video. It never says a video is fake.
2. **It can abstain.** If the evidence is weak, it says "insufficient evidence" instead of guessing.
3. **It explains itself.** Every outcome shows the sounds, the objects, the scores and the reason.

### The problem it solves

A simple approach compares one sound label with one object for the whole clip, for example "car
horn" against "person", and calls that a mismatch. That approach fails because:
- it loses timing (the horn may only be at second 12)
- it ignores that many sounds and objects happen at once
- it treats off-screen sounds as mismatches (traffic you hear but don't see is normal)

EchoVision works on **many timestamped events per second**, and it models **off-screen sources**
and **uncertainty** explicitly.

---

## 2. Technology stack

| Layer | Technology | What it does here |
|---|---|---|
| Backend language | Python 3.10 | All analysis code |
| Web API | FastAPI + Uvicorn | REST endpoints, file upload, validation |
| Data validation | Pydantic v2 | Request/response schemas, settings |
| Media | FFmpeg / FFprobe | Inspect files, extract audio, sample frames |
| Image processing | OpenCV | Frame brightness/sharpness, drawing boxes on keyframes |
| ML framework | PyTorch 2.14 (CPU) | Runs every model |
| Object detection | Ultralytics **YOLO11n** | 80 COCO object classes per frame |
| Sound classification | **YAMNet** (my PyTorch port of Google's weights) | 521 AudioSet sound classes |
| Speech-to-text | **OpenAI Whisper** (`base` by default) | Transcript with timestamps |
| Indian-language speech | Whisper-small fine-tuned by IIT Madras (vasista22) | Hindi, Tamil, Telugu, Kannada |
| Translation | **Meta NLLB-200** distilled 600M via Hugging Face `transformers` | Transcript into 28 languages |
| Database | SQLite (WAL mode) | Jobs and reviewer feedback |
| Reports | ReportLab | PDF reports |
| Testing | Pytest (64 tests), Playwright + Edge (UI check) | Backend and UI verification |
| Frontend | React 19 + Vite | Single-page app |
| Styling / motion | Tailwind CSS 4, Framer Motion | Design and animations (style modelled on clickhouse.com) |
| Charts | Recharts | Sound confidence chart, outcome bar chart |
| Version control | Git | 3 commits on `main` |

### Why these choices (likely question)

- **FastAPI**: async file uploads, automatic validation with Pydantic, and free API docs at `/docs`.
- **YOLO11n ("nano")**: the smallest YOLO, about 2.6 million parameters and 5.4 MB. It is fast on CPU, which matters on an 8 GB laptop with no usable GPU.
- **YAMNet**: a small model (MobileNet, about 3.7 million parameters) trained on AudioSet, a dataset of 2 million YouTube clips. Its 521 labels are organised in a published ontology, which I use for the compatibility rules.
- **Whisper base**: a good balance of speed and accuracy on CPU (74 million parameters).
- **SQLite**: no server to install. It is enough for a single-user local app.
- **CPU only**: the Intel Arc GPU would need extra driver setup (OpenVINO or Intel's PyTorch build) that I could not verify, so everything runs on the CPU.

### A problem I solved: blocked libraries

On this Windows machine, an **Application Control security policy blocks some native DLLs**:
- **TensorFlow** was blocked, and YAMNet is a TensorFlow model. I **re-implemented YAMNet in PyTorch** and load Google's official weight file (`yamnet.h5`) into it. I checked it on Google's sample audio: the cat recording gives "Cat"/"Meow", and silence gives "Silence" with score 1.0.
- **ctranslate2** (needed by `faster-whisper`) was blocked, so I use the original PyTorch `openai-whisper`.
- **sentencepiece** was blocked, so for translation I use NLLB's `tokenizer.json`, which runs on the Rust `tokenizers` library instead.

This also means only one ML framework (PyTorch) is loaded, which saves RAM.

---

## 3. Architecture

```
 Browser (React, port 5173)
    │  /api requests are proxied by Vite
    ▼
 FastAPI server (port 8000) ── SQLite (jobs, feedback)
    │  1. validate upload  2. create job  3. return job_id immediately (HTTP 202)
    ▼
 Job queue thread (one job at a time)
    │  starts a separate process for each job
    ▼
 Worker process: python -m app.worker <job_id>
    1. FFprobe inspect + decode check
    2. Extract audio (16 kHz mono WAV)
    3. Sample frames (every 0.5 s)
    4. YAMNet  → sound events
    5. Whisper → transcript (only if speech was heard)
    6. YOLO    → object detections → visual events + object report
    7. Quality checks (brightness, blur, loudness, clipping)
    8. Align events into 1-second windows
    9. Fusion engine → outcome per window → merged segments
   10. Annotated keyframes, result.json, report.pdf, objects.pdf
    │
    ▼
 Browser polls GET /jobs/{id} every second, then loads /results
```

### Key design decisions

1. **The upload request never waits for the AI.** It returns a `job_id` straight away, and the frontend polls for progress. Long analyses do not time out.
2. **One worker process per job.** When the process ends, the operating system gets back all the model memory. A crash in a model cannot take down the API.
3. **One job at a time, one model at a time.** YAMNet is freed before Whisper loads, and Whisper before YOLO. Peak RAM stays around 0.5–1 GB normally and about 2 GB with an Indian-language model. Translations go through the same queue, so the 3 GB translation model never runs next to an analysis.
4. **Jobs survive restarts.** Queued jobs are re-queued on startup. Jobs that were running are marked failed with a clear message.

---

## 4. How each part works

### 4.1 Upload validation (`services/uploads.py`)

The server never trusts the file name. Checks, in order:
1. Extension allowed (`.mp4 .mov .avi .mkv .webm .m4v`).
2. Size limit enforced while streaming (200 MB), so a huge file is rejected without being fully saved.
3. **Magic bytes**: the first bytes must match a real video container (for example `ftyp` for MP4). A text file renamed to `.mp4` is rejected.
4. FFprobe must be able to parse the file.
5. FFmpeg must actually **decode the first frame**.
6. Duration (≤ 180 s) and resolution (≤ 4K) limits.
7. The file is saved under a **server-generated random name**, never the user's name.

FFmpeg is always called with argument lists (no shell) and timeouts.

### 4.2 Media preprocessing (`pipeline/media.py`)

- **Audio**: FFmpeg converts it to 16 kHz mono 16-bit WAV, the format YAMNet and Whisper expect.
  `aresample=async=1:first_pts=0` pads any gap, so sample number N is exactly at time N/16000 on the video's timeline.
- **Frames**: FFmpeg's `fps` filter takes one frame every 0.5 s (configurable), scaled to at most 640 px wide.
- **Sync**: FFprobe reports when the audio and video streams start. If the video starts later, the frame timestamps are shifted, so both modalities share one clock.

### 4.3 Sound analysis: YAMNet (`models/yamnet_torch.py`, `pipeline/audio_analyzer.py`)

How YAMNet works:
1. The waveform is cut into 25 ms frames every 10 ms.
2. Each frame becomes a **log-mel spectrogram** with 64 frequency bands (125–7500 Hz). Think of it as an image of the sound.
3. The spectrogram is cut into **patches of 0.96 s**, starting every **0.48 s** (they overlap by half).
4. Each patch goes through a **MobileNetV1** convolutional network.
5. Output per patch: **521 scores** between 0 and 1, one per sound class, using a sigmoid. Several sounds can be high at once ("Speech" and "Music" together).

From scores to events:
- A label becomes an **event** when its score is ≥ 0.15.
- Consecutive patches of the same label are joined into one event, and a one-patch gap is bridged so a flickering score doesn't split one bark into two events.
- Each event stores label, category, start, end, max score, mean score and source model.

### 4.4 Object detection: YOLO (`pipeline/visual_analyzer.py`)

- YOLO11n runs on every sampled frame and returns boxes with a class (80 COCO classes such as person, dog, car, laptop) and a confidence. Only detections with confidence ≥ 0.35 are kept.
- Detections of the same class in consecutive frames become one **visual event** (an "is present" interval). One missed frame is bridged.
- Every frame is saved with its boxes drawn on it. These are the annotated keyframes in the UI and PDF.

Important: **YOLO detects objects, not actions.** It can see a person, but not that the person is clapping or talking.

### 4.5 The compatibility ontology (`ontology_data/compatibility.json`, `pipeline/ontology.py`)

This is how the system knows "a bark fits a dog".

- I defined about **60 sound categories** (dog, cat, speech, car, music, door, ...). For each one:
  - **sources**: which YOLO classes can make that sound, each with a weight (dog → `dog: 1.0`; car → `car: 1.0, truck: 0.7, bus: 0.6`)
  - **off-screen prior**: how often that sound usually comes from something you can't see. Music 0.9, birds 0.8, speech 0.6, dog bark 0.3.
  - **kind**: *informative* (can support or contradict), *context* (usually ambient), or *non-informative* (silence, noise; ignored)
- **All 521 YAMNet classes are mapped automatically.** For each class, the code walks up Google's official AudioSet ontology graph and takes the nearest ancestor that I assigned to a category. For example, "Bow-wow" → parent "Dog" → category `dog`. A test checks that all 521 are covered.
- Some sounds have **no visible source class in COCO** (doors, gunshots, insects, pigs). They are marked "not visually groundable" and **can never cause a mismatch**, because the absence of a door in YOLO's output means nothing.

### 4.6 Alignment (`pipeline/alignment.py`)

- The timeline is cut into **1-second windows**.
- A window gets every audio event that overlaps it.
- It gets every visual event that overlaps it **widened by 0.5 s on each side** (the "tolerance"). This covers the gap between sampled frames, YAMNet's 0.96 s patch length, and small sync offsets.

### 4.7 The fusion engine (`pipeline/fusion.py`): the main custom contribution

For each window, and for each salient sound category *c*:

| Symbol | Meaning | How it is computed |
|---|---|---|
| s | salience: how strongly the sound is heard | average of the max and mean score of its best event; ignored if below 0.20 |
| u | visual support | best (compatibility weight × object confidence) over visible objects |
| p | off-screen chance | category prior, plus 0.35 if a street scene is visible (cars, traffic lights), plus more if a TV, laptop or phone is visible (screens can play any sound) |
| g | groundability | 1 if informative and has COCO sources; 0.5 if context; 0 if no COCO class can show it |
| V | visual strength | noisy-OR of all object confidences |
| **k** | **contradiction** | **s × (1 − u) × (1 − p) × g × V** |

Reading the formula: a contradiction is high only when the sound is loud (s), **nothing visible
explains it** (1 − u), **it is unlikely to be off-screen** (1 − p), **YOLO could have seen its source** (g),
and **the picture has clear detections** (V). If any of those is near zero, there is no contradiction.

Combining sounds:
- Sounds are grouped into **families** (human, animal, vehicle, nature, domestic), because AudioSet labels are correlated: "Bird" and "Animal" fire together. Inside a family the engine takes the **max**. Across families it uses **noisy-OR**: 1 − ∏(1 − kᵢ).
- A generic parent label ("Animal", "Vehicle") is skipped when a specific child ("Bird", "Car") is present.
- **Mismatch score M** = noisy-OR of contradictions. **Support score S** = noisy-OR of (s × u).
- **Quality penalty**: each detected issue (dark frames, blur, very quiet audio, clipping) multiplies M and S by 0.85.

Decision per window:

| Condition | Outcome |
|---|---|
| no audio track, nothing salient heard, or no objects detected | Insufficient evidence |
| M ≥ 0.45 and S < 0.30 | **Potential mismatch** |
| M ≥ 0.45 and S ≥ 0.30 (some sounds fit, others don't) | Insufficient evidence (conflicting) |
| S ≥ 0.30 | **Consistent** |
| anything else | Insufficient evidence |

Then consecutive windows with the same outcome are merged into **segments**, each with an
explanation sentence, the evidence, and reasons such as `possible_off_screen_source`.

**Whole video**: any flagged window → "Potential mismatch". At least 30% consistent windows and
no flags → "Consistent". Otherwise → "Insufficient evidence".

**Visible objects that make no sound never count against the video.** A dog does not have to bark.

The thresholds (0.45, 0.30, 0.20) are **starting hypotheses**. They are configurable in Settings
and were tuned on validation data (section 7).

### 4.8 Speech-to-text (`pipeline/speech_analyzer.py`)

- **Gated by YAMNet**: Whisper only runs if YAMNet heard "Speech" (score ≥ 0.30), and only on those regions (padded by 0.5 s). This saves time and avoids Whisper's known habit of inventing text on music or silence.
- **Language**: Whisper detects it, or the user picks it in Settings.
- **Hindi/Urdu**: spoken Hindi and Urdu sound almost the same, and Whisper often writes Hindi in Urdu script. Detected Urdu is written in Devanagari by default (a Settings option).
- **Indian languages**: for Hindi, Tamil, Telugu and Kannada the app switches to **Whisper-small fine-tuned by IIT Madras** (Apache-2.0 licence). I convert their Hugging Face weights into openai-whisper format and check every tensor name and shape. Those models don't output timestamps, so the speech is cut into chunks of at most 10 s at the quietest moments.
- **Quality flags per line**: low confidence, possibly not speech, repetitive text (hallucination loop), spoken over music, wrong script.
- The transcript is **evidence only**. It does not change the outcome.

### 4.9 Object report (`pipeline/object_report.py`)

- Counts YOLO detections per class in every sampled frame.
- Smooths the counts with a **3-frame median**, so one missed or false detection doesn't create a fake change.
- Splits the video into **intervals**: a new one starts when an object appears, leaves, or its count changes. Intervals under 1 s are merged.
- Per interval: counts ("4 person, 1 sports ball"), what is **new**, **gone** and **changed** ("person 3→4"), and an annotated keyframe.
- Per class: **max visible at once**, time present, first and last seen.
- Honest limit: there is **no tracking**, so the same person in two intervals is not recognised as one individual. "Max at once" is a lower bound on distinct objects, not a unique count.

### 4.10 Translation (`pipeline/translator.py`, `translate_worker.py`)

- **NLLB-200** ("No Language Left Behind") from Meta. One model covers 200 languages. I expose 28.
- Requested from the workspace, then run in its own worker process through the same queue.
- Beam search (4 beams) with repetition controls, because the first test got stuck repeating "சரி. சரி. சரி.". Lines that still look like a loop are flagged.
- **Licence: CC-BY-NC-4.0, non-commercial only.** Fine for an academic project.

### 4.11 Reports (`reports/`)

- **Main PDF**: overall outcome, media info, segment table, evidence per flagged/uncertain segment with keyframes, transcript, translations, object summary, limitations.
- **Object PDF**: object table and one row per interval with its keyframe.
- **JSON**: everything (events, windows, transcript, object report, timings, models used).

---

## 5. Embeddings and vectors (expect this question)

Answer honestly:

> "The decision logic does **not** use embeddings or a vector database. Compatibility between a
> sound and an object comes from a **knowledge-based ontology** built on Google's AudioSet
> hierarchy, so every decision can be explained in plain words."

Where embeddings do exist inside the models:
- **YAMNet** produces a **1024-dimensional embedding** per 0.96 s patch (the layer before the 521 scores). My port returns it, but the pipeline currently uses only the 521 class scores.
- **Whisper** and **NLLB** are encoder–decoder Transformers. Their encoders turn audio or text into sequences of vectors (hidden states), which the decoders turn into text. These are internal to the models.
- **YOLO** has internal feature maps, which are not exposed.
- **CLIP** (image–text embeddings) was optional in the blueprint and is **not implemented**.

Why no embeddings for the decision: an embedding similarity of 0.62 between "barking" and a frame
is hard to explain to a reviewer. "Bark needs a dog; no dog is visible; barks are rarely off-screen" is easy to explain.

Possible future work: use YAMNet embeddings or CLIP image–text similarity as an extra support signal.

---

## 6. API reference

Base URL: `http://127.0.0.1:8000/api/v1`. Interactive docs: `http://127.0.0.1:8000/docs`.

| Method | Endpoint | What it does |
|---|---|---|
| GET | `/health` | Checks FFmpeg, model files, queue length |
| GET | `/config` | Default options, allowed ranges, upload limits, languages |
| POST | `/videos` | Upload (multipart `file` + optional `options` JSON) → **202** with `job_id` |
| GET | `/jobs` | List jobs |
| GET | `/jobs/{id}` | Status, current stage, progress 0–1, error |
| GET | `/jobs/{id}/results` | Full result: segments, windows, events, transcript, object report |
| GET | `/jobs/{id}/report?format=pdf\|json\|objects` | Download main PDF, JSON, or object PDF |
| GET | `/jobs/{id}/video` | The uploaded video, for the player |
| GET | `/jobs/{id}/frames/{name}` | An annotated keyframe |
| POST / GET | `/jobs/{id}/feedback` | Reviewer marks a segment useful / incorrect / unsure |
| GET | `/translation/languages` | Target languages and whether the model is downloaded |
| POST / GET | `/jobs/{id}/translations` | Request a translation (`{"target":"ta"}`) / get its status and text |
| DELETE | `/jobs/{id}` | Delete the job, its video and all results |

Error codes: 415 wrong file type, 413 too large, 422 invalid or undecodable, 404 not found, 409 not ready yet.

Job IDs must be 32 hex characters and frame names must match `f_000001.jpg`, which blocks
path-traversal attacks like `../../etc`.

### Database (`db.py`)

- `jobs`: id, original file name, stored path, status, stage, progress, error, options, media info, outcome, duration, timestamps
- `feedback`: id, job id, segment index, verdict, comment, timestamp

WAL mode lets the API and the worker write at the same time. Feedback is stored for later dataset
review; it is **never used to retrain models automatically** (as the blueprint required).

---

## 7. Evaluation and results

### Dataset I built

- **50 real, openly licensed videos** from Wikimedia Commons (CC BY, CC BY-SA, CC0, public domain), each cut to at most 15 s. Licence, author and source page are recorded for every clip.
- I reviewed contact sheets (4 frames per clip) and **removed 12** that were wrong (for example a chemistry demo called "barking dog", a cartoon turtle for "duck", graphic content).
- **19 mismatches** were created by swapping in audio from a clip of a different domain.
- Total **57 clips**: 19 matched, 19 mismatched, 19 ambiguous. Split into **27 validation** and **30 test**, with no source clip in both.
- Thresholds were tuned **only on validation**. Results are reported on the **held-out test** set.

### Results on the 30 test clips

| Metric | EchoVision default | EchoVision tuned | Simple baseline |
|---|---|---|---|
| Accuracy | 0.60 | **0.67** | 0.63 |
| Macro F1 | 0.56 | **0.64** | 0.63 |
| False-positive rate (normal clips wrongly flagged) | **0.10** | 0.38 | 0.48 |
| Mismatch recall (swaps caught) | 0.44 | 0.89 | 1.00 |
| Temporal IoU (finds the right time) | 0.14 | **0.54** | n/a |

The baseline compares the single top sound with the single top object for the whole clip.

How to explain this honestly:
- On 30 clips, **EchoVision is not measurably better than the baseline on macro F1**. The 95% confidence intervals overlap (0.45–0.80 vs 0.42–0.80).
- Its real strength is **caution**: with default thresholds it wrongly flags 10% of normal clips; the baseline flags 48%.
- It **localises** mismatches in time; the baseline can't.
- Main error cause: the **sound classifier confuses similar sounds** (steam hiss → "cat hiss", jet engine → "truck").

### Speech-to-text (FLEURS test set, 10 sentences per language, word error rate, lower is better)

| Language | Whisper base | Whisper small | Fine-tuned model |
|---|---|---|---|
| English | 9.4% | 6.6% | n/a |
| Hindi | 107% | 68% | **13.9%** |
| Tamil | 98% | 91% | **25.8%** |
| Telugu | 127% | 101% | **34.9%** |
| Kannada | 142% | 111% | not finished measuring |

(Above 100% means more wrong words than the sentence has words.)

On your real Hindi clip, the general model wrote Urdu-script nonsense. The fine-tuned model gave
readable Devanagari. The shayari spoken over music was still partly wrong.

### Speed and memory (i5-12450HX, CPU)

- 15 s clip: about 5 s total, peak RAM about 1 GB.
- 66 s Hindi clip with the fine-tuned speech model: 100 s total (87 s of it speech-to-text), about 2 GB RAM.
- Translation of 8 lines: about 16–24 s after a 13 s model load, about 3 GB RAM.

---

## 8. Limitations (say these before someone else does)

1. **No lip-sync check.** YOLO sees "person", which explains any speech. Speech dubbed onto a different visible speaker is judged consistent.
2. **Sound label confusions** cause most false flags.
3. **Small, weakly labelled pilot.** I checked the pictures but did not listen to every clip. The mismatches are artificial swaps, which are easier than real edits.
4. **Off-screen priors and weights are hand-set**, then tuned on 27 clips.
5. **No object tracking**, so counts are per frame.
6. **Only 80 COCO object classes** and **521 sound classes**. Anything else is reported as uncertain, not guessed.
7. **Translation quality is spot-checked only**, and the NLLB licence is non-commercial.
8. **The YAMNet port** gives the expected labels on Google's samples but wasn't compared number-for-number with TensorFlow (TensorFlow can't run on this machine).

---

## 9. Code map (where to point if asked "show me the code")

| File | Lines | Role |
|---|---|---|
| `backend/app/pipeline/fusion.py` | 333 | **The fusion engine: the main custom contribution** |
| `backend/app/pipeline/runner.py` | 353 | Runs all pipeline steps in order |
| `backend/app/models/yamnet_torch.py` | 217 | YAMNet re-implemented in PyTorch |
| `backend/app/ontology_data/compatibility.json` | | Sound → object compatibility rules |
| `backend/app/pipeline/ontology.py` | 158 | Maps 521 YAMNet classes via the AudioSet graph |
| `backend/app/pipeline/alignment.py` | 59 | Windows and tolerance |
| `backend/app/pipeline/speech_analyzer.py` | 244 | Whisper, script checks, chunking |
| `backend/app/models/indic_whisper.py` | 114 | Converts fine-tuned Indian-language models |
| `backend/app/pipeline/object_report.py` | 159 | Object counts and intervals |
| `backend/app/pipeline/translator.py` | 148 | NLLB translation |
| `backend/app/api/routes.py` | 291 | All REST endpoints |
| `backend/app/services/uploads.py` | 64 | Upload security checks |
| `backend/app/services/job_queue.py` | 118 | One-at-a-time worker queue |
| `frontend/src/pages/JobPage.jsx` | 172 | The investigation workspace |
| `frontend/src/components/Timeline.jsx` | 108 | Clickable event timeline |
| `frontend/src/components/EvidenceInspector.jsx` | 202 | Evidence for a selected interval |
| `eval/run_eval.py`, `tune_thresholds.py` | | Evaluation and tuning |

---

## 10. Demo script (5 minutes)

1. Start both servers (see "Run" below). Open http://127.0.0.1:5173. Show the **Overview** page: the hero animation, the capability grid and the scrolling label marquee.
2. Go to **Analyse** and upload `eval/samples/bus_cat.mp4` (bus picture with a cat meowing). Show the live stage list while it processes.
3. In the workspace: the outcome is **Potential mismatch** (badge at the top and red bar on the timeline). In the evidence panel on the right, show the **Mismatch** score and the **"How each sound was judged"** table: Meow has 0% visual support and a 56% conflict. The written explanation ("'Meow' has no compatible visible source. Visible: bus, person.") is in the **PDF** report.
4. Upload your **Hindi video**. Show:
   - the transcript in Devanagari, with a note that the fine-tuned Hindi model was used
   - **Translate to Tamil** (or English): the lines appear under the original
   - the **Objects** panel: "person, max 7 at once", the interval cards with new/gone/changed, and click a card to seek the video
5. Download the **PDF** and the **Object report PDF**.
6. Open **Settings**: the thresholds are adjustable, and the speech options.
7. End with the results table and the limitations.

Backup if live analysis is slow: open an already completed job from **Reports**.

### Run

Terminal 1:
```powershell
cd D:\EchoVision_Multimedia_analysis\backend
.\run.ps1
```
Terminal 2:
```powershell
cd D:\EchoVision_Multimedia_analysis\frontend
npm run dev
```
Then open http://127.0.0.1:5173. Close heavy apps first; translation needs about 3 GB of RAM.

---

## 11. Likely questions and answers

**Q: Is this a deepfake detector?**
No. It checks whether sound and picture are compatible. It flags intervals for a human to review and never claims a video is fake or real.

**Q: What is your own contribution, since the models are pretrained?**
The fusion engine and the compatibility ontology (the formula, families, off-screen priors, groundability, abstention), the timeline alignment, the YAMNet PyTorch port, the Indic model conversion, the object interval report, the evaluation dataset and tooling, and the full application around it.

**Q: Did you train any model?**
No. All models are pretrained. I tuned the fusion thresholds on a validation set. Training would need a large labelled audio-visual dataset and a GPU.

**Q: How do you handle a sound coming from off-screen?**
Each sound category has an off-screen prior (music 0.9, traffic 0.8, dog bark 0.3). It is raised when a street scene or a screen is visible. A high prior pushes the contradiction score toward zero, so the system says "insufficient evidence" instead of "mismatch".

**Q: Why three outcomes instead of yes/no?**
Forcing a yes/no answer on weak evidence creates false accusations. Abstaining is safer and more honest, and the blueprint required it.

**Q: What is noisy-OR?**
A way to combine several independent pieces of evidence: P = 1 − ∏(1 − pᵢ). If any one piece is strong, the result is strong. I use max inside a family of correlated labels so the same evidence isn't counted twice.

**Q: How accurate is it?**
On a 30-clip held-out test set: accuracy 0.67 and macro F1 0.64, similar to a simple baseline. Its false-positive rate is much lower (10% vs 48% with default thresholds), and it locates the mismatch in time. It's a pilot; I don't claim accuracy on arbitrary videos.

**Q: Why not use a GPU?**
The laptop has an Intel Arc GPU. PyTorch's default build supports NVIDIA (CUDA), not Intel Arc. Intel support needs OpenVINO or Intel's PyTorch build, which I didn't set up. CPU is enough for short clips.

**Q: How do you prevent data leakage in evaluation?**
Splits are assigned per source recording, each audio swap stays in its video donor's split, and a script checks that no source appears in two splits. Tuning uses only validation; the test set is used once at the end.

**Q: How is the data kept private?**
Everything runs locally. Nothing is sent to external services. Files are stored under random names, auto-deleted after 7 days, and can be deleted at any time.

**Q: Why does Hindi come out in Urdu script with normal Whisper?**
Spoken Hindi and Urdu are nearly the same language, and Whisper's training data mixes them. I map Urdu to Devanagari (configurable) and use a model fine-tuned on Hindi.

**Q: Can it count unique people?**
It counts people visible at the same moment. It doesn't track individuals between frames, so it can't tell if the person at second 5 is the same one at second 40.

**Q: What would you improve next?**
A larger, audio-verified dataset with real (not swapped) mismatches; a confusion-aware ontology for similar sounds; lip-sync detection for visible speakers; object tracking; using YAMNet or CLIP embeddings as an extra signal; GPU support.

**Q: What does the blueprint ask for that is not done?**
CLIP semantic support (optional) is not implemented, and the dataset is 57 clips rather than the 60-clip pilot target, with weak labels. Everything in the "must implement" list is done.
