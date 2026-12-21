"""Pydantic V2 schemas for Phase 9 AI Observational Monitoring.

Defines request/response contracts for monitoring sessions, signal telemetry ingestion,
batch packets, aggregated observation windows, structured Gemini AI analyses,
configuration management, and audit logs.
Strict Invariant: All schemas represent purely observational telemetry.
Cheating or disciplinary fields are prohibited.
"""

import math
import re
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUPPORTED_OBSERVATION_QUALITIES: frozenset[str] = frozenset(
    {"HIGH", "MEDIUM", "LOW", "INSUFFICIENT", "UNKNOWN"}
)

SUPPORTED_CONFIDENCE_BASES: frozenset[str] = frozenset(
    {
        "landmark_geometry_proxy",
        "model_blendshape_score",
        "hardware_state",
        "temporal_rule_ratio",
        "legacy_untyped_proxy",
        "unknown",
    }
)

HEURISTIC_CONFIDENCE_BASES: frozenset[str] = frozenset(
    {
        "landmark_geometry_proxy",
        "temporal_rule_ratio",
    }
)

_QUALITY_METADATA_BOUNDS: dict[str, tuple[float, float]] = {
    "in_bounds_ratio": (0.0, 1.0),
    "face_area_ratio": (0.0, 1.0),
    "eye_span_ratio": (0.0, 1.0),
    "luma_mean": (0.0, 255.0),
    "luma_std": (0.0, 127.5),
    "edge_energy": (0.0, 510.0),
}

