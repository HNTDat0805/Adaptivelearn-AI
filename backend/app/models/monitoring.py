"""SQLAlchemy 2.0 domain persistence entities for Phase 9 AI Observational Monitoring.

Implements MonitoringSession and ObservationSignal models.
Strict Invariant: All signals are strictly observational telemetry for human review.
Automated cheating accusations and penalties are strictly prohibited.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.models.assessment import AssessmentAttempt
    from backend.app.models.auth import User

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
    CAMERA_ERROR = "camera_error"


class SignalType(StrEnum):
    """Taxonomy of telemetry observation signals."""

    # Camera State
    CAMERA_STATE_CHANGED = "CAMERA_STATE_CHANGED"

    # Face Presence
    FACE_PRESENT = "FACE_PRESENT"
    FACE_ABSENT = "FACE_ABSENT"
    MULTIPLE_FACES = "MULTIPLE_FACES"
    FACE_DETECTION_UNCERTAIN = "FACE_DETECTION_UNCERTAIN"

    # Gaze & Attention
    GAZE_FORWARD = "GAZE_FORWARD"
    ATTENTION_DIVERTED = "ATTENTION_DIVERTED"
    ATTENTION_UNCERTAIN = "ATTENTION_UNCERTAIN"

    # Browser & Screen Focus
    WINDOW_BLUR = "WINDOW_BLUR"
    WINDOW_FOCUS = "WINDOW_FOCUS"
    TAB_SWITCH = "TAB_SWITCH"

    # Aggregated Anomaly Signals (Signals only, NEVER fraud conclusions)
    ANOMALY_CAMERA_DROPOUT = "ANOMALY_CAMERA_DROPOUT"
    ANOMALY_SUSTAINED_ABSENCE = "ANOMALY_SUSTAINED_ABSENCE"
    ANOMALY_MULTIPLE_PERSONS = "ANOMALY_MULTIPLE_PERSONS"
    ANOMALY_STREAM_INTERRUPTED = "ANOMALY_STREAM_INTERRUPTED"
    ANOMALY_REPEATED_STATE = "ANOMALY_REPEATED_STATE"
    ANOMALY_INCONSISTENT_TELEMETRY = "ANOMALY_INCONSISTENT_TELEMETRY"


class MonitoringSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Monitors telemetry associated with an assessment attempt."""

    __tablename__ = "monitoring_sessions"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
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
    client_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )

    # Relationships
    attempt: Mapped["AssessmentAttempt"] = relationship(
        "AssessmentAttempt",
        foreign_keys=[attempt_id],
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


class ObservationSignal(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Discrete observational telemetry packet recorded during monitoring."""

    __tablename__ = "observation_signals"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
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
    signal_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )

    __table_args__ = (
        Index("ix_obs_signals_session_timestamp", "session_id", "timestamp"),
        Index("ix_obs_signals_attempt_type", "attempt_id", "signal_type"),
    )

    # Relationships
    session: Mapped["MonitoringSession"] = relationship(
        "MonitoringSession",
        back_populates="signals",
        lazy="selectin",
    )
    attempt: Mapped["AssessmentAttempt"] = relationship(
        "AssessmentAttempt",
        foreign_keys=[attempt_id],
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
