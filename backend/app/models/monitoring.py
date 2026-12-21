"""SQLAlchemy 2.0 domain persistence entities for Phase 9 AI Observational Monitoring.

Implements MonitoringSession, ObservationSignal, MonitoringAggregate,
GeminiAnalysis, MonitoringConfiguration, and MonitoringAuditLog models.
Strict Invariant: All signals are strictly observational telemetry for human review.
Automated cheating accusations and penalties are strictly prohibited.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.models.assessment import AssessmentAttempt
    from backend.app.models.auth import User
    from backend.app.models.classroom import ClassroomSession
    from backend.app.models.course import Class

# Platform JSON type: JSONB on PostgreSQL, standard JSON on SQLite
JSONType = JSON().with_variant(JSONB, "postgresql")


class MonitoringSessionStatus(StrEnum):
    """Lifecycle states of an active proctoring/monitoring session."""

    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


class CameraState(StrEnum):
    """Observational camera stream states."""

    CAMERA_AVAILABLE = "camera_available"
    CAMERA_UNAVAILABLE = "camera_unavailable"
    CAMERA_PERMISSION_DENIED = "camera_permission_denied"
    CAMERA_DISABLED = "camera_disabled"
    CAMERA_STREAM_STARTED = "camera_stream_started"
    CAMERA_STREAM_STOPPED = "camera_stream_stopped"
    CAMERA_STREAM_INTERRUPTED = "camera_stream_interrupted"
    CAMERA_ERROR = "camera_error"


class SignalType(StrEnum):
    """Taxonomy of telemetry observation signals."""

    # Camera State & Quality
    CAMERA_STATE_CHANGED = "CAMERA_STATE_CHANGED"
    CAMERA_DISABLED = "CAMERA_DISABLED"
    CAMERA_UNAVAILABLE = "CAMERA_UNAVAILABLE"
    CAMERA_STREAM_INTERRUPTED = "CAMERA_STREAM_INTERRUPTED"
    CAMERA_OCCLUDED = "CAMERA_OCCLUDED"
    LOW_VISIBILITY = "LOW_VISIBILITY"
    UNKNOWN = "UNKNOWN"

    # Face Presence & MediaPipe Landmarker Observation Events
    FACE_PRESENT = "FACE_PRESENT"
    FACE_ABSENT = "FACE_ABSENT"
    NO_FACE_DETECTED = "NO_FACE_DETECTED"
    MULTIPLE_FACES = "MULTIPLE_FACES"
    MULTIPLE_FACES_DETECTED = "MULTIPLE_FACES_DETECTED"
    FACE_DETECTION_UNCERTAIN = "FACE_DETECTION_UNCERTAIN"
    LOW_DETECTION_CONFIDENCE = "LOW_DETECTION_CONFIDENCE"

    # Head Pose, Eye State & Approximate Gaze Orientation (Observational only)
    HEAD_FORWARD = "HEAD_FORWARD"
    HEAD_AWAY = "HEAD_AWAY"
    HEAD_DOWN = "HEAD_DOWN"
    EYES_CLOSED = "EYES_CLOSED"
    PROLONGED_EYE_CLOSURE = "PROLONGED_EYE_CLOSURE"
    GAZE_FORWARD = "GAZE_FORWARD"
    GAZE_TOWARD_SCREEN = "GAZE_TOWARD_SCREEN"
    GAZE_AWAY_FROM_SCREEN = "GAZE_AWAY_FROM_SCREEN"
    ATTENTION_DIVERTED = "ATTENTION_DIVERTED"
    ATTENTION_UNCERTAIN = "ATTENTION_UNCERTAIN"
    HEAD_DIRECTION_CHANGED = "HEAD_DIRECTION_CHANGED"
    POSSIBLE_OFF_SCREEN_GAZE = "POSSIBLE_OFF_SCREEN_GAZE"
    FACIAL_EXPRESSION_DETECTED = "FACIAL_EXPRESSION_DETECTED"
    MOUTH_ACTIVITY_DETECTED = "MOUTH_ACTIVITY_DETECTED"

    # Browser & Screen Focus
    WINDOW_BLUR = "WINDOW_BLUR"
    WINDOW_FOCUS = "WINDOW_FOCUS"
    TAB_SWITCH = "TAB_SWITCH"
    EXAM_VIOLATION_WARNING = "EXAM_VIOLATION_WARNING"
    EXAM_AUTO_SUBMITTED = "EXAM_AUTO_SUBMITTED"

    # Aggregated Anomaly & Standardized Temporal Monitoring Event Signals
    ANOMALY_CAMERA_DROPOUT = "ANOMALY_CAMERA_DROPOUT"
    ANOMALY_SUSTAINED_ABSENCE = "ANOMALY_SUSTAINED_ABSENCE"
    ANOMALY_MULTIPLE_PERSONS = "ANOMALY_MULTIPLE_PERSONS"
    ANOMALY_STREAM_INTERRUPTED = "ANOMALY_STREAM_INTERRUPTED"
    ANOMALY_REPEATED_STATE = "ANOMALY_REPEATED_STATE"
    ANOMALY_INCONSISTENT_TELEMETRY = "ANOMALY_INCONSISTENT_TELEMETRY"
    NORMAL_OBSERVATION = "NORMAL_OBSERVATION"
    POSSIBLE_ATTENTION_DROP = "POSSIBLE_ATTENTION_DROP"
    PROLONGED_ABSENCE_SIGNAL = "PROLONGED_ABSENCE_SIGNAL"
    MULTIPLE_PERSON_SIGNAL = "MULTIPLE_PERSON_SIGNAL"
    CAMERA_QUALITY_WARNING = "CAMERA_QUALITY_WARNING"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class MonitoringEventType(StrEnum):
    """Standardized Phase 09 Temporal Monitoring Event taxonomy."""

    NORMAL_OBSERVATION = "NORMAL_OBSERVATION"
    POSSIBLE_ATTENTION_DROP = "POSSIBLE_ATTENTION_DROP"
    PROLONGED_ABSENCE_SIGNAL = "PROLONGED_ABSENCE_SIGNAL"
    MULTIPLE_PERSON_SIGNAL = "MULTIPLE_PERSON_SIGNAL"
    CAMERA_QUALITY_WARNING = "CAMERA_QUALITY_WARNING"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ObservationDataQuality(StrEnum):
    """Quality classification for a monitoring session's captured telemetry."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


