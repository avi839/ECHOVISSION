"""Speech-to-text benchmark on FLEURS read speech (Google, CC BY 4.0).

  python eval/stt_eval.py --per-lang 10 --models base small

For each language it downloads N utterances of the FLEURS *test* split (default;
the fine-tuned Indic checkpoints were trained on FLEURS train+dev, so the
validation split would leak) through the Hugging Face datasets-server API, then
transcribes each one with the language forced and runs language ID with the
stock model. Model "indic" = the language-specific checkpoint (hi, ta, te, kn).

Reports per language and model:
  WER  word error rate (after lower-casing and stripping punctuation)
  CER  character error rate (more meaningful for agglutinative Indic scripts)
  language-ID accuracy in auto mode
  real-time factor (processing time / audio duration)

Scope: clean read sentences, no music or noise. Real videos will be worse.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import statistics
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.pipeline.speech_analyzer import _detect_language, load_whisper  # noqa: E402

HERE = Path(__file__).resolve().parent
LANGS = {"en": "en_us", "hi": "hi_in", "ta": "ta_in", "te": "te_in", "ml": "ml_in", "kn": "kn_in"}
UA = {"User-Agent": "EchoVisionEval/1.0 (academic project)"}


def fetch_rows(config: str, n: int, split: str, attempts: int = 8) -> tuple[list[dict], str]:
    """The datasets-server API is flaky for large shards (HTTP 500/502); retry with backoff.
    Never falls back to another split: the fine-tuned Indic models were trained on FLEURS
    train+dev, so only the test split is a fair benchmark for them."""
    last = None
    for i in range(attempts):
        for split in (split,):
            q = urllib.parse.urlencode({"dataset": "google/fleurs", "config": config, "split": split,
                                        "offset": 0, "length": n})
            req = urllib.request.Request(f"https://datasets-server.huggingface.co/rows?{q}", headers=UA)
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    return [x["row"] for x in json.load(r)["rows"]], split
            except Exception as exc:  # noqa: BLE001
                last = exc
        time.sleep(10 * (i + 1))
    raise RuntimeError(f"FLEURS {config} unavailable after {attempts} attempts: {last}")


def fetch_raw(config: str, n: int, split: str) -> list[tuple[str, np.ndarray]]:
    """Read the first `n` utterances straight from FLEURS' raw files.

    The audio archive is a .tar.gz, so it can be read as a stream: only the
    first few members are downloaded (a few MB), not the whole 250-600 MB file.
    Transcripts come from the matching TSV (column 3 = raw transcription).
    """
    import tarfile

    base = f"https://huggingface.co/datasets/google/fleurs/resolve/main/data/{config}"
    req = urllib.request.Request(f"{base}/{split}.tsv", headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        refs = {}
        for line in r.read().decode("utf-8").splitlines():
            cols = line.split("\t")
            if len(cols) > 2:
                refs[cols[1]] = cols[2]
    items = []
    req = urllib.request.Request(f"{base}/audio/{split}.tar.gz", headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r, tarfile.open(fileobj=r, mode="r|gz") as tar:
        for m in tar:
            name = Path(m.name).name
            if not m.isfile() or name not in refs:
                continue
            data, sr = sf.read(io.BytesIO(tar.extractfile(m).read()), dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            if sr != 16000:
                idx = np.linspace(0, len(data) - 1, int(len(data) * 16000 / sr))
                data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
            items.append((refs[name], data))
            if len(items) >= n:
                break
    return items


def load_audio(url: str) -> np.ndarray:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data, sr = sf.read(io.BytesIO(r.read()), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != 16000:  # FLEURS is 16 kHz; resample defensively
        idx = np.linspace(0, len(data) - 1, int(len(data) * 16000 / sr))
        data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
    return data


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text.lower())
    text = "".join(" " if unicodedata.category(c).startswith("P") else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def edit_distance(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-lang", type=int, default=10)
    ap.add_argument("--models", nargs="+", default=["base", "small"])
    ap.add_argument("--langs", nargs="+", default=list(LANGS))
    ap.add_argument("--out", type=Path, default=HERE / "runs" / "stt_report.json")
    ap.add_argument("--split", default="test", choices=["test", "validation"],
                    help="use 'test': the fine-tuned Indic models saw FLEURS train+dev")
    args = ap.parse_args()

    import torch
    torch.set_num_threads(6)
    cache = HERE / "runs" / "fleurs" / args.split
    cache.mkdir(parents=True, exist_ok=True)

    data: dict[str, list[tuple[str, np.ndarray]]] = {}
    for lang in args.langs:
        path = cache / f"{lang}.npz"
        if path.exists():
            z = np.load(path, allow_pickle=True)
            data[lang] = list(zip(z["refs"].tolist(), z["audio"]))
        else:
            split = args.split
            try:
                items = fetch_raw(LANGS[lang], args.per_lang, split)
            except Exception as exc:  # noqa: BLE001 - fall back to the datasets-server API
                print(f"{lang}: raw download failed ({exc}); trying datasets-server", flush=True)
                try:
                    rows, split = fetch_rows(LANGS[lang], args.per_lang, split)
                except RuntimeError as exc2:
                    print(f"{lang}: SKIPPED ({exc2})", flush=True)
                    continue
                items = [(r.get("raw_transcription") or r["transcription"],
                          load_audio(r["audio"][0]["src"])) for r in rows]
            np.savez(path, refs=np.array([t for t, _ in items], dtype=object),
                     audio=np.array([a for _, a in items], dtype=object), split=split)
            data[lang] = items
        print(f"{lang}: {len(data[lang])} utterances, "
              f"{sum(len(a) for _, a in data[lang]) / 16000:.0f} s audio", flush=True)

    report = {"dataset": f"google/fleurs {args.split} (CC BY 4.0)", "per_lang": args.per_lang,
              "results": {}, "samples": {}}
    for model_name in args.models:
        indic = model_name == "indic"
        model = None if indic else load_whisper(model_name, get_settings().models_dir)
        for lang, items in data.items():
            if indic:
                from app.models.indic_whisper import INDIC_MODELS, ensure_checkpoint
                from app.models.whisper_compat import import_whisper
                whisper = import_whisper()
                if lang not in INDIC_MODELS:
                    continue
                model = whisper.load_model(str(ensure_checkpoint(lang, get_settings().models_dir)),
                                           device="cpu")
            we = wn = ce = cn = lid_ok = 0
            secs, audio_secs = 0.0, 0.0
            samples = []
            for ref, wav in items:
                t = time.perf_counter()
                hyp = model.transcribe(wav, language=lang, task="transcribe", fp16=False,
                                       condition_on_previous_text=False,
                                       without_timestamps=indic)["text"]
                secs += time.perf_counter() - t
                audio_secs += len(wav) / 16000
                # Fine-tuned checkpoints are not used for language ID (the app detects with the
                # stock model first), so LID is only measured for stock models.
                detected = lang if indic else _detect_language(model, wav, (0.0, len(wav) / 16000))[0]
                lid_ok += detected == lang
                r, h = normalise(ref), normalise(hyp)
                we += edit_distance(r.split(), h.split())
                wn += len(r.split())
                ce += edit_distance(list(r.replace(" ", "")), list(h.replace(" ", "")))
                cn += len(r.replace(" ", ""))
                if len(samples) < 3:
                    samples.append({"ref": ref, "hyp": hyp.strip(), "detected": detected})
            res = {"wer": we / wn, "cer": ce / cn,
                   "lang_id_accuracy": None if indic else lid_ok / len(items),
                   "realtime_factor": secs / audio_secs, "utterances": len(items)}
            report["results"].setdefault(model_name, {})[lang] = res
            report["samples"].setdefault(model_name, {})[lang] = samples
            lid = "n/a" if res["lang_id_accuracy"] is None else f"{res['lang_id_accuracy']:.0%}"
            print(f"{model_name:6s} {lang}: WER {res['wer']:.1%}  CER {res['cer']:.1%}  "
                  f"lang-ID {lid}  RTF {res['realtime_factor']:.2f}", flush=True)
            if indic:
                model = None
        model = None

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
