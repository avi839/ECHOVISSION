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


class ObjectScene(BaseModel):
    """An interval in which the set and number of visible objects stays the same."""

    index: int
    start_time: float
    end_time: float
    counts: dict[str, int]           # typical (median, smoothed) count per class
    peak_counts: dict[str, int]      # highest raw count in any single frame of the scene
    mean_confidence: dict[str, float]
    total_objects: int
    appeared: list[str]              # classes not present in the previous scene
    disappeared: list[str]           # classes present before, gone now
    count_changes: dict[str, list[int]]  # label -> [previous count, new count]
    keyframe: str
    keyframe_time: float
    frames: int


class ObjectClassSummary(BaseModel):
    label: str
    max_at_once: int        # most detections of this class in one frame
    typical_max: int        # max of the smoothed count (robust to one-frame spikes)
    first_seen: float
    last_seen: float
    seconds_present: float
    frames_seen: int
    mean_confidence: float
    brief_only: bool        # only seen in isolated single frames; may be a false detection


class ObjectReport(BaseModel):
    scenes: list[ObjectScene]
    classes: list[ObjectClassSummary]
    frames_analysed: int
    interval_sec: float
    note: str = ("Counts are YOLO detections per sampled frame. The same object in different "
                 "scenes is not recognised as the same individual, so 'max at once' is a lower "
                 "bound on distinct objects, not an exact count of unique individuals.")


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
    object_report: Optional[ObjectReport] = None  # None for results created before this feature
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
    # Small summary for dashboard cards (transcript quote, top objects/sounds); list endpoint only.
    preview: Optional[dict[str, Any]] = None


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
