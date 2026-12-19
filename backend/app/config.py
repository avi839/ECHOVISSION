"""Application configuration loaded from environment variables / .env.

All thresholds used by the fusion engine are *hypotheses* until tuned on a
validation split (see eval/). They are exposed here so they can be changed
without touching code.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


@lru_cache
def whisper_languages() -> dict[str, str]:
    """Whisper language codes -> names (snapshot of whisper.tokenizer.LANGUAGES)."""
    path = Path(__file__).resolve().parent / "ontology_data" / "whisper_languages.json"
    return json.loads(path.read_text(encoding="utf-8"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_prefix="ECHOVISION_", extra="ignore"
    )

    # --- Server -----------------------------------------------------------
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # --- Storage ----------------------------------------------------------
    storage_dir: Path = BACKEND_DIR / "storage"
    models_dir: Path = BACKEND_DIR / "models_cache"
    database_path: Path = BACKEND_DIR / "storage" / "echovision.db"

    # --- Upload limits ----------------------------------------------------
    max_upload_mb: int = 200
    max_duration_sec: float = 180.0
    min_duration_sec: float = 0.5
    allowed_extensions: list[str] = [".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"]
    retention_days: int = 7  # jobs older than this are purged on startup (0 = never)

    # --- Models -----------------------------------------------------------
    yolo_model: str = "yolo11n.pt"
    yolo_device: str = "cpu"
    yolo_imgsz: int = 640
    torch_threads: int = 8  # Increased from 6 for faster processing
    # Speech-to-text (openai-whisper, PyTorch, CPU). medium/large are excluded:
    # they need 3-10 GB RAM, which does not fit next to the OS on an 8 GB machine.
    whisper_model: str = "tiny"  # Changed from 'base' for faster processing
    transcription: str = "auto"  # auto = only when the sound classifier hears speech

    # --- Analysis defaults (overridable per job within validated ranges) ---
    frame_interval_sec: float = 1.0  # Increased from 0.5 for faster processing
    analysis_window_sec: float = 1.0
    alignment_tolerance_sec: float = 0.5
    audio_event_threshold: float = 0.15
    visual_conf_threshold: float = 0.35
    max_audio_labels_per_frame: int = 5

    # --- Fusion thresholds (hypotheses; tune on validation data) ----------
    mismatch_threshold: float = 0.45
    consistent_support_threshold: float = 0.30
    min_audio_salience: float = 0.20

    # --- Worker -----------------------------------------------------------
    job_timeout_sec: int = 1800

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def processed_dir(self) -> Path:
        return self.storage_dir / "processed"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        for d in (self.storage_dir, self.uploads_dir, self.processed_dir, self.models_dir):
            d.mkdir(parents=True, exist_ok=True)


class AnalysisOptions(BaseModel):
    """Per-job options. Validated ranges prevent resource-exhaustion settings."""

    model_config = ConfigDict(extra="ignore")

    frame_interval_sec: float = Field(0.5, ge=0.2, le=5.0)
    analysis_window_sec: float = Field(1.0, ge=0.5, le=5.0)
    alignment_tolerance_sec: float = Field(0.5, ge=0.0, le=3.0)
    audio_event_threshold: float = Field(0.15, ge=0.01, le=0.9)
    visual_conf_threshold: float = Field(0.35, ge=0.05, le=0.95)
    mismatch_threshold: float = Field(0.45, ge=0.05, le=0.95)
    consistent_support_threshold: float = Field(0.30, ge=0.05, le=0.95)
    min_audio_salience: float = Field(0.20, ge=0.01, le=0.9)
    # Speech-to-text
    transcription: Literal["auto", "always", "off"] = "auto"
    whisper_model: Literal["tiny", "base", "small"] = "base"
    transcription_language: str = Field("auto", max_length=8)  # 'auto' or a Whisper code
    transcription_task: Literal["transcribe", "translate"] = "transcribe"
    # Use Whisper-small checkpoints fine-tuned for Hindi/Tamil/Telugu/Kannada when one of
    # those languages is detected or chosen (about 970 MB download each, on first use).
    indic_models: bool = True
    # Spoken Hindi and Urdu are hard to tell apart; this picks the script for both.
    hindustani_script: Literal["devanagari", "urdu"] = "devanagari"

    @field_validator("transcription_language")
    @classmethod
    def _known_language(cls, v: str) -> str:
        v = v.strip().lower()
        if v != "auto" and v not in whisper_languages():
            raise ValueError(f"unsupported transcription language '{v}'")
        return v

    @classmethod
    def defaults_from(cls, s: Settings) -> "AnalysisOptions":
        return cls(
            transcription=s.transcription,
            whisper_model=s.whisper_model,
            frame_interval_sec=s.frame_interval_sec,
            analysis_window_sec=s.analysis_window_sec,
            alignment_tolerance_sec=s.alignment_tolerance_sec,
            audio_event_threshold=s.audio_event_threshold,
            visual_conf_threshold=s.visual_conf_threshold,
            mismatch_threshold=s.mismatch_threshold,
            consistent_support_threshold=s.consistent_support_threshold,
            min_audio_salience=s.min_audio_salience,
        )


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
