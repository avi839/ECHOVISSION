"""Local transcript translation with Meta's NLLB-200 (distilled 600M).

Why NLLB-200: it is one model covering 200 languages, including Hindi, Tamil,
Telugu, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi, Urdu and Odia,
and it ships a `tokenizer.json`, so it runs with the Rust `tokenizers` library.
`sentencepiece` (needed by M2M100, Opus-MT and IndicTrans2) is blocked by
Windows Application Control on the development machine.

Licence: the NLLB-200 weights are CC-BY-NC-4.0 (non-commercial use only).
That is fine for an academic project; a commercial deployment needs a
different model.

The model runs on CPU in its own worker process, so its ~2.5 GB of weights are
freed when the translation finishes. Translations are evidence for reading, not
part of the consistency decision; machine translation can change meaning.
"""
from __future__ import annotations

import shutil
import time
import urllib.request
from pathlib import Path

REPO = "facebook/nllb-200-distilled-600M"
FILES = ["config.json", "generation_config.json", "special_tokens_map.json", "tokenizer.json",
         "tokenizer_config.json", "pytorch_model.bin"]
MODEL_LABEL = "NLLB-200 distilled 600M (Meta, CC-BY-NC-4.0, local, CPU)"

# Whisper language code -> (NLLB code, display name). Curated to languages users are
# likely to pick; NLLB supports more.
LANGS: dict[str, tuple[str, str]] = {
    "en": ("eng_Latn", "English"), "hi": ("hin_Deva", "Hindi"), "ta": ("tam_Taml", "Tamil"),
    "te": ("tel_Telu", "Telugu"), "kn": ("kan_Knda", "Kannada"), "ml": ("mal_Mlym", "Malayalam"),
    "bn": ("ben_Beng", "Bengali"), "mr": ("mar_Deva", "Marathi"), "gu": ("guj_Gujr", "Gujarati"),
    "pa": ("pan_Guru", "Punjabi"), "ur": ("urd_Arab", "Urdu"), "or": ("ory_Orya", "Odia"),
    "as": ("asm_Beng", "Assamese"), "ne": ("npi_Deva", "Nepali"), "si": ("sin_Sinh", "Sinhala"),
    "fr": ("fra_Latn", "French"), "de": ("deu_Latn", "German"), "es": ("spa_Latn", "Spanish"),
    "pt": ("por_Latn", "Portuguese"), "it": ("ita_Latn", "Italian"), "ru": ("rus_Cyrl", "Russian"),
    "ar": ("arb_Arab", "Arabic"), "zh": ("zho_Hans", "Chinese (Simplified)"),
    "ja": ("jpn_Jpan", "Japanese"), "ko": ("kor_Hang", "Korean"), "tr": ("tur_Latn", "Turkish"),
    "id": ("ind_Latn", "Indonesian"), "vi": ("vie_Latn", "Vietnamese"),
}


def model_dir(models_dir: Path) -> Path:
    return models_dir / "hf" / REPO.split("/")[1]


def is_downloaded(models_dir: Path) -> bool:
    d = model_dir(models_dir)
    return all((d / f).exists() and (d / f).stat().st_size > 0 for f in FILES) and \
        (d / "pytorch_model.bin").stat().st_size > 2_000_000_000


def ensure_model(models_dir: Path, progress=None) -> Path:
    d = model_dir(models_dir)
    d.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        dest = d / f
        if dest.exists() and dest.stat().st_size > (2_000_000_000 if f.endswith(".bin") else 0):
            continue
        if progress:
            progress(f"downloading {f}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(f"https://huggingface.co/{REPO}/resolve/main/{f}",
                                     headers={"User-Agent": "EchoVision/1.0"})
        with urllib.request.urlopen(req, timeout=600) as r, open(tmp, "wb") as out:
            shutil.copyfileobj(r, out, length=1 << 20)
        tmp.replace(dest)
    return d


class Translator:
    def __init__(self, models_dir: Path, threads: int = 6, dtype=None):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        torch.set_num_threads(threads)
        dtype = dtype or torch.float32
        d = ensure_model(models_dir)
        # use_fast: tokenizer.json via the Rust `tokenizers` library (no sentencepiece).
        self.tok = AutoTokenizer.from_pretrained(str(d), use_fast=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(str(d), dtype=dtype)
        self.model.eval()
        self.model.generation_config.max_length = None  # we always pass max_new_tokens
        self.torch = torch

    def translate(self, texts: list[str], src: str, tgt: str, batch: int = 8,
                  progress=None) -> list[str]:
        if src not in LANGS or tgt not in LANGS:
            raise ValueError(f"unsupported language pair {src}->{tgt}")
        self.tok.src_lang = LANGS[src][0]
        tgt_id = self.tok.convert_tokens_to_ids(LANGS[tgt][0])
        out: list[str] = []
        for i in range(0, len(texts), batch):
            chunk = [t if t.strip() else "." for t in texts[i:i + batch]]
            enc = self.tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=400)
            with self.torch.inference_mode():
                # no_repeat_ngram_size / repetition_penalty stop the "ok. ok. ok. ..." loops
                # NLLB falls into on noisy, run-on input; output length is capped relative
                # to the input so a loop cannot run for hundreds of tokens.
                gen = self.model.generate(**enc, forced_bos_token_id=tgt_id, num_beams=4,
                                          no_repeat_ngram_size=4, repetition_penalty=1.2,
                                          max_new_tokens=int(enc["input_ids"].shape[1] * 1.8 + 16))
            out += [s.strip() for s in self.tok.batch_decode(gen, skip_special_tokens=True)]
            if progress:
                progress(min(1.0, (i + len(chunk)) / len(texts)))
        return out


def translate_transcript(transcript, tgt: str, models_dir: Path, progress=None) -> dict:
    """Translate every transcript line. Returns a JSON-serialisable dict."""
    src = transcript.language
    if src not in LANGS:
        raise ValueError(f"The transcript language '{src}' is not supported by the translator.")
    if src == tgt:
        raise ValueError("The transcript is already in that language.")
    t0 = time.perf_counter()
    tr = Translator(models_dir)
    texts = [s.text for s in transcript.segments]
    outs = tr.translate(texts, src, tgt, progress=progress)
    return {
        "status": "completed", "source_language": src, "target_language": tgt,
        "target_name": LANGS[tgt][1], "model": MODEL_LABEL,
        "processing_sec": round(time.perf_counter() - t0, 2),
        "segments": [{"id": s.id, "start": s.start, "end": s.end, "text": t,
                      "source_low_confidence": s.low_confidence,
                      "repetitive": is_repetitive(t, s.text)}
                     for s, t in zip(transcript.segments, outs)],
    }


def _ratio(text: str) -> float:
    import zlib

    b = text.encode("utf-8")
    return len(b) / max(1, len(zlib.compress(b)))


def is_repetitive(text: str, source: str | None = None) -> bool:
    """Flag a translation loop (same gzip-ratio test Whisper uses, > 2.4).

    If the source line is itself repetitive (people do repeat themselves), the
    translation is only flagged when it is clearly more repetitive than the source.
    """
    if len(text.encode("utf-8")) <= 40 or _ratio(text) <= 2.4:
        return False
    return source is None or _ratio(text) > 1.5 * _ratio(source)
