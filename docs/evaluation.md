# EchoVision evaluation results (pilot)

Measured on 2026-11-17 on the development laptop (i5-12450HX, 8 GB RAM, CPU only).
All numbers can be reproduced with the commands at the end. Read the limitations before
quoting any figure.

## 1. Audio-visual outcome classification

### Dataset

| | val | test | total |
|---|---|---|---|
| consistent (matched) | 10 | 9 | 19 |
| potential mismatch (audio swap) | 10 | 9 | 19 |
| insufficient evidence (ambiguous) | 7 | 12 | 19 |
| **total** | **27** | **30** | **57** |

- Source: 50 openly licensed clips (CC BY, CC BY-SA, CC0, public domain) from Wikimedia Commons,
  collected by `eval/collect_commons.py`. Each is trimmed to at most 15 s and re-encoded at 360p.
  Source page, author and licence for every clip are in `eval/data/manifest.csv`.
- Review: I checked 4 frames per clip on contact sheets (`eval/review_sheet.py`) and excluded
  12 clips, with reasons in `eval/data/review_decisions.csv`. Examples: a chemistry demo called
  "barking dog", a cartoon turtle under "duck", title cards, and graphic content.
- **Labels are weak.** The label comes from the search intent (for example, "dog barking" means
  consistent), and the picture was checked. **Nobody listened to the audio.** These rows are
  marked `label_verified=visual_only`.
- The 19 mismatches are **synthetic audio swaps**. Each matched clip's video gets the audio of a
  matched clip from another domain in the same split (`eval/make_mismatches.py`). Real-world
  mismatches such as dubbing or local edits are harder, and none are in this set.
- Splits are assigned by a hash of the source clip. Each swap inherits the split and source group
  of its video donor. The leakage check found no source group in more than one split.

### Results on the held-out test split (30 clips)

Thresholds were tuned on val only (`eval/tune_thresholds.py`, macro-F1 objective). The tuned
values were mismatch 0.20, consistency 0.15, minimum salience 0.30 and tolerance 1.0 s. The first
two sit **at the lower edge of the search grid**, so the true optimum may lie lower still.

| metric | EchoVision default | EchoVision tuned | top-label baseline |
|---|---|---|---|
| accuracy | 0.600 | **0.667** | 0.633 |
| macro F1 | 0.561 | **0.640** | 0.627 |
| mismatch precision | **0.667** | 0.500 | 0.474 |
| mismatch recall | 0.444 | 0.889 | **1.000** |
| mismatch F1 | 0.533 | 0.640 | **0.643** |
| false-positive rate (non-mismatch clips flagged) | **0.095** | 0.381 | 0.476 |
| temporal IoU of flagged time vs. swapped interval | 0.141 | **0.540** | n/a |

95% bootstrap intervals for the tuned run (2000 resamples, `eval/bootstrap_ci.py`):

| | EchoVision tuned | baseline |
|---|---|---|
| macro F1 | 0.45 to 0.80 | 0.42 to 0.80 |
| mismatch F1 | 0.38 to 0.83 | 0.40 to 0.82 |
| false-positive rate | 0.17 to 0.59 | 0.26 to 0.70 |

Tuned EchoVision beat the baseline on macro F1 in 54% of resamples. With default thresholds it
did so in 29%.

**What this shows, honestly:**
- On 30 clips, **EchoVision is not measurably better than the simple top-label baseline** on
  macro F1. The confidence intervals overlap almost completely.
- The clear difference is caution. With default thresholds, EchoVision wrongly flags 9.5% of
  non-mismatch clips; the baseline flags 47.6%. The cost is lower recall, catching 44% of the
  swaps instead of 100%. Tuning moves EchoVision towards the baseline's behaviour.
- EchoVision localises the flagged time much better (IoU 0.54 with tuned thresholds). The baseline
  produces only one whole-clip label.
- The "insufficient evidence" class works best (test F1 0.82): ambient nature clips are correctly
  abstained on.

Tuned confusion matrix (rows = truth, columns = prediction):

| | consistent | mismatch | insufficient |
|---|---|---|---|
| consistent | 3 | 6 | 0 |
| mismatch | 0 | 8 | 1 |
| insufficient | 1 | 2 | 9 |

### Error analysis (test split, tuned thresholds)

| clip | truth → prediction | cause |
|---|---|---|
| cockerel crowing | consistent → mismatch | YOLO labelled the rooster as cow/dog/horse; COCO's "bird" was not detected, so "Fowl" had no visual support |
| green-eyed cat | consistent → mismatch | YAMNet heard "Chicken, rooster" (0.63) in the cat clip |
| steam engine at station | consistent → mismatch | steam hiss classified as cat "Hiss" |
| 737 takeoff | consistent → mismatch | engine noise labelled "Truck"; airplane visible, no truck |
| church bells, Miami | insufficient → mismatch | street audio labelled "Train horn" with cars visible |
| two rooster clips, cabin takeoff | consistent → mismatch | similar label confusions |

Most false flags come from **audio label confusion**: sounds that are acoustically similar but
semantically far apart (steam hiss vs. cat hiss, jet vs. truck). A smaller share comes from YOLO
missing or mislabelling animals. Two consequences follow:
1. The low default thresholds that tuning chose make these confusions costly. The default 0.45
   mismatch threshold avoided most of them.
