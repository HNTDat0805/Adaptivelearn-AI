"""SQLAlchemy 2.0 domain persistence entities for Phase 10 Teacher Intelligence.

Defines TeacherAlert (for real-time actionable teacher signals) and
TeacherIntervention (for structured teacher-led educational interventions).
Strict Invariant: All monitoring-derived alerts are strictly observational signals.
Cheating or malpractice verdicts are strictly prohibited.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.models.auth import User
    from backend.app.models.course import Class

# Platform JSON type: JSONB on PostgreSQL, standard JSON on SQLite
JSONType = JSON().with_variant(JSONB, "postgresql")


class AlertStatus(StrEnum):
    """Lifecycle states for teacher alerts."""

    ACTIVE = "ACTIVE"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class AlertSeverity(StrEnum):
    """Urgency / severity tiers for teacher alerts."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertType(StrEnum):
    """Taxonomy of teacher intelligence alert triggers."""

    ENGAGEMENT_DROP = "ENGAGEMENT_DROP"
    PROLONGED_INACTIVITY = "PROLONGED_INACTIVITY"
    POOR_PERFORMANCE = "POOR_PERFORMANCE"
    DIFFICULTY_MISMATCH = "DIFFICULTY_MISMATCH"
    MONITORING_ANOMALY = "MONITORING_ANOMALY"


class InterventionType(StrEnum):
    """Taxonomy of teacher educational intervention actions."""

    CONTACTED_STUDENT = "CONTACTED_STUDENT"
    RECOMMENDED_REMEDIATION = "RECOMMENDED_REMEDIATION"
    ADJUSTED_SUPPORT = "ADJUSTED_SUPPORT"
    REVIEWED_ALERT = "REVIEWED_ALERT"
    EXTENDED_DEADLINE = "EXTENDED_DEADLINE"
    OTHER = "OTHER"


class TeacherAlert(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Actionable alert requiring teacher visibility or intervention."""

    __tablename__ = "teacher_alerts"

    class_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    alert_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    severity: Mapped[str] = mapped_column(
        String(50),
        default=AlertSeverity.MEDIUM.value,
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=AlertStatus.ACTIVE.value,
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    signal_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONType,
        nullable=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolution_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    __table_args__ = (
        Index("ix_teacher_alerts_class_status", "class_id", "status"),
        Index("ix_teacher_alerts_student_status", "student_id", "status"),
        Index(
            "ix_teacher_alerts_dedup", "class_id", "student_id", "alert_type", "status"
        ),
    )

    # Relationships
    class_: Mapped["Class"] = relationship(
        "Class",
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
    acknowledger: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[acknowledged_by],
        lazy="selectin",
    )
    resolver: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[resolved_by],
        lazy="selectin",
    )
    interventions: Mapped[list["TeacherIntervention"]] = relationship(
        "TeacherIntervention",
        back_populates="alert",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class TeacherIntervention(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Audit log of teacher-initiated interventions for students."""

    __tablename__ = "teacher_interventions"

    teacher_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("teacher_alerts.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    intervention_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    notes: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    action_taken: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    __table_args__ = (
        Index("ix_teacher_interventions_class_student", "class_id", "student_id"),
        Index("ix_teacher_interventions_teacher", "teacher_id", "created_at"),
    )

    # Relationships
    teacher: Mapped["User"] = relationship(
        "User",
        foreign_keys=[teacher_id],
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
    class_: Mapped["Class"] = relationship(
        "Class",
        lazy="selectin",
    )
    alert: Mapped["TeacherAlert | None"] = relationship(
        "TeacherAlert",
        back_populates="interventions",
        lazy="selectin",
    )
