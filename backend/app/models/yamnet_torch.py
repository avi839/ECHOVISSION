"""YAMNet re-implemented in PyTorch, loading Google's official Keras weights.

Why a port: on the target Windows machine the TensorFlow DLLs are blocked by
an Application Control policy, and keeping a single ML framework (PyTorch,
already required by YOLO) also saves several hundred MB of RAM.

This mirrors tensorflow/models research/audioset/yamnet (params.py,
features.py, yamnet.py):
  * 16 kHz mono waveform, 25 ms Hann STFT (periodic), 10 ms hop, FFT 512
  * 64-band HTK mel filterbank 125-7500 Hz (tf.signal.linear_to_mel_weight_matrix)
  * log(mel + 0.001), patches of 96 frames (0.96 s) with 48-frame hop (0.48 s)
  * MobileNetV1 body with TF 'same' padding, BatchNorm(center, no scale, eps 1e-4)
  * global average pool -> dense(521) -> sigmoid
Weights: https://storage.googleapis.com/audioset/yamnet.h5 (Apache-2.0).
"""
from __future__ import annotations

import math
from pathlib import Path

import h5py
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

SAMPLE_RATE = 16000
STFT_WIN = 400
STFT_HOP = 160
FFT_LEN = 512
MEL_BANDS = 64
MEL_MIN_HZ = 125.0
MEL_MAX_HZ = 7500.0
LOG_OFFSET = 0.001
PATCH_FRAMES = 96
PATCH_HOP_FRAMES = 48
PATCH_HOP_SEC = 0.48
PATCH_WIN_SEC = 0.96
BN_EPS = 1e-4

LAYER_DEFS = [  # (type, stride, filters)
    ("conv", 2, 32), ("sep", 1, 64), ("sep", 2, 128), ("sep", 1, 128),
    ("sep", 2, 256), ("sep", 1, 256), ("sep", 2, 512), ("sep", 1, 512),
    ("sep", 1, 512), ("sep", 1, 512), ("sep", 1, 512), ("sep", 1, 512),
    ("sep", 2, 1024), ("sep", 1, 1024),
]


def _hz_to_mel(f: np.ndarray) -> np.ndarray:
    return 1127.0 * np.log1p(f / 700.0)


def mel_weight_matrix() -> np.ndarray:
    """Port of tf.signal.linear_to_mel_weight_matrix -> [257, 64]."""
    n_bins = FFT_LEN // 2 + 1
    nyquist = SAMPLE_RATE / 2.0
    lin = np.linspace(0.0, nyquist, n_bins)[1:]
    spec_mel = _hz_to_mel(lin)[:, None]
    edges = np.linspace(_hz_to_mel(np.array(MEL_MIN_HZ)), _hz_to_mel(np.array(MEL_MAX_HZ)),
                        MEL_BANDS + 2)
    lower, center, upper = edges[:-2][None], edges[1:-1][None], edges[2:][None]
    lower_slopes = (spec_mel - lower) / (center - lower)
    upper_slopes = (upper - spec_mel) / (upper - center)
    w = np.maximum(0.0, np.minimum(lower_slopes, upper_slopes))
    return np.pad(w, [[1, 0], [0, 0]]).astype(np.float32)


def pad_waveform(wav: np.ndarray) -> np.ndarray:
    """Port of features.pad_waveform: ensure >=1 patch and fill the last hop."""
    min_samples = int((PATCH_WIN_SEC + (STFT_WIN - STFT_HOP) / SAMPLE_RATE) * SAMPLE_RATE)
    n = len(wav)
    pad = max(0, min_samples - n)
    n = max(n, min_samples)
    after_first = n - min_samples
    hop = int(PATCH_HOP_SEC * SAMPLE_RATE)
    hops = math.ceil(after_first / hop)
    pad += hop * hops - after_first
    return np.pad(wav, (0, pad)).astype(np.float32)


class _SamePad(nn.Module):
    """TensorFlow 'SAME' padding for a 3x3 kernel with the given stride."""

    def __init__(self, stride: int, k: int = 3):
        super().__init__()
        self.stride, self.k = stride, k

    def _amount(self, size: int) -> tuple[int, int]:
        if size % self.stride == 0:
            total = max(self.k - self.stride, 0)
        else:
            total = max(self.k - size % self.stride, 0)
        return total // 2, total - total // 2

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        ph = self._amount(x.shape[2])
        pw = self._amount(x.shape[3])
        return F.pad(x, (pw[0], pw[1], ph[0], ph[1]))


class _BN(nn.Module):
    """BatchNorm with center=True, scale=False (as in YAMNet)."""

    def __init__(self, c: int):
        super().__init__()
        self.register_buffer("beta", torch.zeros(c))
        self.register_buffer("mean", torch.zeros(c))
        self.register_buffer("var", torch.ones(c))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        inv = torch.rsqrt(self.var + BN_EPS)
        return (x - self.mean[None, :, None, None]) * inv[None, :, None, None] \
            + self.beta[None, :, None, None]