class ObservationStatus(StrEnum):
    """Non-accusatory teacher-facing observation classification."""

    NORMAL_OBSERVATION = "NORMAL_OBSERVATION"
    OBSERVATION_REQUIRES_ATTENTION = "OBSERVATION_REQUIRES_ATTENTION"
    INSUFFICIENT_OBSERVATION_DATA = "INSUFFICIENT_OBSERVATION_DATA"
    MONITORING_UNAVAILABLE = "MONITORING_UNAVAILABLE"


class GeminiAnalysisStatus(StrEnum):
    """Execution status of a persisted Gemini AI monitoring analysis run."""

    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED_DISABLED = "SKIPPED_DISABLED"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"


class MonitoringSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Monitors telemetry associated with an assessment attempt or classroom session."""

    __tablename__ = "monitoring_sessions"

    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    classroom_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=MonitoringSessionStatus.ACTIVE.value,
        index=True,
        nullable=False,
    )
    camera_state: Mapped[str] = mapped_column(
        String(50),
        default=CameraState.CAMERA_AVAILABLE.value,
        index=True,
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    stopped_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    paused_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    total_paused_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        server_default=text("0.0"),
        nullable=False,
    )
    retention_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    client_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )

    __table_args__ = (
        Index(
            "ix_monitoring_sessions_classroom_student_status",
            "classroom_session_id",
            "student_id",
            "status",
        ),
    )

    # Relationships
    attempt: Mapped["AssessmentAttempt | None"] = relationship(
        "AssessmentAttempt",
        foreign_keys=[attempt_id],
        lazy="selectin",
    )
    classroom_session: Mapped["ClassroomSession | None"] = relationship(
        "ClassroomSession",
        foreign_keys=[classroom_session_id],
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
    signals: Mapped[list["ObservationSignal"]] = relationship(
        "ObservationSignal",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ObservationSignal.timestamp",
        lazy="selectin",
    )
    aggregates: Mapped[list["MonitoringAggregate"]] = relationship(
        "MonitoringAggregate",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="MonitoringAggregate.window_end",
        lazy="selectin",
    )
    gemini_analyses: Mapped[list["GeminiAnalysis"]] = relationship(
        "GeminiAnalysis",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="GeminiAnalysis.created_at",
        lazy="selectin",
    )


class ObservationSignal(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Discrete observational telemetry packet recorded during monitoring."""

    __tablename__ = "observation_signals"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    signal_type: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    signal_value: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    confidence: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        index=True,
        nullable=False,
    )
    source: Mapped[str] = mapped_column(
        String(64),
        default="client_detector",
        nullable=False,
    )
    client_event_id: Mapped[str | None] = mapped_column(
        String(64),
        index=True,
        nullable=True,
    )
    signal_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )

    __table_args__ = (
        Index("ix_obs_signals_session_timestamp", "session_id", "timestamp"),
        Index("ix_obs_signals_attempt_type", "attempt_id", "signal_type"),
        UniqueConstraint(
            "session_id",
            "client_event_id",
            name="uq_obs_signals_session_client_event_id",
        ),
    )

    # Relationships
    session: Mapped["MonitoringSession"] = relationship(
        "MonitoringSession",
        back_populates="signals",
        lazy="selectin",
    )
    attempt: Mapped["AssessmentAttempt | None"] = relationship(
        "AssessmentAttempt",
        foreign_keys=[attempt_id],
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )


