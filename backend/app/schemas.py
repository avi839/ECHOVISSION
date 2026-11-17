"""Pydantic schemas shared by the pipeline, API and reports."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"


class Outcome(str, Enum):
    consistent = "consistent"
    potential_mismatch = "potential_mismatch"
    insufficient_evidence = "insufficient_evidence"


class Modality(str, Enum):
    audio = "audio"
    visual = "visual"


class BBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class Detection(BaseModel):
    """A single object detection in one sampled frame."""

    label: str
    confidence: float
    bbox: BBox  # normalised 0..1 coordinates
    timestamp: float
    frame_index: int


class Event(BaseModel):
    """A timestamped event in one modality (the unit the aligner works on)."""

    id: str
    modality: Modality
    label: str
    category: str
    start_time: float
    end_time: float
    confidence: float  # max score/confidence over the event interval
    mean_confidence: float
    source: str  # model name / provenance
    details: dict[str, Any] = Field(default_factory=dict)


class TranscriptSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float
    confidence: float  # exp(avg_logprob): rough per-token probability, not calibrated
    low_confidence: bool
    flags: list[str] = Field(default_factory=list)


class Transcript(BaseModel):
    status: str  # completed | skipped | failed
    reason: Optional[str] = None
    model: Optional[str] = None
    task: str = "transcribe"
    language: Optional[str] = None
    language_name: Optional[str] = None
    language_probability: Optional[float] = None
    language_forced: bool = False
    notes: list[str] = Field(default_factory=list)
    segments: list[TranscriptSegment] = Field(default_factory=list)
    text: str = ""
    processing_sec: float = 0.0


class AudioFrameScores(BaseModel):
    """Top-k audio labels for one model frame (used for charts/evidence)."""

    start_time: float
    end_time: float
    labels: list[tuple[str, float]]


class QualityFlags(BaseModel):
    """Per-window media-quality indicators."""

    audio_rms_db: Optional[float] = None
    audio_clipping_ratio: Optional[float] = None
    mean_brightness: Optional[float] = None
    sharpness: Optional[float] = None
    issues: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    event_id: str
    modality: Modality
    label: str
    category: str
    confidence: float
    start_time: float
    end_time: float


class AudioAssessment(BaseModel):
    """How the fusion engine judged one audio event within a window."""

    event_id: str
    label: str
    category: str
    salience: float
    support: float
    supported_by: list[str]
    offscreen_prior: float
    groundable: bool
    contradiction: float
    note: str


class Segment(BaseModel):
    index: int
    start_time: float
    end_time: float
    outcome: Outcome
    mismatch_score: float
    support_score: float
    evidence_strength: float
    visual_events: list[EvidenceItem]
    audio_events: list[EvidenceItem]
    assessments: list[AudioAssessment] = Field(default_factory=list)
    explanation: str
    uncertainty_reasons: list[str]
    quality: QualityFlags = Field(default_factory=QualityFlags)
    keyframe: Optional[str] = None  # annotated frame filename
    speech_text: Optional[str] = None  # transcript text overlapping this segment


class MediaInfo(BaseModel):
    duration: float
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: Optional[str]
    has_audio: bool
    audio_sample_rate: Optional[int]
    container: str
    size_bytes: int
    av_start_offset: float = 0.0  # audio start - video start (sync offset)


class AnalysisResult(BaseModel):
    job_id: str
    status: JobStatus
    overall_outcome: Outcome
    overall_explanation: str
    media: MediaInfo
    options: dict[str, Any]
    segments: list[Segment]
    windows: list[dict[str, Any]]
    events: list[Event]
    audio_timeline: list[AudioFrameScores]
    transcript: Optional[Transcript] = None  # None for results created before STT existed
    sampled_frames: list[dict[str, Any]]
    summary: dict[str, Any]
    models: dict[str, str]
    processing: dict[str, Any]
    limitations: list[str]


class JobOut(BaseModel):
    job_id: str
    status: JobStatus
    stage: str
    progress: float
    original_filename: str
    created_at: str
    updated_at: str
    error: Optional[str] = None
    overall_outcome: Optional[Outcome] = None
    duration: Optional[float] = None
    options: dict[str, Any] = Field(default_factory=dict)


class FeedbackVerdict(str, Enum):
    useful = "useful"
    incorrect = "incorrect"
    uncertain = "uncertain"


class FeedbackIn(BaseModel):
    segment_index: Optional[int] = Field(None, ge=0)
    verdict: FeedbackVerdict
    comment: str = Field("", max_length=2000)


class FeedbackOut(FeedbackIn):
    id: int
    job_id: str
    created_at: str
