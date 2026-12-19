# EchoVision: 5-Slide Presentation Guide
**For: Shanmukha (CU23BCA0054A) · DAT404 Multimedia Analytics · Semester 7**

---

## SLIDE 1: Title & Introduction
**Visual: EchoVision logo + sound wave animation background**

**Title:** ECHOVISION  
**Subtitle:** Explainable Audio-Visual Reality Mismatch Detection System

**Student Details:**
- **Name:** Shanmukha
- **Register Number:** CU23BCA0054A
- **School:** School of Engineering
- **University:** Chanakya University
- **Course:** Multimedia Analytics (DAT404)
- **Semester:** 7th Semester

**One-liner:** "Hear it. See it. Check if they agree."

---

## SLIDE 2: Problem & Solution
**Visual: Split screen showing mismatched audio-video example**

**The Problem:**
- Fake videos where audio doesn't match visuals are spreading rapidly
- Manual verification is slow and doesn't scale
- Existing tools give a yes/no answer with no explanation

**Our Solution:**
EchoVision analyses sound and picture independently, aligns them in time, and gives one of three honest outcomes:
1. ✅ **Consistent** - Audio and video match
2. ⚠️ **Potential Mismatch** - Clear contradiction detected
3. ❓ **Needs Review** - Insufficient evidence (doesn't guess)

**Key Innovation:** Every decision comes with explainable evidence, not a black-box score

---

## SLIDE 3: System Architecture & Tech Stack
**Visual: Architecture diagram (from docs/screenshots/00_architecture.png)**

**How It Works (10-Step Pipeline):**
1. **Upload** → Secure validation (magic bytes, FFmpeg decode)
2. **Audio Extract** → 16 kHz mono aligned to video timeline
3. **Frame Sampling** → Every 0.5 seconds
4. **YAMNet** → 521 sound classes detected
5. **Whisper** → Speech-to-text (Hindi/Tamil/Telugu/Kannada fine-tuned models)
6. **YOLO11n** → 80 object classes detected
7. **Quality Check** → Brightness, blur, audio levels
8. **Alignment** → 1-second windows with ±0.5s tolerance
9. **Fusion Engine** → Custom scoring: mismatch/support/evidence
10. **Output** → Interactive workspace + PDF reports + JSON

**Tech Stack:**
- **Backend:** Python, FastAPI, PyTorch (CPU-only), SQLite
- **Frontend:** React 19, Vite, Tailwind CSS, Framer Motion
- **Models:** YAMNet (sounds), YOLO11n (objects), Whisper (speech), NLLB-200 (translation)

---

## SLIDE 4: Live Demo & Key Features
**Visual: Screenshots of the investigation workspace**

**Live Demo Flow:**
1. Upload video → Real-time processing (10s clip = 5s analysis)
2. Investigation workspace opens automatically
3. Show mismatch example: bus scene with cat meowing
   - **Verdict:** "Potential mismatch" with 56% conflict score
   - **Evidence:** "Meow heard, 0% visual support, no cat visible"
4. Show Hindi speech example with English translation
5. Click through timeline to jump to flagged intervals

**Standout Features:**
- **Multilingual:** Hindi, Tamil, Telugu, Kannada speech-to-text (14% WER vs 107% for base Whisper)
- **Translation:** 28 languages with NLLB-200
- **Object Tracking:** Counts people/objects per interval
- **Privacy:** 100% local processing, no cloud needed
- **Explainable:** Every verdict shows detected sounds, objects, scores and reasoning

---

## SLIDE 5: Results & Real-World Impact
**Visual: Results table + use case icons**

**Evaluation Results (30-clip test set):**
| Metric | EchoVision | Simple Baseline |
|--------|------------|-----------------|
| **Accuracy** | 66.7% | 63.3% |
| **Mismatch F1** | 64.0% | 64.3% |
| **False Alarms** | 10% (cautious) | 48% (aggressive) |
| **Localization** | ✅ Points to exact seconds | ❌ Whole clip only |

**Speech-to-Text (FLEURS test):**
- **Hindi WER:** 13.9% (fine-tuned) vs 107% (base Whisper)
- **Tamil WER:** 25.8% vs 97.5%

**Real-World Applications:**
1. 📰 **News Verification** - Flag manipulated protest/conflict footage
2. 🎬 **Film Production** - Catch missing sound effects in rough cuts
3. 📱 **Social Media Moderation** - Pre-screen suspicious content
4. 🔒 **Legal/Forensic** - Timestamped evidence reports
5. 🌐 **Accessibility** - Auto-generate subtitles for Indian-language videos

**Future Work:**
- Lip-sync detection for visible speakers
- Larger audio-verified dataset
- GPU acceleration for real-time processing
- Mobile app deployment

**Conclusion:**  
EchoVision prioritizes **explainability** and **caution** over raw accuracy. It speeds up human review by pointing to the exact moments that need attention, with full reasoning for every decision.

---

## PRESENTATION TIPS

**Timing (5 minutes total):**
- Slide 1: 30 seconds (intro)
- Slide 2: 1 minute (problem statement)
- Slide 3: 1 minute (architecture)
- Slide 4: 2 minutes (LIVE DEMO - most important!)
- Slide 5: 30 seconds (results & wrap-up)

**What to Say on Each Slide:**

**Slide 1:** "Good morning. I'm Shanmukha, and I built EchoVision, a system that checks whether the sound and picture of a video agree. With deepfakes and edited clips spreading online, we need tools that can spot mismatches and explain why they're suspicious."

**Slide 2:** "The problem is that manual review doesn't scale, and existing AI tools give a yes-or-no answer with no explanation. EchoVision is different: it gives three honest outcomes—consistent, potential mismatch, or needs review—and always shows the evidence."

**Slide 3:** "Here's how it works. The system runs a 10-step pipeline: it validates the upload, extracts audio and frames, runs three AI models—YAMNet for sound, YOLO for objects, Whisper for speech—and my custom fusion engine aligns the events and decides whether they match. Everything runs locally on a laptop CPU in about 5 seconds for a 10-second clip."

**Slide 4:** "Let me show you a live demo. [Upload bus_cat.mp4] Here the system flags a potential mismatch: a cat is meowing, but the picture only shows a bus and people. The evidence panel tells me exactly why—0% visual support, 56% conflict score. Now here's a Hindi comedy clip. The fine-tuned model transcribes it with 14% word error, and I can translate it into English with one click. The timeline shows me which seconds are flagged, and I can jump straight to them."

**Slide 5:** "On a 30-clip test set, EchoVision achieves 67% accuracy with only 10% false alarms, versus 48% for a simple baseline. Its strength is caution and explainability. This has real-world applications: newsrooms verifying footage, film editors catching wrong sound effects, and generating subtitles for Indian-language videos. Thank you."

**Q&A Preparation:**

**Q: How did you create the mismatch examples?**  
A: I swapped audio from one clip onto another, like putting cat sounds over a street scene. Real-world mismatches would be more subtle.

**Q: What if the sound comes from off-screen?**  
A: The fusion engine has built-in off-screen priors. For example, door sounds and music have high off-screen priors, so they rarely trigger a mismatch.

**Q: Can it detect deepfakes?**  
A: Not directly. It checks audio-video consistency, but it doesn't do lip-sync analysis yet. That's planned for future work.

**Q: Why is it better than the baseline?**  
A: The baseline just compares the top sound label with the top object for the whole clip. EchoVision does it second-by-second, handles multiple sounds and objects at once, and knows when to abstain instead of guessing.

**Q: How long did this take to build?**  
A: About [X weeks/months]. The hardest parts were the fusion engine logic, handling Indian-language models when Windows was blocking native libraries, and the evaluation.

**Q: Can I try it?**  
A: Yes, it's running at http://127.0.0.1:5173 on my laptop right now. I can show you another example if you'd like.

---

## FILES YOU NEED

**For the presentation:**
- `docs/screenshots/00_architecture.png` - Architecture diagram
- `docs/screenshots/09_workspace_mismatch.png` - Mismatch workspace
- `docs/screenshots/12_workspace_hindi.png` - Hindi workspace
- `docs/screenshots/01_home_hero.png` - Home page hero
- `eval/samples/bus_cat.mp4` - Mismatch demo video (ready to upload live)
- `backend/storage/uploads/LAAKH_KHOOBSURAT_*.mp4` - Hindi demo video

**Have the app running:**
- Backend: `backend\run.ps1`
- Frontend: `cd frontend; npm run dev`
- Open http://127.0.0.1:5173 in Edge

**Backup plan if live demo fails:**
- Use the screenshots from `docs/screenshots/`
- Show the PDF report: `backend/storage/processed/29e91e30e08b45a694a8dc31f91121e0/report.pdf`

---

## PowerPoint Design Tips

**Color Scheme (EchoVision brand):**
- **Background:** Near-black (#1C1C1A)
- **Text:** Off-white (#F7F7F5)
- **Accent:** Yellow (#FAFF69)
- **Supporting:** Violet (#A78BFA), Green (#10B981), Red (#F43F5E)

**Fonts:**
- **Headings:** Calibri Bold, 32-40pt
- **Body:** Calibri Regular, 16-20pt
- **Code/Technical:** Consolas, 14pt

**Layout:**
- Use large screenshots (the workspace shots are very visual)
- Keep bullet points short (3-5 words max per line)
- Use icons for the application list on Slide 5
- Animation: fade in per bullet, nothing distracting

**Visual Hierarchy:**
- Slide 1: Big title + your details in smaller text at bottom
- Slide 2: Problem (left) | Solution (right) split
- Slide 3: Architecture diagram fills most of the slide
- Slide 4: Workspace screenshot + small bullets alongside
- Slide 5: Results table + use-case icons in a grid

Good luck with your presentation tomorrow! 🚀