class MonitoringAggregate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Time-windowed aggregated observational metrics for a monitoring session."""

    __tablename__ = "monitoring_aggregates"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    window_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    total_monitoring_duration_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    face_presence_duration_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    no_face_duration_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    multiple_face_occurrences: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    head_direction_changes: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    possible_off_screen_gaze_duration_seconds: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    average_detection_confidence: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    camera_availability_ratio: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    low_confidence_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    total_events_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    observation_data_quality: Mapped[str] = mapped_column(
        String(32),
        default=ObservationDataQuality.INSUFFICIENT.value,
        index=True,
        nullable=False,
    )
    observation_status: Mapped[str] = mapped_column(
        String(64),
        default=ObservationStatus.INSUFFICIENT_OBSERVATION_DATA.value,
        index=True,
        nullable=False,
    )
    event_counts: Mapped[dict[str, int]] = mapped_column(
        JSONType,
        nullable=False,
    )
    head_direction_distribution: Mapped[dict[str, int]] = mapped_column(
        JSONType,
        nullable=False,
    )
    timeline_segments: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
    )

    __table_args__ = (
        Index("ix_monitoring_agg_session_window", "session_id", "window_end"),
        Index("ix_monitoring_agg_student_created", "student_id", "created_at"),
    )

    session: Mapped["MonitoringSession"] = relationship(
        "MonitoringSession",
        back_populates="aggregates",
        lazy="selectin",
    )


class GeminiAnalysis(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persisted structured Google Gemini temporal analysis over session aggregates."""

    __tablename__ = "gemini_analyses"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    aggregate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_aggregates.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=GeminiAnalysisStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    prompt_version: Mapped[str] = mapped_column(
        String(32),
        default="v1.0",
        nullable=False,
    )
    input_payload_bytes: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    input_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )
    analysis_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    structured_output: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )
    observation_status: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    error_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    retry_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    latency_ms: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    analyzed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_gemini_analyses_session_created", "session_id", "created_at"),
        Index("ix_gemini_analyses_status_created", "status", "created_at"),
    )

    session: Mapped["MonitoringSession"] = relationship(
        "MonitoringSession",
        back_populates="gemini_analyses",
        lazy="selectin",
    )


class MonitoringConfiguration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Centralized platform or per-class threshold configuration for AI monitoring."""

    __tablename__ = "monitoring_configurations"

    scope_type: Mapped[str] = mapped_column(
        String(32),
        default="GLOBAL",
        index=True,
        nullable=False,
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classes.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    mediapipe_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    processing_fps: Mapped[float] = mapped_column(
        Float,
        default=2.0,
        nullable=False,
    )
    face_absence_threshold_seconds: Mapped[float] = mapped_column(
        Float,
        default=10.0,
        nullable=False,
    )
    off_screen_gaze_threshold_seconds: Mapped[float] = mapped_column(
        Float,
        default=15.0,
        nullable=False,
    )
    head_yaw_threshold_degrees: Mapped[float] = mapped_column(
        Float,
        default=22.0,
        nullable=False,
    )
    head_pitch_threshold_degrees: Mapped[float] = mapped_column(
        Float,
        default=20.0,
        nullable=False,
    )
    confidence_threshold: Mapped[float] = mapped_column(
        Float,
        default=0.5,
        nullable=False,
    )
    gemini_analysis_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    gemini_analysis_interval_seconds: Mapped[float] = mapped_column(
        Float,
        default=60.0,
        nullable=False,
    )
    retention_days: Mapped[int] = mapped_column(
        Integer,
        default=90,
        nullable=False,
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "scope_type",
            "class_id",
            name="uq_monitoring_config_scope_class",
        ),
    )

    class_: Mapped["Class | None"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="selectin",
    )


class MonitoringAuditLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable audit log recording sensitive monitoring access and actions."""

    __tablename__ = "monitoring_audit_logs"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    action: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    resource_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    audit_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )

    __table_args__ = (
        Index("ix_monitoring_audit_session_created", "session_id", "created_at"),
        Index("ix_monitoring_audit_actor_created", "actor_user_id", "created_at"),
    )


class ProctorSignalMessage(Base):
    """Short-lived DB-backed WebRTC signaling relay for exam proctoring.

    Privacy invariant: zero raw camera frames or video bytes are stored here.
    Only ephemeral SDP/ICE, presence heartbeats, lightweight telemetry JSON,
    and short teacher reminder strings are persisted with a 180s TTL prune.
    """

    __tablename__ = "proctor_signals"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender_role: Mapped[str] = mapped_column(String(16), nullable=False)
    watcher_id: Mapped[str | None] = mapped_column(
        String(64),
        index=True,
        nullable=True,
    )
    signal_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        index=True,
    )

    __table_args__ = (Index("ix_proctor_signals_session_id_id", "session_id", "id"),)
