"""Create online classroom session, participant, and chat tables.

Revision ID: 0010_online_classroom_sessions
Revises: 0009_mediapipe_gemini_monitoring
Create Date: 2026-11-24 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_online_classroom_sessions"
down_revision: str | None = "0009_mediapipe_gemini_monitoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create online classroom tables (sessions, participants, chat messages)."""
    op.create_table(
        "classroom_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "class_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "host_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("room_code", sa.String(length=32), nullable=False),
        sa.Column(
            "room_mode",
            sa.String(length=50),
            server_default="WEBRTC_P2P_MESH",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="SCHEDULED",
            nullable=False,
        ),
        sa.Column("scheduled_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "allow_student_mic",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "allow_student_camera",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "allow_screen_share",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_classroom_sessions_class_id",
        "classroom_sessions",
        ["class_id"],
    )
    op.create_index(
        "ix_classroom_sessions_host_id",
        "classroom_sessions",
        ["host_id"],
    )
    op.create_index(
        "ix_classroom_sessions_room_code",
        "classroom_sessions",
        ["room_code"],
        unique=True,
    )
    op.create_index(
        "ix_classroom_sessions_status",
        "classroom_sessions",
        ["status"],
    )
    op.create_index(
        "ix_classroom_sessions_scheduled_start_at",
        "classroom_sessions",
        ["scheduled_start_at"],
    )
    op.create_index(
        "ix_classroom_sessions_class_status",
        "classroom_sessions",
        ["class_id", "status"],
    )

    op.create_table(
        "classroom_participants",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "room_role",
            sa.String(length=32),
            server_default="PARTICIPANT",
            nullable=False,
        ),
        sa.Column(
            "participant_status",
            sa.String(length=32),
            server_default="LOBBY",
            nullable=False,
        ),
        sa.Column(
            "mic_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "camera_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "screen_sharing",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "session_id",
            "user_id",
            name="uq_classroom_participant_session_user",
        ),
    )
    op.create_index(
        "ix_classroom_participants_session_id",
        "classroom_participants",
        ["session_id"],
    )
    op.create_index(
        "ix_classroom_participants_user_id",
        "classroom_participants",
        ["user_id"],
    )
    op.create_index(
        "ix_classroom_participants_participant_status",
        "classroom_participants",
        ["participant_status"],
    )

    op.create_table(
        "classroom_chat_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sender_name", sa.String(length=255), nullable=False),
        sa.Column("sender_room_role", sa.String(length=32), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_classroom_chat_messages_session_id",
        "classroom_chat_messages",
        ["session_id"],
    )
    op.create_index(
        "ix_classroom_chat_messages_sender_id",
        "classroom_chat_messages",
        ["sender_id"],
    )


def downgrade() -> None:
    """Drop online classroom tables."""
    op.drop_table("classroom_chat_messages")
    op.drop_table("classroom_participants")
    op.drop_table("classroom_sessions")
