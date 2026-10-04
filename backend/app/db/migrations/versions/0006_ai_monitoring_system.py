"""Create Phase 9 AI Observational Monitoring schema.

Revision ID: 0006_ai_monitoring_system
Revises: 0005_student_learning_experience
Create Date: 2026-10-04 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_ai_monitoring_system"
down_revision: str | None = "0005_student_learning_experience"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Create monitoring_sessions and observation_signals tables with indexes."""
    # 1. Create monitoring_sessions table
    op.create_table(
        "monitoring_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "attempt_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(50),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column(
            "camera_state",
            sa.String(50),
            server_default="camera_available",
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "stopped_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "client_metadata",
            json_type,
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_monitoring_sessions_attempt_id",
        "monitoring_sessions",
        ["attempt_id"],
    )
    op.create_index(
        "ix_monitoring_sessions_student_id",
        "monitoring_sessions",
        ["student_id"],
    )
    op.create_index(
        "ix_monitoring_sessions_status",
        "monitoring_sessions",
        ["status"],
    )
    op.create_index(
        "ix_monitoring_sessions_camera_state",
        "monitoring_sessions",
        ["camera_state"],
    )

    # 2. Create observation_signals table
    op.create_table(
        "observation_signals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "attempt_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "signal_type",
            sa.String(64),
            nullable=False,
        ),
        sa.Column(
            "signal_value",
            sa.String(255),
            nullable=True,
        ),
        sa.Column(
            "confidence",
            sa.Float(),
            server_default=sa.text("1.0"),
            nullable=False,
        ),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.String(64),
            server_default="client_detector",
            nullable=False,
        ),
        sa.Column(
            "signal_metadata",
            json_type,
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_observation_signals_session_id",
        "observation_signals",
        ["session_id"],
    )
    op.create_index(
        "ix_observation_signals_attempt_id",
        "observation_signals",
        ["attempt_id"],
    )
    op.create_index(
        "ix_observation_signals_student_id",
        "observation_signals",
        ["student_id"],
    )
    op.create_index(
        "ix_observation_signals_signal_type",
        "observation_signals",
        ["signal_type"],
    )
    op.create_index(
        "ix_observation_signals_timestamp",
        "observation_signals",
        ["timestamp"],
    )
    op.create_index(
        "ix_obs_signals_session_timestamp",
        "observation_signals",
        ["session_id", "timestamp"],
    )
    op.create_index(
        "ix_obs_signals_attempt_type",
        "observation_signals",
        ["attempt_id", "signal_type"],
    )


def downgrade() -> None:
    """Drop observation_signals and monitoring_sessions tables."""
    op.drop_table("observation_signals")
    op.drop_table("monitoring_sessions")
