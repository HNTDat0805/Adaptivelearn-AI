"""SQLAlchemy 2.0 domain persistence entities for Online Classroom Sessions.

Supports teacher-led virtual classroom lifecycle
(SCHEDULED -> LOBBY -> LIVE -> ENDED / CANCELLED),
participant roster and media state synchronization, and persisted chat messages.
Real-time audio/video transport uses client-side WebRTC P2P mesh signaling over a
dedicated classroom WebSocket channel (separate from exam monitoring).
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.models.auth import User
    from backend.app.models.course import Class


class ClassroomRoomMode(StrEnum):
    """Supported transport topologies for online classroom rooms."""

    WEBRTC_P2P_MESH = "WEBRTC_P2P_MESH"


class ClassroomSessionStatus(StrEnum):
    """Lifecycle states for online classroom sessions."""

    SCHEDULED = "SCHEDULED"
    LOBBY = "LOBBY"
    LIVE = "LIVE"
    ENDED = "ENDED"
    CANCELLED = "CANCELLED"


class ClassroomParticipantRole(StrEnum):
    """Room-scoped participant role mapped from class ownership or enrollment."""

    HOST = "HOST"
    PARTICIPANT = "PARTICIPANT"


class ClassroomParticipantStatus(StrEnum):
    """Presence states for a participant inside a classroom session."""

    LOBBY = "LOBBY"
    JOINED = "JOINED"
    LEFT = "LEFT"


class ClassroomSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persistent online classroom session anchored to an LMS class cohort."""

    __tablename__ = "classroom_sessions"

    class_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    host_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    room_code: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        index=True,
        nullable=False,
    )
    room_mode: Mapped[str] = mapped_column(
        String(50),
        default=ClassroomRoomMode.WEBRTC_P2P_MESH.value,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=ClassroomSessionStatus.SCHEDULED.value,
        index=True,
        nullable=False,
    )
    scheduled_start_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    allow_student_mic: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    allow_student_camera: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    allow_screen_share: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    __table_args__ = (
        Index("ix_classroom_sessions_class_status", "class_id", "status"),
    )

    # Relationships
    class_: Mapped["Class"] = relationship("Class", lazy="selectin")
    host: Mapped["User"] = relationship("User", foreign_keys=[host_id], lazy="selectin")
    participants: Mapped[list["ClassroomParticipant"]] = relationship(
        "ClassroomParticipant",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    chat_messages: Mapped[list["ClassroomChatMessage"]] = relationship(
        "ClassroomChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ClassroomChatMessage.created_at",
        lazy="selectin",
    )


class ClassroomParticipant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Participant state and media controls inside a classroom session."""

    __tablename__ = "classroom_participants"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    room_role: Mapped[str] = mapped_column(
        String(32),
        default=ClassroomParticipantRole.PARTICIPANT.value,
        nullable=False,
    )
    participant_status: Mapped[str] = mapped_column(
        String(32),
        default=ClassroomParticipantStatus.LOBBY.value,
        index=True,
        nullable=False,
    )
    mic_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    camera_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    screen_sharing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "user_id",
            name="uq_classroom_participant_session_user",
        ),
    )

    session: Mapped["ClassroomSession"] = relationship(
        "ClassroomSession",
        back_populates="participants",
        lazy="selectin",
    )
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], lazy="selectin")


class ClassroomChatMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persisted in-room chat message for a classroom session."""

    __tablename__ = "classroom_chat_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sender_room_role: Mapped[str] = mapped_column(String(32), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)

    session: Mapped["ClassroomSession"] = relationship(
        "ClassroomSession",
        back_populates="chat_messages",
        lazy="selectin",
    )


class ClassroomSignalMessage(Base):
    """Short-lived DB-backed WebRTC signaling relay for multi-instance serverless."""

    __tablename__ = "classroom_signals"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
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

    __table_args__ = (Index("ix_classroom_signals_session_id_id", "session_id", "id"),)
