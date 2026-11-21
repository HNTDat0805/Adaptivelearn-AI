"""Pydantic V2 schemas for Phase 9 AI Observational Monitoring.

Defines request/response contracts for monitoring sessions, signal telemetry ingestion,
batch packets, aggregated observation windows, structured Gemini AI analyses,
configuration management, and audit logs.
Strict Invariant: All schemas represent purely observational telemetry.
Cheating or disciplinary fields are prohibited.
"""

import re
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_FORBIDDEN_ACCUSATORY_RE = re.compile(
    r"(cheating detected|student is cheating|student is dishonest|"
    r"confirmed cheating|academic dishonesty detected|exam fraud|"
    r"phát hiện gian lận|sinh viên gian lận|kết luận gian lận)",
    re.IGNORECASE,
)


def _ensure_non_accusatory(value: str) -> str:
    """Reject accusatory or verdict-like strings from telemetry or AI summaries."""
    if _FORBIDDEN_ACCUSATORY_RE.search(value):
        raise ValueError(
            "Observational monitoring text must remain neutral and non-accusatory."
        )
    return value


class MonitoringSessionCreate(BaseModel):
    """Payload to initiate an active monitoring session for an assessment attempt."""

    model_config = ConfigDict(from_attributes=True)

    attempt_id: uuid.UUID = Field(
        ...,
        description="Assessment attempt UUID this session monitors.",
    )
    camera_state: str = Field(
        default="camera_available",
        description="Initial camera state observed on client device.",
    )
    client_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Client device environment (browser name, OS, screen dimensions).",
    )


class MonitoringSessionPause(BaseModel):
    """Payload to pause an active monitoring session."""

    reason: str | None = Field(
        default=None,
        max_length=255,
        description="Optional pause reason (e.g., student_paused_camera).",
    )


class MonitoringSessionResume(BaseModel):
    """Payload to resume a paused monitoring session."""

    camera_state: str | None = Field(
        default=None,
        max_length=50,
        description="Optional updated camera state upon resuming.",
    )


class MonitoringSessionStop(BaseModel):
    """Payload to finalize an active monitoring session."""

    reason: str | None = Field(
        default=None,
        description="Optional termination reason (e.g., attempt_submitted).",
    )


class ObservationSignalCreate(BaseModel):
    """Telemetry observation signal emitted by client sensors or detectors."""

    model_config = ConfigDict(from_attributes=True)

    signal_type: str = Field(
        ...,
        max_length=64,
        description=(
            "Telemetry signal identifier (e.g. FACE_PRESENT, NO_FACE_DETECTED)."
        ),
    )
    signal_value: str | None = Field(
        default=None,
        max_length=255,
        description="Contextual string value (e.g. looking_left, camera_disabled).",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Detection confidence score between 0.0 and 1.0.",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Time the observation was recorded in UTC.",
    )
    source: str = Field(
        default="client_detector",
        max_length=64,
        description="Originating subsystem (e.g. mediapipe_face_landmarker).",
    )
    client_event_id: str | None = Field(
        default=None,
        max_length=64,
        description=(
            "Optional client-generated idempotency identifier to prevent duplicates."
        ),
    )
    signal_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Minimal non-sensitive telemetry attributes (e.g. duration_ms).",
    )


class ObservationSignalBatchCreate(BaseModel):
    """Batch packet of observational telemetry signals to optimize throughput."""

    signals: list[ObservationSignalCreate] = Field(
        ...,
        min_length=1,
        max_length=200,
        description="List of observation signals to ingest.",
    )