2. A useful next step is a confusion-aware ontology. For example, treat "Hiss" as ambiguous
   between cat and steam, and treat vehicle engine labels as one family when any vehicle is
   visible. **This must be designed on val and re-tested on a fresh test set.** I did not change
   the engine after looking at the test errors, because that would bias the reported numbers.

Validation-split errors show the documented **lip-sync limitation** in practice. Speech swapped
onto a different visible speaker is judged *consistent*, because "person" explains any speech.

### Practical performance

Mean 5.2 s per 15 s clip, real-time factor 0.51, peak worker RAM 991 MB. This includes Whisper
`base` on clips where speech was heard. The STT benchmark ran at the same time for part of the
test run, so times are slightly pessimistic.

## 2. Speech-to-text (FLEURS)

FLEURS read speech (Google, CC BY 4.0), 10 utterances per language. Hindi validation numbers
were measured first. They led to adding fine-tuned Indic models, which are then evaluated on the
**test** split, because those models were trained on FLEURS train+dev.

### Validation split, stock models only

| language | base WER / CER | small WER / CER | language ID (base / small) |
|---|---|---|---|
| English | 10.8% / 4.7% | 11.4% / 2.8% | 100% / 100% |
| Hindi | 103% / 106% | 54.9% / 25.4% | 100% / 90% |
| Tamil | 106% / 52.5% | 89.0% / 38.8% | 90% / 90% |
| Telugu | 120% / 97.6% | not run | 70% / n/a |
| Kannada | 149% / 103% | not run | 50% / n/a |

WER above 100% means the output contains more wrong words than the reference has words, which
is typical of hallucinated or wrong-script output.

### Test split, stock vs. fine-tuned

10 utterances per language. WER / CER after lower-casing and stripping punctuation.

| language | stock base | stock small | fine-tuned small (vasista22) |
|---|---|---|---|
| English | 9.4% / 4.6% | 6.6% / 3.1% | n/a |
| Hindi | 107% / 105% | 68.2% / 39.1% | **13.9% / 4.3%** |
| Tamil | 97.5% / 72.6% | 91.4% / 62.1% | **25.8% / 6.3%** |
| Telugu | 127% / 103% | 101% / 95.6% | **34.9% / 23.3%** |
| Kannada | 142% / 101% | 111% / 104% | pending (run was still going) |

Language ID with the stock models: English 100%, Hindi 90-100%, Tamil 70-90%, Telugu 80%, Kannada 90-100%.
Real-time factor of the fine-tuned models: Hindi 0.56, Tamil 1.15.

Caveats:
- 10 sentences per language give a rough estimate only.
- FLEURS is clean read speech. The fine-tuned models were trained on other Hindi/Tamil corpora
  plus FLEURS train+dev, which is why the **test** split is used here.
- Tamil WER is higher than CER because Tamil words are long and agglutinative: one wrong suffix
  makes the whole word count as an error.

### Real Hindi video (user upload, 66 s, crowd noise and background music)

| setup | result |
|---|---|
| stock `base`, auto language | written in **Urdu script**, with Tamil and Cyrillic fragments; unusable |
| stock `small`, Hindi forced | Devanagari but mostly wrong words ("कुस मी, मी को एक कस्लिट छैये") |
| fine-tuned Hindi small | readable Devanagari: "क्यूज मी मी को एक कैटलेट चाहिए ... आप मैडम को दे दो मैं पेमेंट कर दूँगा"; the shayari over music is weaker ("मेरी मौज० र बाढ़ गार्ड नही है") |

Cost of the fine-tuned model on this clip: 87 s for 66 s of audio (RTF 1.3) and about 2 GB peak
worker RAM, against 31 s for `base`.

## 3. Translation (not benchmarked)

Translation quality has **not been measured with a metric**. I only ran a spot check on the
user's Hindi clip (8 transcript lines), translating Hindi to English and Hindi to Tamil with NLLB-200 600M:

- Clear lines translate well. "जानते भी नहीं मुझे नंबर क्यों दूं" became "I don't even know why you gave me the number."
- Transcription errors carry over. The garbled shayari line became
  "It's not that I'm a storm surgeon or floodguard...". Proper names are translated literally,
  for example "Chavan Nibir".
- The first Tamil run fell into a "சரி. சரி. சரி. ..." loop on one line. Repetition controls fixed
  this; a re-run had no loops.
- Speed: model load 13 s, then 16 s for 8 lines (fp32, 6 threads). Peak RAM was 2.9 GB.

A proper evaluation would use FLORES-200 devtest (chrF++) for each language pair.

## Reproduce

```powershell
$env:PYTHONUTF8="1"; $py="backend\.venv\Scripts\python.exe"
& $py eval\collect_commons.py --out eval\data            # downloads the clips (about 70 MB)
& $py eval\apply_review.py --manifest eval\data\manifest.csv --decisions eval\data\review_decisions.csv
& $py eval\make_mismatches.py --manifest eval\data\manifest.csv --out-dir eval\data\swapped
& $py eval\run_eval.py --manifest eval\data\manifest.csv --split val
& $py eval\tune_thresholds.py --manifest eval\data\manifest.csv --split val
& $py eval\run_eval.py --manifest eval\data\manifest.csv --split test --thresholds eval\runs\tuned.json --out eval\runs\report_test_tuned.json
& $py eval\bootstrap_ci.py eval\runs\report_test_tuned.json
& $py eval\stt_eval.py --split test --models base small indic --langs en hi ta te kn
```

Commons search results change over time, so a fresh collection will not give exactly the same clips.
The committed `manifest.csv` records the exact source files and time ranges used here.