_FORBIDDEN_ACCUSATORY_RE = re.compile(
    r"(cheating detected|student is cheating|student is dishonest|"
    r"confirmed cheating|academic dishonesty detected|exam fraud|"
    r"phát hiện gian lận|sinh viên gian lận|học sinh gian lận|"
    r"kết luận gian lận|vi phạm quy chế|làm việc riêng|"
    r"học sinh mất tập trung|người học mất tập trung|sinh viên mất tập trung|"
    r"bỏ học|thi hộ)",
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
    """Payload to initiate an active monitoring session for an attempt or classroom."""

    model_config = ConfigDict(from_attributes=True)

    attempt_id: uuid.UUID | None = Field(
        default=None,
        description="Assessment attempt UUID this session monitors.",
    )
    classroom_session_id: uuid.UUID | None = Field(
        default=None,
        description="Online classroom session UUID for background monitoring.",
    )
    camera_state: str = Field(
        default="camera_available",
        description="Initial camera state observed on client device.",
    )
    client_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Client device environment (browser name, OS, screen dimensions).",
    )

    @model_validator(mode="after")
    def validate_single_monitoring_target(self) -> "MonitoringSessionCreate":
        if bool(self.attempt_id) == bool(self.classroom_session_id):
            raise ValueError(
                "Exactly one of 'attempt_id' or 'classroom_session_id' "
                "must be provided."
            )
        return self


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
    quality: str | None = Field(
        default=None,
        max_length=32,
        description=(
            "Observation quality tier (HIGH, MEDIUM, LOW, INSUFFICIENT, UNKNOWN)."
        ),
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Time the observation was recorded in UTC (alias of captured_at).",
    )
    captured_at: datetime | None = Field(
        default=None,
        description="Explicit client capture timestamp in UTC.",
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
    observation_id: str | None = Field(
        default=None,
        max_length=64,
        description="Alias for client_event_id per Phase 09 observation contract.",
    )
    schema_version: str | None = Field(
        default=None,
        max_length=32,
        description="Observation payload schema version (e.g. '1.0').",
    )
    model_version: str | None = Field(
        default=None,
        max_length=64,
        description="Browser CV model version (e.g. 'face_landmarker_float16_v1').",
    )
    client_processing_version: str | None = Field(
        default=None,
        max_length=64,
        description="Browser CV processing pipeline version (e.g. 'mediapipe_cv_v1').",
    )
    signal_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Minimal non-sensitive telemetry attributes (e.g. duration_ms).",
    )

    @model_validator(mode="before")
    @classmethod
    def harmonize_legacy_and_versioned_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        merged = dict(data)
        # Harmonize captured_at <-> timestamp
        if merged.get("captured_at") is not None and "timestamp" not in data:
            merged["timestamp"] = merged["captured_at"]
        # Harmonize observation_id <-> client_event_id
        if merged.get("observation_id") and not merged.get("client_event_id"):
            merged["client_event_id"] = str(merged["observation_id"]).strip()
        return merged

    @field_validator("quality")
    @classmethod
    def validate_quality_tier(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if normalized not in SUPPORTED_OBSERVATION_QUALITIES:
            raise ValueError(
                f"Invalid observation quality '{value}'. Supported: "
                f"{sorted(SUPPORTED_OBSERVATION_QUALITIES)}"
            )
        return normalized

    @field_validator("signal_metadata")
    @classmethod
    def validate_signal_metadata_fields(
        cls, value: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        sanitized = dict(value)

        raw_basis = sanitized.get("confidence_basis")
        if raw_basis is not None:
            norm_basis = str(raw_basis).strip().lower()
            sanitized["confidence_basis"] = (
                norm_basis if norm_basis in SUPPORTED_CONFIDENCE_BASES else "unknown"
            )

        raw_qmeta = sanitized.get("quality_metadata")
        if raw_qmeta is not None:
            if not isinstance(raw_qmeta, dict):
                raise ValueError("quality_metadata must be an object when provided.")
            cleaned_q: dict[str, Any] = dict(raw_qmeta)
            for field_name, (lo, hi) in _QUALITY_METADATA_BOUNDS.items():
                val = cleaned_q.get(field_name)
                if val is None:
                    continue
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    raise ValueError(f"quality_metadata.{field_name} must be numeric.")
                num_val = float(val)
                if not math.isfinite(num_val) or num_val < lo or num_val > hi:
                    raise ValueError(
                        f"quality_metadata.{field_name} must be within [{lo}, {hi}]."
                    )
                cleaned_q[field_name] = num_val
            sanitized["quality_metadata"] = cleaned_q

        return sanitized


class ObservationSignalBatchCreate(BaseModel):
    """Batch packet of observational telemetry signals to optimize throughput."""

    schema_version: str | None = Field(
        default=None,
        max_length=32,
        description="Optional batch-level schema version override.",
    )
    model_version: str | None = Field(
        default=None,
        max_length=64,
        description="Optional batch-level CV model version override.",
    )
    client_processing_version: str | None = Field(
        default=None,
        max_length=64,
        description="Optional batch-level client processing version override.",
    )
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
    attempt_id: uuid.UUID | None = None
    student_id: uuid.UUID
    signal_type: str
    signal_value: str | None
    confidence: float
    quality: str = "HIGH"
    timestamp: datetime
    captured_at: datetime | None = None
    received_at: datetime | None = None
    source: str
    client_event_id: str | None = None
    observation_id: str | None = None
    schema_version: str = "1.0"
    model_version: str = "face_landmarker_float16_v1"
    client_processing_version: str = "mediapipe_cv_v1"
    signal_metadata: dict[str, Any] | None

    @model_validator(mode="before")
    @classmethod
    def populate_versioning_and_timestamps(cls, data: Any) -> Any:
        if isinstance(data, dict):
            meta = data.get("signal_metadata") or {}
            ts = data.get("timestamp")
            created = data.get("created_at") or meta.get("received_at") or ts
            conf = float(data.get("confidence", 1.0))
            default_q = "HIGH" if conf >= 0.8 else ("MEDIUM" if conf >= 0.5 else "LOW")
            return {
                **data,
                "captured_at": data.get("captured_at") or ts,
                "received_at": data.get("received_at") or created,
                "observation_id": data.get("observation_id")
                or data.get("client_event_id")
                or (str(data["id"]) if "id" in data else None),
                "quality": data.get("quality") or meta.get("quality") or default_q,
                "schema_version": data.get("schema_version")
                or meta.get("schema_version")
                or "1.0",
                "model_version": data.get("model_version")
                or meta.get("model_version")
                or "face_landmarker_float16_v1",
                "client_processing_version": data.get("client_processing_version")
                or meta.get("client_processing_version")
                or "mediapipe_cv_v1",
            }
        # SQLAlchemy ORM entity attributes
        meta = getattr(data, "signal_metadata", None) or {}
        ts = getattr(data, "timestamp", None)
        created = getattr(data, "created_at", None) or ts
        conf = float(getattr(data, "confidence", 1.0))
        default_q = "HIGH" if conf >= 0.8 else ("MEDIUM" if conf >= 0.5 else "LOW")
        raw_received = meta.get("received_at")
        parsed_received = created
        if isinstance(raw_received, str):
            try:
                parsed_received = datetime.fromisoformat(
                    raw_received.replace("Z", "+00:00")
                )
            except ValueError:
                parsed_received = created
        return {
            "id": data.id,
            "session_id": data.session_id,
            "attempt_id": data.attempt_id,
            "student_id": data.student_id,
            "signal_type": data.signal_type,
            "signal_value": getattr(data, "signal_value", None),
            "confidence": conf,
            "quality": str(meta.get("quality") or default_q),
            "timestamp": ts,
            "captured_at": ts,
            "received_at": parsed_received,
            "source": getattr(data, "source", "client_detector"),
            "client_event_id": getattr(data, "client_event_id", None),
            "observation_id": getattr(data, "client_event_id", None) or str(data.id),
            "schema_version": str(meta.get("schema_version") or "1.0"),
            "model_version": str(
                meta.get("model_version") or "face_landmarker_float16_v1"
            ),
            "client_processing_version": str(
                meta.get("client_processing_version") or "mediapipe_cv_v1"
            ),
            "signal_metadata": getattr(data, "signal_metadata", None),
        }


class MonitoringSessionResponse(BaseModel):
    """Response model for a monitoring session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID | None = None
    classroom_session_id: uuid.UUID | None = None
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
    proctoring_transport: Literal["websocket", "http_polling"] = "websocket"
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
    attempt_id: uuid.UUID | None = None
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
    interval_accounting: dict[str, Any] | None = None
    long_window_trends: dict[str, Any] | None = None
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


class MonitoringEventResponse(BaseModel):
    """Standardized Phase 09 temporal MonitoringEvent representation."""

    model_config = ConfigDict(from_attributes=True)

    event_id: uuid.UUID
    session_id: uuid.UUID
    type: str = Field(
        ...,
        description=(
            "Canonical MonitoringEventType (NORMAL_OBSERVATION, "
            "POSSIBLE_ATTENTION_DROP, PROLONGED_ABSENCE_SIGNAL, "
            "MULTIPLE_PERSON_SIGNAL, CAMERA_QUALITY_WARNING, INSUFFICIENT_EVIDENCE)."
        ),
    )
    event_type: str = Field(
        ...,
        description="Alias of type per Phase 09 Section 4.3 specification.",
    )
    legacy_signal_type: str | None = Field(
        default=None,
        description="Backward-compatible signal_type (e.g. ANOMALY_SUSTAINED_ABSENCE).",
    )
    occurred_at: datetime
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_summary: str
    source_observation_ids: list[str] = Field(default_factory=list)
    schema_version: str = "1.0"
    model_version: str = "face_landmarker_float16_v1"

    @field_validator("evidence_summary")
    @classmethod
    def validate_neutral_evidence(cls, value: str) -> str:
        return _ensure_non_accusatory(value.strip())


class MonitoringEventListResponse(BaseModel):
    """Paginated response of standardized MonitoringEvents for a session."""

    session_id: uuid.UUID
    items: list[MonitoringEventResponse] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0


class MonitoringVersionInfoResponse(BaseModel):
    """Supported monitoring schema, CV model, and client processing versions."""

    default_schema_version: str = "1.0"
    supported_schema_versions: list[str] = Field(default_factory=lambda: ["1.0"])
    default_model_version: str = "face_landmarker_float16_v1"
    supported_model_versions: list[str] = Field(
        default_factory=lambda: [
            "face_landmarker_float16_v1",
            "dom_fallback_v1",
            "legacy_v1",
        ]
    )
    default_client_processing_version: str = "mediapipe_cv_v1"
    supported_client_processing_versions: list[str] = Field(
        default_factory=lambda: [
            "mediapipe_cv_v1",
            "dom_detector_v1",
            "legacy_v1",
        ]
    )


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
    default_schema_version: str = "1.0"
    supported_schema_versions: list[str] = Field(default_factory=lambda: ["1.0"])
    default_model_version: str = "face_landmarker_float16_v1"
    supported_model_versions: list[str] = Field(
        default_factory=lambda: [
            "face_landmarker_float16_v1",
            "dom_fallback_v1",
            "legacy_v1",
        ]
    )
    default_client_processing_version: str = "mediapipe_cv_v1"
    supported_client_processing_versions: list[str] = Field(
        default_factory=lambda: [
            "mediapipe_cv_v1",
            "dom_detector_v1",
            "legacy_v1",
        ]
    )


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
    attempt_id: uuid.UUID | None = None
    classroom_session_id: uuid.UUID | None = None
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


StudentProctorSignalType = Literal[
    "student_online",
    "student_heartbeat",
    "student_offline",
    "proctor_webrtc_offer",
    "proctor_webrtc_ice",
    "live_telemetry",
]

WatcherProctorSignalType = Literal[
    "watcher_online",
    "watcher_heartbeat",
    "watcher_offline",
    "proctor_webrtc_request",
    "proctor_webrtc_answer",
    "proctor_webrtc_ice",
    "proctor_message",
]

MAX_PROCTOR_SIGNAL_PAYLOAD_BYTES = 32_768


class StudentProctorSignalItem(BaseModel):
    """Single ephemeral exam proctoring signaling event from student."""

    model_config = ConfigDict(extra="forbid")

    signal_type: StudentProctorSignalType
    watcher_id: str | None = Field(default=None, max_length=64)
    payload: Any = None

    @field_validator("payload")
    @classmethod
    def forbid_raw_image_frames(cls, value: Any) -> Any:
        if isinstance(value, dict) and "frame_data_url" in value:
            raise ValueError(
                "Raw camera frames (frame_data_url) must never be persisted "
                "in HTTP proctoring signaling."
            )
        return value


class StudentProctorSignalBatchCreate(BaseModel):
    """Batch of student proctoring signaling events over HTTP fallback."""

    model_config = ConfigDict(extra="forbid")

    signals: list[StudentProctorSignalItem] = Field(min_length=1, max_length=50)


class WatcherProctorSignalItem(BaseModel):
    """Single ephemeral exam proctoring signaling event from teacher/admin."""

    model_config = ConfigDict(extra="forbid")

    signal_type: WatcherProctorSignalType
    payload: Any = None


class WatcherProctorSignalBatchCreate(BaseModel):
    """Batch of inspector proctoring signaling events over HTTP fallback."""

    model_config = ConfigDict(extra="forbid")

    watcher_id: str = Field(min_length=1, max_length=64)
    signals: list[WatcherProctorSignalItem] = Field(min_length=1, max_length=50)


class ProctorSignalItemResponse(BaseModel):
    """Normalized proctoring signaling event returned by HTTP polling relay."""

    id: int
    type: str
    session_id: uuid.UUID
    watcher_id: str | None = None
    payload: Any = None
    created_at: datetime


class StudentProctorSignalSendResponse(BaseModel):
    """Ack returned when student HTTP proctoring signals are persisted."""

    accepted: int
    latest_id: int
    watching: bool
    watcher_ids: list[str] = Field(default_factory=list)
    ice_servers: list[dict[str, Any]] = Field(default_factory=list)


class StudentProctorSignalPollResponse(BaseModel):
    """Cursor-based polling response for student HTTP proctoring signaling."""

    latest_id: int
    watching: bool
    watcher_ids: list[str] = Field(default_factory=list)
    ice_servers: list[dict[str, Any]] = Field(default_factory=list)
    signals: list[ProctorSignalItemResponse] = Field(default_factory=list)


class WatcherProctorSignalSendResponse(BaseModel):
    """Ack returned when inspector HTTP proctoring signals are persisted."""

    accepted: int
    latest_id: int
    student_online: bool
    delivered: bool
    ice_servers: list[dict[str, Any]] = Field(default_factory=list)


class WatcherProctorSignalPollResponse(BaseModel):
    """Cursor-based polling response for inspector HTTP proctoring signaling."""

    latest_id: int
    student_online: bool
    ice_servers: list[dict[str, Any]] = Field(default_factory=list)
    signals: list[ProctorSignalItemResponse] = Field(default_factory=list)
