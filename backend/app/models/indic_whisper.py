"""Language-specific Whisper checkpoints for Indian languages.

Stock Whisper base/small are weak on Indian languages. Measured on FLEURS
validation (eval/stt_eval.py, 10 utterances): Hindi WER 103% (base) and 55%
(small). The IIT Madras SPRING Lab released Whisper-small models fine-tuned
per language (Apache-2.0, https://huggingface.co/vasista22). They have the same
architecture and tokenizer as openai-whisper `small`, so their Hugging Face
weights can be renamed into the openai-whisper checkpoint format and loaded
with `whisper.load_model(path)`. That avoids the `transformers`/`tokenizers`
stack, whose native DLLs may be blocked on the target machine.

Checkpoints are downloaded on first use (about 970 MB each) and converted once.
The pickle is read with `torch.load(weights_only=True)`, so no code is executed.
"""
from __future__ import annotations

import json
import re
import shutil
import urllib.request
from pathlib import Path

INDIC_MODELS = {
    "hi": "vasista22/whisper-hindi-small",
    "ta": "vasista22/whisper-tamil-small",
    "te": "vasista22/whisper-telugu-small",
    "kn": "vasista22/whisper-kannada-small",
}

_LAYER_MAP = [
    (r"\.self_attn\.q_proj\.", ".attn.query."), (r"\.self_attn\.k_proj\.", ".attn.key."),
    (r"\.self_attn\.v_proj\.", ".attn.value."), (r"\.self_attn\.out_proj\.", ".attn.out."),
    (r"\.self_attn_layer_norm\.", ".attn_ln."),
    (r"\.encoder_attn\.q_proj\.", ".cross_attn.query."), (r"\.encoder_attn\.k_proj\.", ".cross_attn.key."),
    (r"\.encoder_attn\.v_proj\.", ".cross_attn.value."), (r"\.encoder_attn\.out_proj\.", ".cross_attn.out."),
    (r"\.encoder_attn_layer_norm\.", ".cross_attn_ln."),
    (r"\.fc1\.", ".mlp.0."), (r"\.fc2\.", ".mlp.2."), (r"\.final_layer_norm\.", ".mlp_ln."),
]


def hf_to_openai_key(k: str) -> str | None:
    k = k.removeprefix("model.")
    if k.startswith("proj_out."):
        return None  # tied to the token embedding in openai-whisper
    k = k.replace("encoder.embed_positions.weight", "encoder.positional_embedding")
    k = k.replace("decoder.embed_positions.weight", "decoder.positional_embedding")
    k = k.replace("decoder.embed_tokens.", "decoder.token_embedding.")
    k = k.replace("encoder.layer_norm.", "encoder.ln_post.")
    k = k.replace("decoder.layer_norm.", "decoder.ln.")
    k = re.sub(r"^(encoder|decoder)\.layers\.(\d+)", r"\1.blocks.\2", k)
    for pat, rep in _LAYER_MAP:
        k = re.sub(pat, rep, k)
    return k


def dims_from_config(cfg: dict) -> dict:
    return {
        "n_mels": cfg["num_mel_bins"], "n_vocab": cfg["vocab_size"],
        "n_audio_ctx": cfg["max_source_positions"], "n_audio_state": cfg["d_model"],
        "n_audio_head": cfg["encoder_attention_heads"], "n_audio_layer": cfg["encoder_layers"],
        "n_text_ctx": cfg["max_target_positions"], "n_text_state": cfg["d_model"],
        "n_text_head": cfg["decoder_attention_heads"], "n_text_layer": cfg["decoder_layers"],
    }


def _download(repo: str, name: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(f"https://huggingface.co/{repo}/resolve/main/{name}",
                                 headers={"User-Agent": "EchoVision/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)


def ensure_checkpoint(lang: str, models_dir: Path) -> Path:
    """Return an openai-whisper checkpoint path for `lang`, downloading/converting if needed."""
    import torch

    repo = INDIC_MODELS[lang]
    out = models_dir / f"whisper-{lang}-small-vasista22.pt"
    if out.exists():
        return out
    src = models_dir / "hf" / repo.split("/")[1]
    _download(repo, "config.json", src / "config.json")
    _download(repo, "pytorch_model.bin", src / "pytorch_model.bin")
    cfg = json.loads((src / "config.json").read_text(encoding="utf-8"))
    hf = torch.load(src / "pytorch_model.bin", map_location="cpu", weights_only=True)
    state = {}
    for k, v in hf.items():
        nk = hf_to_openai_key(k)
        if nk is not None:
            state[nk] = v
    ckpt = {"dims": dims_from_config(cfg), "model_state_dict": state}
    _verify(ckpt)
    torch.save(ckpt, out)
    return out


def _verify(ckpt: dict) -> None:
    """Fail loudly if any tensor name or shape does not match openai-whisper's model."""
    from app.models.whisper_compat import import_whisper
    whisper = import_whisper()

    model = whisper.model.Whisper(whisper.model.ModelDimensions(**ckpt["dims"]))
    expected = {k: v.shape for k, v in model.state_dict().items()}
    got = {k: v.shape for k, v in ckpt["model_state_dict"].items()}
    missing = sorted(set(expected) - set(got))
    extra = sorted(set(got) - set(expected))
    wrong = [k for k in expected.keys() & got.keys() if expected[k] != got[k]]
    if missing or extra or wrong:
        raise ValueError(f"checkpoint conversion mismatch: missing={missing[:5]} "
                         f"extra={extra[:5]} shape={wrong[:5]}")