class YAMNet(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        layers = []
        in_c = 1
        for i, (kind, stride, out_c) in enumerate(LAYER_DEFS, start=1):
            if kind == "conv":
                block = nn.ModuleDict({
                    "pad": _SamePad(stride),
                    "conv": nn.Conv2d(in_c, out_c, 3, stride, bias=False),
                    "bn": _BN(out_c),
                })
            else:
                block = nn.ModuleDict({
                    "pad": _SamePad(stride),
                    "dw": nn.Conv2d(in_c, in_c, 3, stride, groups=in_c, bias=False),
                    "dw_bn": _BN(in_c),
                    "pw": nn.Conv2d(in_c, out_c, 1, 1, bias=False),
                    "pw_bn": _BN(out_c),
                })
            layers.append(block)
            in_c = out_c
        self.layers = nn.ModuleList(layers)
        self.logits = nn.Linear(1024, 521)
        self.register_buffer("mel", torch.from_numpy(mel_weight_matrix()))
        self.register_buffer("window", torch.hann_window(STFT_WIN, periodic=True))

    # --- frontend -------------------------------------------------------
    def log_mel(self, wav: torch.Tensor) -> torch.Tensor:
        frames = wav.unfold(0, STFT_WIN, STFT_HOP) * self.window  # [T, 400]
        mag = torch.fft.rfft(frames, n=FFT_LEN).abs()  # [T, 257]
        return torch.log(mag @ self.mel + LOG_OFFSET)  # [T, 64]

    def patches(self, log_mel: torch.Tensor) -> torch.Tensor:
        if log_mel.shape[0] < PATCH_FRAMES:
            return log_mel.new_zeros((0, PATCH_FRAMES, MEL_BANDS))
        return log_mel.unfold(0, PATCH_FRAMES, PATCH_HOP_FRAMES).permute(0, 2, 1)

    # --- body -----------------------------------------------------------
    def forward_patches(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = x[:, None]  # [N, 1, 96, 64]
        for block in self.layers:
            x = block["pad"](x)
            if "conv" in block:
                x = F.relu(block["bn"](block["conv"](x)))
            else:
                x = F.relu(block["dw_bn"](block["dw"](x)))
                x = F.relu(block["pw_bn"](block["pw"](x)))
        emb = x.mean(dim=(2, 3))
        return torch.sigmoid(self.logits(emb)), emb

    @torch.inference_mode()
    def infer(self, wav: np.ndarray, batch: int = 64) -> tuple[np.ndarray, np.ndarray]:
        """Waveform (16 kHz mono float32) -> (scores [N,521], embeddings [N,1024]).

        Patch i covers [i*0.48, i*0.48 + 0.96) seconds.
        """
        w = torch.from_numpy(pad_waveform(np.clip(wav, -1.0, 1.0)))
        p = self.patches(self.log_mel(w))
        scores, embs = [], []
        for i in range(0, p.shape[0], batch):
            s, e = self.forward_patches(p[i:i + batch])
            scores.append(s)
            embs.append(e)
        if not scores:
            return np.zeros((0, 521), np.float32), np.zeros((0, 1024), np.float32)
        return torch.cat(scores).numpy(), torch.cat(embs).numpy()

    # --- weights ----------------------------------------------------------
    def load_keras_h5(self, path: Path) -> None:
        with h5py.File(path, "r") as f:
            def get(name: str) -> torch.Tensor:
                return torch.from_numpy(np.array(f[name]))

            def bn(mod: _BN, prefix: str) -> None:
                mod.beta.copy_(get(f"{prefix}/{prefix}/beta:0"))
                mod.mean.copy_(get(f"{prefix}/{prefix}/moving_mean:0"))
                mod.var.copy_(get(f"{prefix}/{prefix}/moving_variance:0"))

            for i, block in enumerate(self.layers, start=1):
                L = f"layer{i}"
                if "conv" in block:
                    k = get(f"{L}/conv/{L}/conv/kernel:0")  # kh,kw,in,out
                    block["conv"].weight.copy_(k.permute(3, 2, 0, 1))
                    bn(block["bn"], f"{L}/conv/bn")
                else:
                    dk = get(f"{L}/depthwise_conv/{L}/depthwise_conv/depthwise_kernel:0")
                    block["dw"].weight.copy_(dk.permute(2, 3, 0, 1))  # in,1,kh,kw
                    bn(block["dw_bn"], f"{L}/depthwise_conv/bn")
                    pk = get(f"{L}/pointwise_conv/{L}/pointwise_conv/kernel:0")
                    block["pw"].weight.copy_(pk.permute(3, 2, 0, 1))
                    bn(block["pw_bn"], f"{L}/pointwise_conv/bn")
            self.logits.weight.copy_(get("logits/logits/kernel:0").T)
            self.logits.bias.copy_(get("logits/logits/bias:0"))


def load_yamnet(weights_path: Path) -> YAMNet:
    model = YAMNet()
    with torch.no_grad():
        model.load_keras_h5(weights_path)
    model.eval()
    return model