class ObservationSignalResponse(BaseModel):
    """Response representation of an ingested observation signal."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    signal_type: str
    signal_value: str | None
    confidence: float
    timestamp: datetime
    source: str
    client_event_id: str | None = None
    signal_metadata: dict[str, Any] | None


class MonitoringSessionResponse(BaseModel):
    """Response model for a monitoring session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    camera_state: str
    started_at: datetime
    stopped_at: datetime | None
    paused_at: datetime | None = None
    resumed_at: datetime | None = None
    total_paused_seconds: float = 0.0
    retention_expires_at: datetime | None = None
    client_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class MonitoringSessionDetailResponse(MonitoringSessionResponse):
    """Detailed monitoring session view with signal count and recent telemetry."""

    signals_count: int = 0
    anomalies_count: int = 0
    recent_signals: list[ObservationSignalResponse] = Field(default_factory=list)


class TimelineSegment(BaseModel):
    """Contiguous interval segment representing face presence or sensor state."""

    status: str
    start: datetime
    end: datetime
    duration_seconds: float = Field(ge=0.0)
    events_count: int = Field(ge=0)


class MonitoringAggregateResponse(BaseModel):
    """Aggregated observational statistics across a monitoring session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    window_start: datetime
    window_end: datetime
    total_monitoring_duration_seconds: float
    face_presence_duration_seconds: float
    no_face_duration_seconds: float
    multiple_face_occurrences: int
    head_direction_changes: int
    possible_off_screen_gaze_duration_seconds: float
    average_detection_confidence: float
    camera_availability_ratio: float
    low_confidence_count: int
    total_events_count: int
    observation_data_quality: str
    observation_status: str
    event_counts: dict[str, int]
    head_direction_distribution: dict[str, int]
    timeline_segments: list[TimelineSegment] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class GeminiTimeRange(BaseModel):
    """ISO-8601 time interval cited in a structured Gemini observation."""

    model_config = ConfigDict(extra="forbid")

    start: str = Field(min_length=10, max_length=64)
    end: str = Field(min_length=10, max_length=64)

    @field_validator("start", "end")
    @classmethod
    def validate_iso_datetime(cls, value: str) -> str:
        clean = value.strip()
        try:
            datetime.fromisoformat(clean.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 timestamp '{value}'.") from exc
        return clean


class GeminiObservationItem(BaseModel):
    """Single observational finding extracted by Gemini from telemetry."""

    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(min_length=1, max_length=64)
    frequency: int = Field(ge=0)
    time_range: GeminiTimeRange
    confidence: float = Field(ge=0.0, le=1.0)
    interpretation: str = Field(min_length=1, max_length=1000)

    @field_validator("interpretation")
    @classmethod
    def validate_neutral_interpretation(cls, value: str) -> str:
        return _ensure_non_accusatory(value.strip())


class GeminiEngagementSignals(BaseModel):
    """Qualitative engagement signal dimensions synthesized from telemetry."""

    model_config = ConfigDict(extra="forbid")

    face_presence: str = Field(min_length=1, max_length=500)
    head_direction: str = Field(min_length=1, max_length=500)
    possible_off_screen_gaze: str = Field(min_length=1, max_length=500)
    data_quality: str = Field(min_length=1, max_length=200)

    @field_validator(
        "face_presence",
        "head_direction",
        "possible_off_screen_gaze",
        "data_quality",
    )
    @classmethod
    def validate_neutral_fields(cls, value: str) -> str:
        return _ensure_non_accusatory(value.strip())


class GeminiRecommendationItem(BaseModel):
    """Supportive instructor recommendation produced by Gemini."""

    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=1000)
    priority: Literal["low", "medium", "high"]

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, value: object) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return str(value)

    @field_validator("action", "reason")
    @classmethod
    def validate_neutral_recommendation(cls, value: str) -> str:
        return _ensure_non_accusatory(value.strip())


class GeminiStructuredAnalysisOutput(BaseModel):
    """Target strict JSON contract expected from Gemini monitoring analysis."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    analysis_summary: str = Field(min_length=1, max_length=2000)
    observations: list[GeminiObservationItem] = Field(
        default_factory=list, max_length=50
    )
    engagement_signals: GeminiEngagementSignals
    recommendations: list[GeminiRecommendationItem] = Field(
        default_factory=list, max_length=20
    )
    limitations: list[str] = Field(min_length=1, max_length=20)

    @field_validator("analysis_summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        return _ensure_non_accusatory(value.strip())

    @field_validator("limitations")
    @classmethod
    def validate_limitations(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item and item.strip()]
        if not cleaned:
            raise ValueError("At least one analysis limitation must be documented.")
        for item in cleaned:
            if len(item) > 500:
                raise ValueError("Limitation item exceeds 500 characters.")
        return cleaned


class GeminiAnalysisRequest(BaseModel):
    """Request payload to trigger a periodic or manual Gemini session analysis."""

    force: bool = Field(
        default=False,
        description=(
            "Bypass interval cooldown when explicitly requested by a teacher/admin."
        ),
    )


class GeminiAnalysisResponse(BaseModel):
    """Persisted Gemini AI monitoring analysis entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    aggregate_id: uuid.UUID | None = None
    student_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None = None
    status: str
    model_name: str
    prompt_version: str
    input_payload_bytes: int
    analysis_summary: str | None = None
    structured_output: GeminiStructuredAnalysisOutput | None = None
    observation_status: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    latency_ms: float | None = None
    analyzed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MonitoringSessionAnalysesResponse(BaseModel):
    """Combined monitoring aggregate and Gemini analysis history for a session."""

    session_id: uuid.UUID
    aggregate: MonitoringAggregateResponse | None = None
    analyses: list[GeminiAnalysisResponse] = Field(default_factory=list)


class MonitoringConfigurationResponse(BaseModel):
    """Effective AI monitoring threshold configuration (public/runtime safe)."""

    model_config = ConfigDict(from_attributes=True)

    scope_type: str = "GLOBAL"
    class_id: uuid.UUID | None = None
    mediapipe_enabled: bool
    processing_fps: float
    face_absence_threshold_seconds: float
    off_screen_gaze_threshold_seconds: float
    head_yaw_threshold_degrees: float
    head_pitch_threshold_degrees: float
    confidence_threshold: float
    gemini_analysis_enabled: bool
    gemini_analysis_interval_seconds: float
    retention_days: int


class MonitoringConfigurationUpdate(BaseModel):
    """Administrative update payload for centralized monitoring thresholds."""

    model_config = ConfigDict(extra="forbid")

    class_id: uuid.UUID | None = None
    mediapipe_enabled: bool | None = None
    processing_fps: float | None = Field(default=None, ge=0.2, le=15.0)
    face_absence_threshold_seconds: float | None = Field(default=None, gt=0.0, le=300.0)
    off_screen_gaze_threshold_seconds: float | None = Field(
        default=None, gt=0.0, le=300.0
    )
    head_yaw_threshold_degrees: float | None = Field(default=None, ge=5.0, le=75.0)
    head_pitch_threshold_degrees: float | None = Field(default=None, ge=5.0, le=75.0)
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    gemini_analysis_enabled: bool | None = None
    gemini_analysis_interval_seconds: float | None = Field(
        default=None, gt=5.0, le=3600.0
    )
    retention_days: int | None = Field(default=None, ge=1, le=3650)


class MonitoringAuditLogResponse(BaseModel):
    """Audit log entry for monitoring session inspection and retention actions."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    audit_metadata: dict[str, Any] | None = None
    created_at: datetime


class RetentionPurgeResponse(BaseModel):
    """Result of executing expired monitoring telemetry purge policy."""

    purged_sessions_count: int
    executed_at: datetime


class MonitoringSummaryResponse(BaseModel):
    """Aggregated telemetry metrics and observational signals for human review."""

    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    camera_state: str
    started_at: datetime
    stopped_at: datetime | None
    duration_seconds: float | None
    total_signals: int
    signal_counts: dict[str, int]
    anomalies: list[ObservationSignalResponse]
    aggregate: MonitoringAggregateResponse | None = None
    latest_gemini_analysis: GeminiAnalysisResponse | None = None
