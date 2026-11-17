"""Media inspection and preprocessing with FFprobe / FFmpeg.

Uploaded files are never executed or trusted: we check magic bytes, then let
FFprobe parse the container, then confirm a frame can actually be decoded.
All subprocess calls use argument lists (no shell) and timeouts.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf

from app.schemas import MediaInfo

AUDIO_SAMPLE_RATE = 16000  # YAMNet expects 16 kHz mono float32 in [-1, 1]


class MediaError(Exception):
    """Raised for invalid, unsupported or undecodable media."""


def _bin(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"{name} was not found on PATH. Install FFmpeg and retry.")
    return path


def _run(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{Path(args[0]).name} timed out after {timeout}s") from exc


# ---------------------------------------------------------------------------
# Container sniffing (magic bytes) -- never trust the extension alone.
# ---------------------------------------------------------------------------
def sniff_container(head: bytes) -> Optional[str]:
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        return "mov" if brand == b"qt  " else "mp4"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        return "avi"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska"  # mkv / webm
    # Some QuickTime files start with other atoms (moov/mdat/free/wide)
    if len(head) >= 8 and head[4:8] in (b"moov", b"mdat", b"free", b"wide", b"skip"):
        return "mov"
    return None


EXTENSION_CONTAINERS = {
    ".mp4": {"mp4", "mov"}, ".m4v": {"mp4", "mov"}, ".mov": {"mov", "mp4"},
    ".avi": {"avi"}, ".mkv": {"matroska"}, ".webm": {"matroska"},
}


# ---------------------------------------------------------------------------
# FFprobe
# ---------------------------------------------------------------------------
def probe(path: Path) -> MediaInfo:
    res = _run([_bin("ffprobe"), "-v", "error", "-print_format", "json",
                "-show_format", "-show_streams", str(path)], timeout=60)
    if res.returncode != 0:
        raise MediaError("FFprobe could not parse the file: "
                         + res.stderr.decode(errors="replace")[-300:].strip())
    data = json.loads(res.stdout or b"{}")
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and s.get("disposition", {}).get("attached_pic", 0) == 0), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError("No video stream found in the file.")

    def _f(v, default=0.0):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    duration = _f(fmt.get("duration")) or _f(video.get("duration"))
    if duration <= 0:
        raise MediaError("Could not determine media duration.")
    fps_txt = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    try:
        num, den = fps_txt.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except ValueError:
        fps = 0.0
    v_start = _f(video.get("start_time"))
    a_start = _f(audio.get("start_time")) if audio else 0.0
    return MediaInfo(
        duration=round(duration, 3),
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        fps=round(fps, 3),
        video_codec=str(video.get("codec_name", "unknown")),
        audio_codec=str(audio.get("codec_name")) if audio else None,
        has_audio=audio is not None,
        audio_sample_rate=int(audio.get("sample_rate", 0)) if audio else None,
        container=str(fmt.get("format_name", "unknown")),
        size_bytes=int(fmt.get("size") or path.stat().st_size),
        av_start_offset=round(a_start - v_start, 3) if audio else 0.0,
    )


def verify_decodable(path: Path) -> None:
    """Decode the first video frame to confirm the codec is actually usable."""
    res = _run([_bin("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:v:0",
                "-frames:v", "1", "-f", "null", "-"], timeout=60)
    if res.returncode != 0:
        raise MediaError("The video stream could not be decoded: "
                         + res.stderr.decode(errors="replace")[-300:].strip())


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
def extract_audio(path: Path, out_wav: Path) -> np.ndarray:
    """Extract mono 16 kHz PCM audio aligned to the video timeline.

    FFmpeg rebases timestamps so t=0 is the earliest stream start.
    `aresample=async=1:first_pts=0` pads leading silence / fills gaps so audio
    sample index maps directly onto that shared timeline.
    """
    res = _run([_bin("ffmpeg"), "-y", "-v", "error", "-i", str(path), "-map", "0:a:0",
                "-vn", "-ac", "1", "-ar", str(AUDIO_SAMPLE_RATE),
                "-af", "aresample=async=1:first_pts=0", "-c:a", "pcm_s16le", str(out_wav)],
               timeout=600)
    if res.returncode != 0:
        raise MediaError("Audio extraction failed: "
                         + res.stderr.decode(errors="replace")[-300:].strip())
    wav, sr = sf.read(str(out_wav), dtype="float32", always_2d=False)
    if sr != AUDIO_SAMPLE_RATE:
        raise MediaError(f"Unexpected sample rate {sr}")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    return wav


@dataclass
class SampledFrame:
    index: int
    timestamp: float
    path: Path


def video_start_on_timeline(info: MediaInfo) -> float:
    """Video start relative to the shared timeline (earliest stream = 0)."""
    return max(0.0, -info.av_start_offset) if info.has_audio else 0.0


def extract_frames(path: Path, out_dir: Path, interval_sec: float, duration: float,
                   max_width: int = 640, time_offset: float = 0.0) -> list[SampledFrame]:
    """Sample one frame every `interval_sec` seconds using FFmpeg's fps filter.

    The fps filter emits frame k (0-based) at time first_video_pts + k*interval
    (nearest source frame), so timestamps are reconstructed as
    time_offset + k*interval. Max timing error is about half a source frame.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    fps = 1.0 / interval_sec
    vf = f"fps={fps:.6f},scale='min({max_width},iw)':-2"
    res = _run([_bin("ffmpeg"), "-y", "-v", "error", "-i", str(path), "-map", "0:v:0",
                "-vf", vf, "-q:v", "3", str(out_dir / "f_%06d.jpg")], timeout=900)
    if res.returncode != 0:
        raise MediaError("Frame extraction failed: "
                         + res.stderr.decode(errors="replace")[-300:].strip())
    files = sorted(out_dir.glob("f_*.jpg"))
    frames = []
    for k, f in enumerate(files):
        t = round(time_offset + k * interval_sec, 3)
        if t > duration + interval_sec:
            break
        frames.append(SampledFrame(index=k, timestamp=t, path=f))
    if not frames:
        raise MediaError("No frames could be extracted from the video.")
    return frames
