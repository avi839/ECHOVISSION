"""Builds docs/EchoVision_Project_Report.docx (python-docx).

Run from the repository root:  backend\\.venv\\Scripts\\python docs\\report\\build_report.py
Screenshots come from docs/screenshots (scripts/ui-check/report_shots.mjs) and the
diagrams from docs/report/diagrams.py. Code excerpts are read from the real source
files, so they always match the code.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "EchoVision_Project_Report.docx"
INK = RGBColor(0x1C, 0x1C, 0x1A)
MUTED = RGBColor(0x55, 0x55, 0x4F)
ACCENT_HEX = "FAFF69"
MAX_W_IN = 6.6
MAX_H_IN = 8.6

doc = Document()
fig_no = 0
tab_no = 0


# ----------------------------------------------------------------------------- helpers
def shade(element, hex_fill: str) -> None:
    pr = element.get_or_add_tcPr() if hasattr(element, "get_or_add_tcPr") else element.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    pr.append(shd)


def field(paragraph, instr: str, placeholder: str = "") -> None:
    run = paragraph.add_run()
    for kind, text in (("begin", None), ("instr", instr), ("separate", None), ("text", placeholder), ("end", None)):
        if kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        elif kind == "text":
            el = OxmlElement("w:t")
            el.text = text
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        run._r.append(el)


def h1(text):
    doc.add_heading(text, level=1)


def h2(text):
    doc.add_heading(text, level=2)


def h3(text):
    doc.add_heading(text, level=3)


def para(text="", bold_lead: str | None = None, italic=False, size=None, align=None, color=None):
    p = doc.add_paragraph()
    if bold_lead:
        r = p.add_run(bold_lead)
        r.bold = True
    r = p.add_run(text)
    r.italic = italic
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    if align:
        p.alignment = align
    return p


def bullets(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        if isinstance(it, tuple):
            p.add_run(it[0]).bold = True
            p.add_run(it[1])
        else:
            p.add_run(it)


def numbered(items):
    bullets(items, style="List Number")


def table(header, rows, widths=None, caption=None, font=9.5):
    global tab_no
    if caption:
        tab_no += 1
        cp = doc.add_paragraph(style="Caption")
        cp.add_run(f"Table {tab_no}: {caption}")
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold = True
        r.font.size = Pt(font)
        shade(c._tc, ACCENT_HEX)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v))
            r.font.size = Pt(font)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def figure(name, caption, width_in=None, explain=None):
    global fig_no
    path = SHOTS / name
    if not path.exists():
        raise FileNotFoundError(path)
    with Image.open(path) as im:
        w, h = im.size
    wi = width_in or min(MAX_W_IN, w / 135)
    if wi * h / w > MAX_H_IN:
        wi = MAX_H_IN * w / h
    doc.add_picture(str(path), width=Inches(wi))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    fig_no += 1
    cp = doc.add_paragraph(style="Caption")
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.add_run(f"Figure {fig_no}: {caption}")
    if explain:
        if isinstance(explain, str):
            para(explain)
        else:
            bullets(explain)


def code(text, title=None):
    if title:
        p = doc.add_paragraph()
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(9)
        r.font.color.rgb = MUTED
    for line in text.rstrip("\n").split("\n"):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        shade(p._p, "F2F2EE")
        r = p.add_run(line if line else " ")
        r.font.name = "Consolas"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        r.font.size = Pt(8.5)
    doc.add_paragraph()


def snippet(rel, marker, n):
    lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
    for i, ln in enumerate(lines):
        if marker in ln:
            block = lines[i:i + n]
            indent = min((len(x) - len(x.lstrip()) for x in block if x.strip()), default=0)
            return "\n".join(x[indent:] for x in block)
    raise ValueError(f"marker not found in {rel}: {marker}")


def loc(rel):
    return len((ROOT / rel).read_text(encoding="utf-8").splitlines())


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# ----------------------------------------------------------------------------- styles / page
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(2.0))
sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.15
for lvl, size in ((1, 18), (2, 14), (3, 12)):
    st = doc.styles[f"Heading {lvl}"]
    st.font.name = "Calibri"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = INK
    st.paragraph_format.space_before = Pt(18 if lvl == 1 else 12)
    st.paragraph_format.space_after = Pt(6)
doc.styles["Caption"].font.size = Pt(9)
doc.styles["Caption"].font.color.rgb = MUTED

# footer: page numbers
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run("EchoVision project report  ·  page ")
r.font.size = Pt(8.5)
r.font.color.rgb = MUTED
field(fp, "PAGE", "1")

# ----------------------------------------------------------------------------- title page
for _ in range(5):
    doc.add_paragraph()
p = para("ECHOVISION", size=40, align=WD_ALIGN_PARAGRAPH.CENTER)
p.runs[0].bold = True
para("An Explainable Open-World Audio-Visual Reality Mismatch Detection System", size=16,
     align=WD_ALIGN_PARAGRAPH.CENTER, color=MUTED)
doc.add_paragraph()
para("Project Report", size=20, align=WD_ALIGN_PARAGRAPH.CENTER).runs[0].bold = True
para("Python AI backend  ·  React frontend  ·  Explainable multimodal analysis", size=11,
     align=WD_ALIGN_PARAGRAPH.CENTER, color=MUTED)
for _ in range(6):
    doc.add_paragraph()
for label in ("Submitted by", "Register number", "Department / Institution", "Guide"):
    para(f"{label}:  ______________________________", align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_paragraph()
para(date.today().strftime("%B %Y"), align=WD_ALIGN_PARAGRAPH.CENTER, color=MUTED)
page_break()

# ----------------------------------------------------------------------------- contents
h1("Contents")
p = doc.add_paragraph()
field(p, 'TOC \\o "1-2" \\h \\z \\u', "Right-click here and choose Update Field to build the table of contents.")
page_break()

# ============================================================================= 1 Overview
h1("1. Project overview")
para("EchoVision checks whether the sound and the picture of a video agree. It analyses the audio "
     "track and the video frames separately with pretrained AI models, places every detected event "
     "on one shared timeline, and a custom fusion engine then labels each interval of the video with "
     "one of three outcomes, together with the evidence behind it:")
bullets([("Consistent: ", "the sounds heard are compatible with what is visible (for example, a bark while a dog is on screen)."),
         ("Potential mismatch: ", "a clear sound has no compatible visible source and is unlikely to come from off-screen "
                                  "(for example, a cat meowing over a street scene with a bus and people)."),
         ("Insufficient evidence / needs review: ", "the evidence is weak, ambient, conflicting, or the source could "
                                                    "plausibly be off-screen, so the system does not guess.")])
para("Besides the consistency check, EchoVision transcribes speech (including Hindi, Tamil, Telugu and "
     "Kannada with language-specific models), translates the transcript into 28 languages, and produces "
     "an object inventory that counts how many of each object are visible in each part of the video. "
     "Results are shown in an interactive web workspace and exported as PDF and JSON reports. "
     "Everything runs locally on a laptop CPU, so no video leaves the machine.")

h2("1.1 Problem statement")
para("Simple audio-visual checks compare one dominant sound label with one detected object for the whole "
     "clip. That approach loses timing (a horn may only occur at second 12), ignores the fact that several "
     "sounds and objects occur at once, and wrongly flags normal off-screen sounds such as traffic or "
     "background music. Reviewers who need to check whether a clip's audio has been replaced, dubbed or "
     "edited currently do this by watching and listening manually, which is slow and does not scale.")

h2("1.2 Objectives")
numbered([
    "Accept common video formats and validate uploads safely.",
    "Extract timestamped frames and audio, and detect objects and sound events in them.",
    "Represent many audio and visual events per time window, each with confidence and provenance.",
    "Align events in time and judge their compatibility with an explainable, custom fusion engine.",
    "Abstain with 'insufficient evidence' instead of forcing a yes/no answer.",
    "Present the evidence in an interactive dashboard and export PDF/JSON reports.",
    "Add speech-to-text, translation and object counting as supporting evidence.",
    "Evaluate honestly on real, openly licensed clips with a held-out test split.",
])

h2("1.3 Key features at a glance")
table(["Feature", "What the user gets"], [
    ["Safe upload", "Extension, size, magic-byte, FFprobe and real-decode checks; server-generated file names"],
    ["Sound events", "521 AudioSet sound classes every 0.48 s (YAMNet)"],
    ["Object detection", "80 COCO object classes on frames sampled every 0.5 s (YOLO11n), annotated keyframes"],
    ["Fusion engine", "Per-second outcome with mismatch/support scores, off-screen reasoning and uncertainty reasons"],
    ["Speech-to-text", "Local Whisper; fine-tuned models for Hindi, Tamil, Telugu, Kannada; quality flags per line"],
    ["Translation", "Transcript into 28 languages with Meta NLLB-200, shown under each original line"],
    ["Object report", "Max visible at once per object, intervals with new / gone / changed objects, keyframes"],
    ["Reports", "Main PDF, separate object-report PDF, full JSON export"],
    ["Privacy", "Local processing, 7-day retention, delete at any time"],
], widths=[4.2, 12.6], caption="Main features")
page_break()

# ============================================================================= 2 Tech stack
h1("2. Technology stack")
h2("2.1 Backend and infrastructure")
table(["Layer", "Technology", "Role in EchoVision"], [
    ["Language", "Python 3.10", "All analysis code"],
    ["Web API", "FastAPI + Uvicorn", "REST endpoints, multipart upload, request validation, auto API docs"],
    ["Schemas / settings", "Pydantic v2, pydantic-settings", "Typed results, validated per-job options, .env configuration"],
    ["Media", "FFmpeg / FFprobe 8.1", "Inspect containers, decode check, extract 16 kHz audio, sample frames, thumbnails"],
    ["Image processing", "OpenCV", "Brightness/sharpness checks, drawing detection boxes on keyframes"],
    ["ML runtime", "PyTorch 2.14 (CPU)", "Runs every model (one framework only, to save RAM)"],
    ["Database", "SQLite (WAL mode)", "Jobs and reviewer feedback; safe concurrent writes from API and worker"],
    ["Reports", "ReportLab", "PDF reports with Unicode fonts for Indian scripts"],
    ["Testing", "Pytest (65 tests), Playwright + Edge", "Backend unit/integration tests, browser UI checks"],
    ["Version control", "Git", "Full project history"],
], widths=[3.3, 4.6, 8.9], caption="Backend technologies")

h2("2.2 AI models")
table(["Model", "Task", "Size", "Licence"], [
    ["Ultralytics YOLO11n", "Object detection, 80 COCO classes", "≈2.6 M parameters, 5.4 MB", "AGPL-3.0"],
    ["YAMNet (Google), own PyTorch port", "Sound-event classification, 521 AudioSet classes", "≈3.7 M parameters, 15 MB", "Apache-2.0"],
    ["OpenAI Whisper base", "Speech-to-text, ~100 languages", "74 M parameters, 139 MB", "MIT"],
    ["Whisper-small fine-tuned (vasista22, IIT Madras)", "Hindi, Tamil, Telugu, Kannada speech", "≈242 M parameters, ≈970 MB each", "Apache-2.0"],
    ["Meta NLLB-200 distilled 600M", "Transcript translation", "600 M parameters, 2.3 GB", "CC-BY-NC-4.0"],
], widths=[4.6, 5.2, 3.8, 3.2], caption="Pretrained models")
para("No model was trained from scratch. The project's contribution is in how the models are combined, "
     "aligned and judged (sections 4 and 5).")

h2("2.3 Frontend")
table(["Technology", "Role"], [
    ["React 19", "Single-page application, component-based UI"],
    ["Vite 8", "Development server with API proxy, production build, code splitting"],
    ["React Router 7", "Pages: Overview, Analyse, Job workspace, Reports, Settings"],
    ["Tailwind CSS 4", "Design system (warm dark palette, single yellow accent), modelled on clickhouse.com"],
    ["Framer Motion", "Page transitions, scroll reveals, card hover, collapse/expand animations"],
    ["HTML5 Canvas", "Animated sound-wave hero background"],
    ["Recharts", "Sound-confidence line chart and outcome bar chart"],
    ["lucide-react", "Icons"],
    ["Inter (bundled)", "Typeface, works offline"],
], widths=[4.2, 12.6], caption="Frontend technologies")

h2("2.4 Engineering constraint: blocked native libraries")
para("The development laptop (Intel i5-12450HX, 8 GB RAM, Intel Arc A530) runs Windows with an "
     "application-control policy (Smart App Control) that blocks unsigned native DLLs. During the project "
     "it blocked TensorFlow, ctranslate2 (faster-whisper), sentencepiece, numba and finally PyTorch itself. "
     "The project was adapted instead of abandoning those features:")
bullets([("TensorFlow blocked: ", "YAMNet was re-implemented in PyTorch and loads Google's official yamnet.h5 weights."),
         ("ctranslate2 blocked: ", "the original PyTorch openai-whisper package is used instead of faster-whisper."),
         ("sentencepiece blocked: ", "NLLB is loaded with its tokenizer.json through the Rust 'tokenizers' library."),
         ("numba blocked: ", "a safe importer replaces numba with a no-op stand-in; Whisper only needs it for unused word timestamps."),
         ("PyTorch blocked: ", "resolved by turning Smart App Control off, since every model depends on PyTorch.")])
page_break()

# ============================================================================= 3 Architecture
h1("3. System architecture")
figure("00_architecture.png", "System architecture", width_in=6.6)
para("The browser talks only to the FastAPI server. An upload is validated, stored under a random name, "
     "recorded as a job in SQLite, and the API immediately answers with a job_id (HTTP 202). A background "
     "queue thread runs one job at a time in a separate worker process, which executes the ten-step "
     "pipeline and writes result.json, two PDFs and annotated keyframes. The browser polls the job status "
     "every second and loads the results when the job is complete. Translations are queued through the "
     "same single slot and run in their own process.")
h2("3.1 Key design decisions")
table(["Decision", "Reason"], [
    ["Upload returns a job_id immediately", "Long analyses never time out an HTTP request; the UI shows live progress"],
    ["One worker process per job", "All model memory is returned to the OS when the job ends; a model crash cannot take the API down"],
    ["One job and one model in memory at a time", "Keeps peak RAM at about 0.5-1 GB (≈2 GB with an Indic speech model) on an 8 GB laptop"],
    ["Translations share the queue", "The 3 GB translation model never runs next to an analysis"],
    ["Jobs survive restarts", "Queued jobs are re-queued at start-up; interrupted jobs are marked failed with a clear message"],
    ["Single shared timeline", "Audio is padded so sample n is at n/16000 s; frame timestamps include the video start offset"],
    ["Local-only processing", "Private by default; no external AI service is called"],
], widths=[5.6, 11.2], caption="Architecture decisions")

h2("3.2 Processing pipeline")
table(["Step", "What happens", "Output"], [
    ["1 Inspect", "FFprobe parses streams; FFmpeg decodes the first frame", "Media info (duration, codecs, fps, A/V offset)"],
    ["2 Audio", "Extract mono 16 kHz PCM aligned to the video timeline", "audio.wav"],
    ["3 Frames", "One frame every 0.5 s (≤640 px wide)", "f_000001.jpg …"],
    ["4 YAMNet", "521 sound scores per 0.96 s patch (0.48 s hop)", "Audio events"],
    ["5 Whisper", "Only if speech was heard; only on speech regions", "Timestamped transcript"],
    ["6 YOLO11n", "Objects in every sampled frame", "Detections, visual events, object report"],
    ["7 Quality", "Darkness, blur, loudness, clipping per window", "Quality flags"],
    ["8 Align", "1 s windows; visual events widened by ±0.5 s", "Aligned windows"],
    ["9 Fusion", "Compatibility scoring and decision per window", "Outcome, scores, reasons, segments"],
    ["10 Outputs", "Annotated keyframes, JSON, PDFs", "result.json, report.pdf, objects.pdf"],
], widths=[2.4, 8.8, 5.6], caption="Pipeline steps")
page_break()

# ============================================================================= 4 Backend
h1("4. How the backend works")
h2("4.1 Upload validation")
para("The server never trusts the file name or the browser's MIME type. Checks run in this order:")
numbered(["Allowed extension (.mp4 .mov .avi .mkv .webm .m4v).",
          "Size limit (200 MB) enforced while streaming, so oversized files are rejected without being fully stored.",
          "Magic bytes: the first bytes must match a real video container (for example 'ftyp' for MP4).",
          "FFprobe must parse the file and find a video stream.",
          "FFmpeg must actually decode the first frame.",
          "Duration (≤ 180 s) and resolution (≤ 4K) limits.",
          "The file is saved under a random server-generated name, outside any public folder."])
code(snippet("backend/app/services/uploads.py", "container = media.sniff_container(head)", 13),
     "backend/app/services/uploads.py (excerpt)")

h2("4.2 Sound-event detection (YAMNet)")
para("YAMNet converts the waveform into a log-mel spectrogram (64 frequency bands, 25 ms frames every "
     "10 ms), cuts it into 0.96 s patches every 0.48 s, and runs each patch through a MobileNetV1 "
     "convolutional network. Each patch gets 521 independent scores between 0 and 1, so several sounds "
     "(for example 'Speech' and 'Music') can be present at the same time. A label becomes an event when its "
     "score is at least 0.15; consecutive patches are merged and one-patch gaps are bridged.")
code(snippet("backend/app/models/yamnet_torch.py", "def log_mel(self, wav", 10),
     "backend/app/models/yamnet_torch.py: spectrogram front end of the PyTorch port")

h2("4.3 Object detection (YOLO11n)")
para("YOLO11n runs on every sampled frame and returns boxes with a class and a confidence; detections "
     "below 0.35 are discarded. Detections of the same class in consecutive frames become one 'presence' "
     "event, with one missed frame bridged. Every frame is also saved with its boxes drawn on it. YOLO "
     "detects objects, not actions: it can see a person but cannot tell whether that person is speaking.")

h2("4.4 Compatibility ontology")
para("The system knows that 'a bark fits a dog' through a hand-built ontology of about 60 sound categories. "
     "Each category lists the COCO objects that can produce it (with weights), an off-screen prior (how often "
     "that sound usually comes from something you cannot see), and a kind (informative, context, or "
     "non-informative). All 521 YAMNet classes are mapped automatically by walking up Google's official "
     "AudioSet ontology graph to the nearest assigned ancestor; a test checks that every class is covered. "
     "Sounds whose source YOLO can never see (doors, gunshots, insects) are marked not visually groundable "
     "and can never create a mismatch.")
table(["Category", "Visible sources (weight)", "Off-screen prior", "Kind"], [
    ["dog", "dog (1.0)", "0.30", "informative"],
    ["car", "car (1.0), truck (0.7), bus (0.6)", "0.45 (+0.35 on a street)", "informative"],
    ["speech", "person (1.0), tv (0.8), laptop (0.6)", "0.60", "informative"],
    ["music", "tv (0.6), laptop (0.5), person (0.3)", "0.90", "context"],
    ["door", "none in COCO", "0.65", "context, not groundable"],
    ["silence", "n/a", "1.00", "non-informative"],
], widths=[2.6, 6.2, 4.2, 3.8], caption="Examples from the compatibility ontology")

h2("4.5 Temporal alignment")
para("The timeline is cut into 1-second windows. A window receives every audio event that overlaps it and "
     "every visual event that overlaps it after widening the window by 0.5 s on each side. The tolerance "
     "absorbs the gap between sampled frames, YAMNet's 0.96 s receptive field and small A/V offsets.")
code(snippet("backend/app/pipeline/alignment.py", "def align(", 14), "backend/app/pipeline/alignment.py")

h2("4.6 The fusion engine (main custom contribution)")
figure("00_fusion.png", "Fusion engine overview", width_in=6.6)
para("For each window and each clearly heard sound category, the engine computes:")
table(["Symbol", "Meaning", "Computation"], [
    ["s", "Salience: how strongly the sound is heard", "Mean of the best event's max and mean score; ignored below 0.20"],
    ["u", "Visual support", "Best (compatibility weight × object confidence) over visible objects"],
    ["p", "Off-screen chance", "Category prior + street context + visible screens (TV, laptop, phone), capped at 0.95"],
    ["g", "Groundability", "1 informative with COCO sources · 0.5 context · 0 no COCO class can show it"],
    ["V", "Visual strength", "Noisy-OR of all object confidences in the window"],
    ["k", "Contradiction", "s × (1 − u) × (1 − p) × g × V"],
    ["M", "Mismatch score", "Noisy-OR of contradictions across sound families: 1 − ∏(1 − k)"],
    ["S", "Support score", "Noisy-OR of s × u across sound families"],
], widths=[1.6, 5.0, 10.2], caption="Fusion engine terms")
para("A contradiction is high only when the sound is clearly heard, nothing visible explains it, it is "
     "unlikely to come from off-screen, YOLO could have seen its source, and the picture has clear "
     "detections. Correlated labels (for example 'Bird' and 'Animal') are grouped into families and only "
     "the strongest counts, so the same evidence is not counted twice. Each detected quality problem "
     "multiplies both scores by 0.85. Objects that make no sound never count against a video: a dog does "
     "not have to bark.")
table(["Condition", "Outcome"], [
    ["No audio, nothing salient heard, or no objects detected", "Insufficient evidence"],
    ["M ≥ 0.45 and S < 0.30", "Potential mismatch"],
    ["M ≥ 0.45 and S ≥ 0.30 (some sounds fit, others do not)", "Insufficient evidence (conflicting)"],
    ["S ≥ 0.30", "Consistent"],
    ["Otherwise", "Insufficient evidence"],
], widths=[11.0, 5.8], caption="Decision rules per window (default thresholds)")
code(snippet("backend/app/pipeline/fusion.py", "p = cat.offscreen_prior", 14),
     "backend/app/pipeline/fusion.py: contradiction for one sound category")
para("Consecutive windows with the same outcome are merged into segments. The whole video is a potential "
     "mismatch if any window is flagged, consistent if at least 30% of windows are consistent and none are "
     "flagged, and otherwise insufficient evidence. All thresholds are configurable in Settings and were "
     "tuned on a validation split (section 9).")

h2("4.7 Speech-to-text")
bullets([("Gated by YAMNet: ", "Whisper only runs if speech was heard (score ≥ 0.30) and only on those regions, which "
                               "saves time and avoids invented text over music or silence."),
         ("Language: ", "detected automatically or chosen in Settings. Detected Urdu is written in Devanagari by default, "
                        "because spoken Hindi and Urdu are almost identical."),
         ("Indian languages: ", "Hindi, Tamil, Telugu and Kannada switch to IIT Madras fine-tuned Whisper-small models, "
                                "converted into openai-whisper format with every tensor name and shape verified."),
         ("Quality flags: ", "low confidence, possibly not speech, repetitive text, spoken over music, wrong script."),
         ("Evidence only: ", "the transcript never changes the consistency outcome.")])
code(snippet("backend/app/pipeline/speech_analyzer.py", "def speech_regions(", 13),
     "backend/app/pipeline/speech_analyzer.py: speech gating")

h2("4.8 Object report")
para("YOLO detections are counted per class in every sampled frame and smoothed with a 3-frame median so a "
     "single missed or false detection does not create a fake change. The video is split into intervals: a "
     "new interval starts when an object appears, disappears or its count changes; intervals shorter than "
     "1 s are merged. Each interval lists its counts, what is new, gone or changed, and an annotated keyframe. "
     "There is no tracking, so 'max at once' is a lower bound on distinct objects, not a count of unique individuals.")

h2("4.9 Translation")
para("Translation is requested from the workspace and runs NLLB-200 in its own worker process with beam "
     "search (4 beams) and repetition controls; lines that still look like a model loop are flagged. "
     "Results are saved per language and the PDF report is rebuilt to include them.")

h2("4.10 Job queue, worker and database")
code(snippet("backend/app/services/job_queue.py", "def submit_translation", 6),
     "backend/app/services/job_queue.py: translations share the single worker slot")
table(["Table", "Columns"], [
    ["jobs", "id, original_filename, stored_path, status, stage, progress, error, options_json, media_json, "
             "overall_outcome, duration, created_at, updated_at"],
    ["feedback", "id, job_id, segment_index, verdict (useful / incorrect / uncertain), comment, created_at"],
], widths=[2.6, 14.2], caption="SQLite schema")
para("Reviewer feedback is stored for later dataset curation and is never used to retrain models automatically.")

h2("4.11 Security and privacy")
bullets(["Magic-byte and decode validation; size, duration and resolution limits.",
         "Random server-side file names; job IDs must be 32 hex characters and frame names must match "
         "f_NNNNNN.jpg, which blocks path-traversal attempts.",
         "FFmpeg is always run with argument lists (no shell) and timeouts.",
         "Translation checkpoints are read with torch.load(weights_only=True), so no code in them is executed.",
         "Local processing only; automatic deletion after 7 days; manual deletion of a job removes its media and results."])
page_break()

# ============================================================================= 5 Main code
h1("5. Main code")
files = [
    ("backend/app/pipeline/fusion.py", "Fusion engine: scores, decisions, segments (main contribution)"),
    ("backend/app/pipeline/runner.py", "Runs the ten pipeline steps in order, frees each model after use"),
    ("backend/app/models/yamnet_torch.py", "YAMNet re-implemented in PyTorch, loads Google's weights"),
    ("backend/app/pipeline/ontology.py", "Maps all 521 YAMNet classes through the AudioSet graph"),
    ("backend/app/ontology_data/compatibility.json", "Sound-to-object compatibility rules"),
    ("backend/app/pipeline/alignment.py", "Windows and alignment tolerance"),
    ("backend/app/pipeline/speech_analyzer.py", "Whisper gating, script checks, chunking"),
    ("backend/app/models/indic_whisper.py", "Converts and verifies fine-tuned Indian-language models"),
    ("backend/app/pipeline/object_report.py", "Object counts and intervals"),
    ("backend/app/pipeline/translator.py", "NLLB-200 translation with repetition guards"),
    ("backend/app/api/routes.py", "All REST endpoints"),
    ("backend/app/services/uploads.py", "Upload security checks"),
    ("backend/app/services/job_queue.py", "Single-slot queue and worker processes"),
    ("backend/app/reports/pdf_report.py", "Main PDF report"),
    ("frontend/src/pages/JobPage.jsx", "Investigation workspace"),
    ("frontend/src/components/TranscriptPanel.jsx", "Synced transcript and translation"),
    ("frontend/src/components/ObjectReportPanel.jsx", "Collapsible object report"),
    ("frontend/src/components/Timeline.jsx", "Clickable event timeline"),
    ("frontend/src/components/AnalysisGallery.jsx", "Dashboard video cards"),
    ("eval/run_eval.py · eval/tune_thresholds.py", "Evaluation metrics and threshold tuning"),
]
rows = []
for f, what in files:
    try:
        n = loc(f) if "·" not in f else "-"
    except FileNotFoundError:
        n = "-"
    rows.append([f, n, what])
table(["File", "Lines", "Responsibility"], rows, widths=[7.2, 1.4, 8.2], caption="Code map", font=8.5)
code(snippet("backend/app/api/routes.py", '@router.post("/videos"', 17),
     "backend/app/api/routes.py: upload endpoint")
page_break()

# ============================================================================= 6 API
h1("6. REST API")
para("Base URL http://127.0.0.1:8000/api/v1. FastAPI generates interactive documentation at /docs.")
table(["Method", "Endpoint", "Purpose"], [
    ["GET", "/health", "FFmpeg, model files, queue length"],
    ["GET", "/config", "Default options, allowed ranges, limits, languages"],
    ["POST", "/videos", "Upload (multipart file + optional options JSON) → 202 with job_id"],
    ["GET", "/jobs", "List jobs with card previews"],
    ["GET", "/jobs/{id}", "Status, stage, progress, error"],
    ["GET", "/jobs/{id}/results", "Segments, windows, events, transcript, object report"],
    ["GET", "/jobs/{id}/report?format=pdf|json|objects", "Main PDF, JSON, or object-report PDF"],
    ["GET", "/jobs/{id}/video · /thumbnail · /frames/{name}", "Media for the player, cards and keyframes"],
    ["POST/GET", "/jobs/{id}/feedback", "Reviewer verdict for a segment"],
    ["GET", "/translation/languages", "Target languages, model status"],
    ["POST/GET", "/jobs/{id}/translations", "Request a translation / read its status and text"],
    ["DELETE", "/jobs/{id}", "Delete the job, its video and results"],
], widths=[2.2, 7.4, 7.2], caption="API endpoints", font=9)
para("Error codes: 413 file too large, 415 unsupported or disguised file, 422 invalid or undecodable media or "
     "options, 404 unknown job, 409 result not ready yet.")
figure("22_api_docs.png", "Automatically generated API documentation (FastAPI /docs)",
       explain="FastAPI builds this page from the route definitions and Pydantic schemas. Every endpoint can "
               "be tried directly in the browser, which was useful for testing during development.")
page_break()

# ============================================================================= 7 Frontend walkthrough
h1("7. Frontend and application walkthrough")
para("The interface uses a warm near-black palette, one yellow accent, bold headlines, hairline-bordered "
     "grids and restrained motion, modelled on the design language of clickhouse.com (no ClickHouse "
     "assets or text are used). The following screenshots were taken from the running application.")

h2("7.1 Overview (home) page")
figure("01_home_hero.png", "Home page hero", explain=[
    "The headline states the purpose of the product: hear the audio, see the picture, check whether they agree.",
    "The animated background is a set of glowing sound waves drawn on an HTML canvas. It pauses when off-screen "
    "and is replaced by a still frame when the operating system asks for reduced motion.",
    "'Analyse a video' opens the upload page; 'View reports' lists past analyses.",
    "The green dot is a live health check: it confirms that the backend, FFmpeg and model files are available.",
])
figure("02_home_capabilities.png", "What EchoVision checks in every video", explain=
       "Six capability cells summarise the pipeline: sound events, object detection, speech-to-text, event "
       "alignment, uncertainty-aware fusion and evidence reports, each with the model or technique behind it. "
       "A soft yellow highlight follows the mouse over each cell.")
figure("03_home_marquee.png", "Model vocabulary marquee", explain=
       "Two rows of real labels scroll in opposite directions: sound classes on top, object classes below. "
       "They show the vocabulary the models can recognise; anything outside it is reported as uncertain, not guessed.")
figure("04_home_analyses.png", "Your analyses: video cards", explain=[
    "The counters show how many analyses ended as consistent, potential mismatch or needs review.",
    "Every analysis is a yellow card of the same size with a thumbnail (a frame taken 30% into the video), "
    "a play button, the duration, a quote from the transcript, chips with the top objects and sounds, the "
    "outcome and the date. Clicking a card opens its workspace.",
])
figure("05_home_how_it_works.png", "How it works", explain=
       "Five steps explain the pipeline to a first-time user: validate, listen, look, align and fuse, explain.")

h2("7.2 Uploading a video")
figure("06_upload_page.png", "Upload page", explain=
       "The drop zone accepts drag-and-drop or a file picker and shows the allowed formats and limits, which "
       "come from the backend configuration. The two notes explain that processing is local and that the "
       "options from Settings are applied.")
figure("07_upload_file_selected.png", "File selected, ready to analyse", explain=
       "After a file is chosen it is checked in the browser for type and size, then 'Analyse' uploads it with "
       "a progress bar. The server repeats all checks; the browser check only gives faster feedback.")
figure("08_processing.png", "Processing page", explain=
       "As soon as the upload finishes the server returns a job ID and the page shows the analysis stages. "
       "The page polls the job every second, ticks off finished stages and moves the striped progress bar. "
       "Here the job is still waiting in the queue; it then runs through every stage down to building the PDF.")

h2("7.3 Investigation workspace: a potential mismatch")
figure("09_workspace_mismatch.png", "Workspace for bus_cat.mp4 (bus scene with a cat meowing)", explain=[
    "The header shows the overall outcome, here 'Potential mismatch: 6 of 7 analysed windows show a potential "
    "audio-visual mismatch', with PDF/JSON download and delete buttons.",
    "The video player is on the left; the speech transcript sits beside it so a reviewer can watch and read at "
    "the same time. This clip has no speech, so the transcript says so.",
    "'Jump to a flagged interval' seeks the player straight to each flagged segment.",
])
figure("10_evidence_panel_mismatch.png", "Evidence panel for the mismatch", explain=[
    "Mismatch 0.56, support 0.04, evidence 0.80: the sound is clear, the picture is clear, and they do not fit.",
    "'How each sound was judged' shows the fusion engine's reasoning: 'Meow' has a high score, 0% visual "
    "support (no cat is visible), a 30% off-screen prior and a 56% contribution to the conflict.",
    "The visual and audio lists show what each model found, with counts such as '4× person', and the media "
    "quality values for the key window. Reviewer feedback buttons store a verdict for later dataset work.",
])
figure("11_timeline_mismatch.png", "Event timeline for the mismatch", explain=
       "The top bar is the outcome per segment (red = potential mismatch). Below are the longest-present audio "
       "labels (violet) and visual labels (yellow) with their time spans. Clicking any bar seeks the video.")

h2("7.4 Investigation workspace: Hindi speech, translation and objects")
figure("12_workspace_hindi.png", "Workspace for a Hindi comedy clip", explain=
       "The transcript was produced by the Hindi fine-tuned model (detected language Hindi, 96%). The note "
       "under the header explains which model was used and that line times are speech chunks of up to 10 s.")
figure("13_transcript_translation.png", "Transcript with English translation", explain=[
    "Each Devanagari line is shown with its time and decoding confidence; the current line is highlighted "
    "while the video plays, and clicking a line seeks the video.",
    "'Translate to' requests a translation; finished languages appear as pills (here Bengali, English, "
    "Punjabi). The selected translation is shown under each original line with a yellow bar.",
    "The footnote warns that word errors in the transcript carry over into the translation.",
])
figure("14_objects_collapsed.png", "Objects in this video (collapsed)", explain=
       "Collapsed by default to keep the page short: chips show the most of each object visible at once "
       "(7 person, 2 sports ball, 1 baseball glove) and the number of object types and intervals.")
figure("15_objects_expanded.png", "Objects in this video (expanded)", explain=[
    "The table lists every object class with the most visible at once, time present, first/last seen and "
    "average confidence. Objects seen only in isolated frames are marked 'brief'.",
    "Interval cards show an annotated keyframe, the counts, and what changed: '+ new', '− gone' and "
    "count changes such as 'person 2→3'. Clicking a card seeks the video. The full version is exported as "
    "the object-report PDF.",
])
figure("16_timeline_hindi.png", "Event timeline for the Hindi clip", explain=
       "The whole clip is consistent (green). Speech, crowd, music and cheering are heard across the clip, "
       "and people are visible throughout.")
figure("17_sound_chart.png", "Sound classifier confidence over time", explain=
       "YAMNet's scores for the top five labels per 0.96 s patch. Gaps mean the label was outside that patch's "
       "top five. Clicking the chart seeks the video.")
figure("18_evidence_panel_hindi.png", "Evidence panel for a consistent interval", explain=
       "'Speech' has 94% visual support from the visible people, so the interval is consistent. The "
       "uncertainty note says a phone is visible and could be playing the sound: the engine raises the "
       "off-screen chance when a screen or phone is in view.")
figure("19_summary_panel.png", "Analysis summary", explain=
       "A bar chart of window outcomes plus technical facts: duration, codecs, audio/video start offset, "
       "frames sampled, event counts, processing time and peak RAM, and the result of the simple "
       "top-label baseline for comparison.")

h2("7.5 Reports and settings")
figure("20_reports_page.png", "Reports page", explain=
       "All analyses with status, outcome, duration and date. Filter pills and a search box narrow the list; "
       "each row has PDF, JSON and delete actions.")
figure("21_settings_page.png", "Settings page", explain=[
    "Sliders for frame sampling, window length, alignment tolerance, model thresholds and the two decision "
    "thresholds, each with its allowed range and default. Changed values are highlighted in yellow.",
    "Speech-to-text options: when to transcribe, model size, spoken language, translate-to-English, use of "
    "Indian-language models and the Hindi/Urdu script.",
    "The page states clearly that the default thresholds are starting hypotheses, not validated values.",
])
h2("7.6 Exported reports")
figure("23_pdf_report_page1.png", "Main PDF report (first page)", width_in=4.6, explain=
       "Overall outcome, media details, window outcome counts, models, processing time, the segment table and "
       "the evidence for flagged segments with keyframes. Later pages contain the transcript, translations, "
       "an object summary and the limitations.")
figure("24_object_report_pdf.png", "Object report PDF (first page)", width_in=4.6, explain=
       "A separate report with the object table and one row per interval: time range, annotated keyframe, "
       "counts and what is new, gone or changed.")
page_break()

# ============================================================================= 8 Uniqueness
h1("8. What makes EchoVision different")
para("Several kinds of tools touch parts of this problem. The comparison below is about approach, not a "
     "benchmark against specific products.")
table(["Existing approach", "What it does", "Gap EchoVision addresses"], [
    ["Simple label matchers (top sound vs top object)", "One whole-clip comparison",
     "Per-second timeline, many events at once, off-screen reasoning, abstention"],
    ["Lip-sync / deepfake detectors (e.g. SyncNet-style models)", "Check that a visible speaker's lips match the speech",
     "General sounds (animals, vehicles, effects), not only faces; explains every decision"],
    ["Audio-visual event research models (e.g. trained on AVE, 28 classes)", "Localise events from a fixed list",
     "Open-world: 521 sounds and 80 objects, unknowns reported as uncertain; full application around it"],
    ["Cloud video-intelligence APIs", "Label objects, transcribe speech",
     "No audio-picture consistency verdict; EchoVision runs locally, so video stays private"],
    ["Manual review in editing tools", "A person watches and listens",
     "Points the reviewer to the exact seconds and the reason"],
], widths=[4.4, 5.0, 7.4], caption="Comparison with existing approaches", font=9)
para("What is unique in EchoVision:")
bullets([("Explainable by design: ", "every outcome comes with the sounds, objects, scores and a plain-language reason; no black-box score."),
         ("Abstains honestly: ", "a third outcome, 'insufficient evidence', instead of forcing yes or no."),
         ("Models off-screen sources: ", "per-sound off-screen priors, scene context and visible screens reduce false accusations."),
         ("Knows what it cannot see: ", "sounds whose source the detector cannot recognise never create a mismatch."),
         ("Private and lightweight: ", "everything runs on a laptop CPU with about 1 GB of RAM for a typical clip."),
         ("Indian-language support: ", "fine-tuned speech models cut Hindi word errors from 68-107% to 14%."),
         ("More than a verdict: ", "transcript, translation and an object inventory over time in one workspace and report."),
         ("Honest evaluation: ", "held-out test split, bootstrap confidence intervals and a published error analysis.")])
page_break()

# ============================================================================= 9 Evaluation
h1("9. Evaluation and results")
h2("9.1 Dataset")
bullets(["50 real, openly licensed videos (CC BY, CC BY-SA, CC0, public domain) collected from Wikimedia Commons, "
         "each trimmed to at most 15 s; source, author and licence are recorded for every clip.",
         "Contact sheets (4 frames per clip) were reviewed and 12 unsuitable clips were removed (for example a "
         "chemistry demo called 'barking dog', a cartoon turtle under 'duck', graphic content).",
         "19 mismatches were created by swapping in audio from a clip of a different domain.",
         "57 clips in total (19 matched, 19 mismatched, 19 ambiguous), split into 27 validation and 30 test clips "
         "with no source clip in both. Thresholds were tuned on validation only."])
h2("9.2 Results on the held-out test split (30 clips)")
table(["Metric", "EchoVision default", "EchoVision tuned", "Top-label baseline"], [
    ["Accuracy", "0.600", "0.667", "0.633"],
    ["Macro F1", "0.561", "0.640", "0.627"],
    ["Mismatch precision", "0.667", "0.500", "0.474"],
    ["Mismatch recall", "0.444", "0.889", "1.000"],
    ["Mismatch F1", "0.533", "0.640", "0.643"],
    ["False-positive rate (normal clips flagged)", "0.095", "0.381", "0.476"],
    ["Temporal IoU (flagged time vs true interval)", "0.141", "0.540", "n/a"],
], widths=[6.6, 3.4, 3.4, 3.4], caption="Outcome classification on the test split")
para("Interpretation: on 30 clips EchoVision is not measurably better than the simple baseline on macro F1 "
     "(95% bootstrap intervals 0.45-0.80 vs 0.42-0.80). Its clear advantages are caution (with default "
     "thresholds it wrongly flags 10% of normal clips, against 48% for the baseline) and localisation: it "
     "points to when the mismatch happens, which the baseline cannot. Most errors come from the sound "
     "classifier confusing similar sounds, such as steam hiss heard as a cat hiss, or jet-engine noise heard "
     "as a truck.")
h2("9.3 Speech-to-text (FLEURS test split, 10 sentences per language)")
table(["Language", "Whisper base WER / CER", "Whisper small WER / CER", "Fine-tuned WER / CER"], [
    ["English", "9.4% / 4.6%", "6.6% / 3.1%", "n/a"],
    ["Hindi", "107% / 105%", "68.2% / 39.1%", "13.9% / 4.3%"],
    ["Tamil", "97.5% / 72.6%", "91.4% / 62.1%", "25.8% / 6.3%"],
    ["Telugu", "127% / 103%", "101% / 95.6%", "34.9% / 23.3%"],
    ["Kannada", "142% / 101%", "111% / 104%", "not measured"],
], widths=[2.8, 4.7, 4.7, 4.6], caption="Word and character error rates (lower is better)")
para("A word error rate above 100% means the output contains more wrong words than the reference has words, "
     "which is typical of wrong-script or invented output.")
h2("9.4 Speed and memory (i5-12450HX, CPU only)")
table(["Workload", "Time", "Peak RAM"], [
    ["15 s clip, default settings", "≈5 s", "≈1 GB"],
    ["66 s Hindi clip with fine-tuned speech model", "≈100 s (87 s speech-to-text)", "≈2 GB"],
    ["Translate 8 transcript lines", "13 s model load + 16-24 s", "≈3 GB"],
], widths=[7.4, 5.8, 3.6], caption="Performance")
para("Testing: 65 automated backend tests cover upload validation (including disguised and corrupt files), "
     "path traversal, the full job lifecycle, alignment, ontology coverage, the YAMNet port, the fusion "
     "scenarios from the blueprint, speech handling, object reports and translation. A browser check opens "
     "every page in headless Edge and fails on any console error.")
page_break()

# ============================================================================= 10 Real world
h1("10. Real-world applications")
table(["Field", "How EchoVision helps"], [
    ["News verification and fact-checking", "Flags clips where crowd noise, explosions or other audio may have been added to unrelated footage"],
    ["Social-media moderation", "A first pass that sends only suspicious intervals to human moderators"],
    ["Film, TV and video production", "Finds missing or wrong sound effects, out-of-place audio after editing or dubbing"],
    ["Subtitles and localisation", "Transcript plus translation give a first subtitle draft, including Indian languages"],
    ["Security and CCTV review", "Jumps to moments where a sound has no visible source and counts people per interval"],
    ["Legal and forensic support", "A timestamped evidence report for an expert to review (support, not proof)"],
    ["Accessibility", "Transcript, translation and object descriptions for deaf, hard-of-hearing or non-native viewers"],
    ["Media archives", "Searchable tags of what is said, heard and seen in large video collections"],
    ["Education and research", "A transparent multimodal-AI teaching tool and a base for Indian-language speech research"],
], widths=[5.2, 11.6], caption="Application areas")
h2("10.1 Example use cases")
h3("Use case 1: a newsroom checks a viral clip")
numbered(["A fact-checker uploads a 40-second clip of a protest that seems to contain gunfire.",
          "EchoVision reports 'insufficient evidence' for the gunfire: the sound cannot be confirmed visually, so it "
          "is not called a mismatch, but the interval is listed with the reason.",
          "Crowd cheering at second 25 has no visible crowd and is flagged; the reviewer opens that second directly, "
          "reads the transcript and translation, and decides with the PDF report as a record."])
h3("Use case 2: a post-production check")
numbered(["An editor exports a rough cut and runs it through EchoVision.",
          "A dog bark placed on a scene that only shows a car is flagged at 01:12 with 0% visual support.",
          "The editor fixes the sound effect and re-runs the clip; the interval is now consistent."])
h3("Use case 3: Indian-language subtitles")
numbered(["A creator uploads a Hindi video.",
          "The Hindi model transcribes it in Devanagari; the creator translates it into English and Tamil.",
          "The JSON export provides timestamped lines that can be turned into subtitle files."])
page_break()

# ============================================================================= 11 Limitations
h1("11. Limitations")
bullets([("No lip-sync check: ", "a visible person explains any speech, so speech dubbed onto another visible speaker is judged consistent."),
         ("Sound label confusions: ", "acoustically similar but different sounds cause most false flags."),
         ("Small, weakly labelled pilot: ", "57 clips; pictures were reviewed but not every clip was listened to; mismatches are synthetic audio swaps, which are easier than real edits."),
         ("Hand-set knowledge: ", "compatibility weights and off-screen priors were set by hand and tuned on only 27 clips."),
         ("Fixed vocabularies: ", "80 COCO objects and 521 AudioSet sounds; anything else is reported as uncertain."),
         ("No object tracking: ", "counts are per frame, not unique individuals."),
         ("Speech and translation quality: ", "word errors with music, accents and overlapping voices; translation is spot-checked only; Kannada fine-tuned accuracy was not measured."),
         ("Licences: ", "YOLO is AGPL-3.0 and NLLB is non-commercial (CC-BY-NC-4.0); a commercial product would need other licences or models."),
         ("Platform: ", "CPU only; Windows Smart App Control must be off for PyTorch to load on the development machine."),
         ("YAMNet port: ", "produces the expected labels on Google's samples but was not compared number-for-number with TensorFlow.")])

# ============================================================================= 12 Future
h1("12. Future improvements and scaling")
h2("12.1 Model and accuracy improvements")
bullets(["Lip-sync detection for visible speakers (a SyncNet-style model) to catch dubbing.",
         "A confusion-aware ontology that treats acoustically similar labels (cat hiss / steam, jet / truck) as ambiguous.",
         "Object tracking (for example ByteTrack) for unique-object counts.",
         "Image-text embeddings (CLIP) and YAMNet's 1024-dimensional audio embeddings as extra support signals.",
         "A larger, audio-verified dataset with real (not swapped) mismatches and a fresh test set.",
         "Learning thresholds and priors from reviewer feedback through a controlled, audited process.",
         "Replacing AGPL/non-commercial components for commercial use."])
h2("12.2 Scaling the system")
table(["Area", "Today (single laptop)", "Scaled design"], [
    ["Job queue", "In-process thread, one job at a time", "Celery or RQ with Redis; many workers"],
    ["Workers", "One process per job on the CPU", "Long-lived GPU workers (CUDA, or OpenVINO for Intel GPUs) that keep models loaded"],
    ["Database", "SQLite", "PostgreSQL"],
    ["Media storage", "Local folder", "Object storage (S3 / MinIO) with signed URLs"],
    ["Deployment", "Two local processes", "Docker containers on Kubernetes, autoscaled by queue length"],
    ["Progress updates", "Browser polls every second", "WebSockets or server-sent events"],
    ["Long videos", "Up to 3 minutes", "Chunked, parallel analysis per segment"],
    ["Users", "Single local user", "Authentication, per-user job access, audit log"],
], widths=[3.4, 5.6, 7.8], caption="Scaling path")

# ============================================================================= 13 Conclusion
h1("13. Conclusion")
para("EchoVision delivers a working end-to-end system that analyses sound and picture independently, aligns "
     "their events in time, and gives an explainable, uncertainty-aware verdict for every second of a video. "
     "Around that core it adds speech-to-text with strong Indian-language support, translation and an object "
     "inventory, all running privately on a laptop CPU. The pilot evaluation shows that its main strengths "
     "today are caution and explainability rather than raw accuracy, and it identifies clear next steps: "
     "lip-sync detection, a larger audio-verified dataset and a confusion-aware ontology. EchoVision is "
     "intended to speed up human review, not to replace it, and it never claims that a video is fake or authentic.")

# ============================================================================= 14 References
h1("14. References")
refs = [
    "Gemmeke, J. F. et al. (2017). Audio Set: An ontology and human-labeled dataset for audio events. ICASSP. https://research.google.com/audioset/",
    "Google. YAMNet: sound classification model and class map. https://github.com/tensorflow/models/tree/master/research/audioset/yamnet",
    "Howard, A. G. et al. (2017). MobileNets: Efficient Convolutional Neural Networks for Mobile Vision Applications. arXiv:1704.04861.",
    "Jocher, G. et al. (2024). Ultralytics YOLO11. https://docs.ultralytics.com/",
    "Lin, T.-Y. et al. (2014). Microsoft COCO: Common Objects in Context. ECCV.",
    "Radford, A. et al. (2022). Robust Speech Recognition via Large-Scale Weak Supervision (Whisper). arXiv:2212.04356. https://github.com/openai/whisper",
    "SPRING Lab, IIT Madras (vasista22). Whisper fine-tuned models for Hindi, Tamil, Telugu and Kannada. https://huggingface.co/vasista22",
    "NLLB Team (2022). No Language Left Behind: Scaling Human-Centered Machine Translation. arXiv:2207.04672. https://huggingface.co/facebook/nllb-200-distilled-600M",
    "Conneau, A. et al. (2022). FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech. arXiv:2205.12446.",
    "Tian, Y. et al. (2018). Audio-Visual Event Localization in Unconstrained Videos (AVE dataset). ECCV.",
    "Chen, H. et al. (2020). VGGSound: A Large-scale Audio-Visual Dataset. ICASSP.",
    "Chung, J. S. and Zisserman, A. (2016). Out of time: automated lip sync in the wild (SyncNet). ACCV Workshops.",
    "Wikimedia Commons: source of the openly licensed evaluation clips. https://commons.wikimedia.org/",
    "FFmpeg documentation. https://ffmpeg.org/documentation.html",
    "FastAPI documentation. https://fastapi.tiangolo.com/",
    "PyTorch documentation. https://pytorch.org/docs/",
    "Hugging Face Transformers documentation. https://huggingface.co/docs/transformers",
    "React documentation. https://react.dev/ · Vite documentation. https://vite.dev/",
    "Tailwind CSS documentation. https://tailwindcss.com/docs · Framer Motion. https://motion.dev/",
    "Recharts documentation. https://recharts.org/ · ReportLab user guide. https://docs.reportlab.com/",
    "ClickHouse website, used as the visual design reference. https://clickhouse.com/",
]
for i, ref in enumerate(refs, 1):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.first_line_indent = Cm(-0.8)
    p.add_run(f"[{i}]  ").bold = True
    p.add_run(ref).font.size = Pt(10)

# ============================================================================= Appendix
page_break()
h1("Appendix A. How to run the project")
para("Requirements: Python 3.10, Node 20 or newer, FFmpeg/FFprobe on PATH, and Smart App Control turned off "
     "on Windows machines that block unsigned libraries.")
code("# one-time setup\n"
     "py -3.10 -m venv backend\\.venv\n"
     "backend\\.venv\\Scripts\\python -m pip install -r backend\\requirements.txt\n"
     "cd frontend; npm install; cd ..\n\n"
     "# terminal 1: backend API on http://127.0.0.1:8000\n"
     ".\\backend\\run.ps1\n\n"
     "# terminal 2: website on http://127.0.0.1:5173\n"
     "cd frontend; npm run dev\n\n"
     "# tests\n"
     "cd backend; .venv\\Scripts\\python -m pytest -q", "PowerShell")
para("Model weights download automatically on first use (YOLO11n 5.4 MB, YAMNet 15 MB, Whisper base 139 MB, "
     "each Indian-language model about 970 MB, NLLB 2.3 GB). After that, analysis runs fully offline.")

# The table of contents is filled in by docs/report/finalize_word.ps1 (Microsoft Word),
# or by right-clicking it in Word and choosing Update Field.
doc.save(OUT)
print(f"saved {OUT}  ({fig_no} figures, {tab_no} tables)")
