"""Add Phase 9 MediaPipe and Gemini AI monitoring schema extensions.

Revision ID: 0009_mediapipe_gemini_monitoring
Revises: 0008_refactor_rbac_two_roles
Create Date: 2026-11-21 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009_mediapipe_gemini_monitoring"
down_revision: str | None = "0008_refactor_rbac_two_roles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Extend monitoring schema with aggregate, Gemini, config, and audit tables."""
    # 1. Extend monitoring_sessions cleanly across PostgreSQL & SQLite
    with op.batch_alter_table("monitoring_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "total_paused_seconds",
                sa.Float(),
                server_default=sa.text("0.0"),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("retention_expires_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index(
            "ix_monitoring_sessions_retention_expires_at",
            ["retention_expires_at"],
        )

    # 2. Extend observation_signals with idempotency client_event_id
    with op.batch_alter_table("observation_signals") as batch_op:
        batch_op.add_column(
            sa.Column("client_event_id", sa.String(length=64), nullable=True)
        )
        batch_op.create_index(
            "ix_observation_signals_client_event_id",
            ["client_event_id"],
        )
        batch_op.create_unique_constraint(
            "uq_obs_signals_session_client_event_id",
            ["session_id", "client_event_id"],
        )

    # 3. Create monitoring_aggregates
    op.create_table(
        "monitoring_aggregates",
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
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_monitoring_duration_seconds", sa.Float(), nullable=False),
        sa.Column("face_presence_duration_seconds", sa.Float(), nullable=False),
        sa.Column("no_face_duration_seconds", sa.Float(), nullable=False),
        sa.Column("multiple_face_occurrences", sa.Integer(), nullable=False),
        sa.Column("head_direction_changes", sa.Integer(), nullable=False),
        sa.Column(
            "possible_off_screen_gaze_duration_seconds", sa.Float(), nullable=False
        ),
        sa.Column("average_detection_confidence", sa.Float(), nullable=False),
        sa.Column("camera_availability_ratio", sa.Float(), nullable=False),
        sa.Column("low_confidence_count", sa.Integer(), nullable=False),
        sa.Column("total_events_count", sa.Integer(), nullable=False),
        sa.Column("observation_data_quality", sa.String(length=32), nullable=False),
        sa.Column("observation_status", sa.String(length=64), nullable=False),
        sa.Column("event_counts", json_type, nullable=False),
        sa.Column("head_direction_distribution", json_type, nullable=False),
        sa.Column("timeline_segments", json_type, nullable=False),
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
        "ix_monitoring_aggregates_session_id",
        "monitoring_aggregates",
        ["session_id"],
    )
    op.create_index(
        "ix_monitoring_aggregates_attempt_id",
        "monitoring_aggregates",
        ["attempt_id"],
    )
    op.create_index(
        "ix_monitoring_aggregates_student_id",
        "monitoring_aggregates",
        ["student_id"],
    )
    op.create_index(
        "ix_monitoring_aggregates_observation_data_quality",
        "monitoring_aggregates",
        ["observation_data_quality"],
    )
    op.create_index(
        "ix_monitoring_aggregates_observation_status",
        "monitoring_aggregates",
        ["observation_status"],
    )
    op.create_index(
        "ix_monitoring_agg_session_window",
        "monitoring_aggregates",
        ["session_id", "window_end"],
    )
    op.create_index(
        "ix_monitoring_agg_student_created",
        "monitoring_aggregates",
        ["student_id", "created_at"],
    )

    # 4. Create gemini_analyses
    op.create_table(
        "gemini_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "aggregate_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitoring_aggregates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("input_payload_bytes", sa.Integer(), nullable=False),
        sa.Column("input_snapshot", json_type, nullable=True),
        sa.Column("analysis_summary", sa.Text(), nullable=True),
        sa.Column("structured_output", json_type, nullable=True),
        sa.Column("observation_status", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_gemini_analyses_session_id", "gemini_analyses", ["session_id"])
    op.create_index(
        "ix_gemini_analyses_aggregate_id", "gemini_analyses", ["aggregate_id"]
    )
    op.create_index("ix_gemini_analyses_student_id", "gemini_analyses", ["student_id"])
    op.create_index(
        "ix_gemini_analyses_requested_by_user_id",
        "gemini_analyses",
        ["requested_by_user_id"],
    )
    op.create_index("ix_gemini_analyses_status", "gemini_analyses", ["status"])
    op.create_index(
        "ix_gemini_analyses_session_created",
        "gemini_analyses",
        ["session_id", "created_at"],
    )
    op.create_index(
        "ix_gemini_analyses_status_created",
        "gemini_analyses",
        ["status", "created_at"],
    )

    # 5. Create monitoring_configurations
    op.create_table(
        "monitoring_configurations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column(
            "class_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("mediapipe_enabled", sa.Boolean(), nullable=False),
        sa.Column("processing_fps", sa.Float(), nullable=False),
        sa.Column("face_absence_threshold_seconds", sa.Float(), nullable=False),
        sa.Column("off_screen_gaze_threshold_seconds", sa.Float(), nullable=False),
        sa.Column("head_yaw_threshold_degrees", sa.Float(), nullable=False),
        sa.Column("head_pitch_threshold_degrees", sa.Float(), nullable=False),
        sa.Column("confidence_threshold", sa.Float(), nullable=False),
        sa.Column("gemini_analysis_enabled", sa.Boolean(), nullable=False),
        sa.Column("gemini_analysis_interval_seconds", sa.Float(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column(
            "updated_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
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
        sa.UniqueConstraint(
            "scope_type",
            "class_id",
            name="uq_monitoring_config_scope_class",
        ),
    )
    op.create_index(
        "ix_monitoring_configurations_scope_type",
        "monitoring_configurations",
        ["scope_type"],
    )
    op.create_index(
        "ix_monitoring_configurations_class_id",
        "monitoring_configurations",
        ["class_id"],
    )

    # 6. Create monitoring_audit_logs
    op.create_table(
        "monitoring_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "actor_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("audit_metadata", json_type, nullable=True),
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
        "ix_monitoring_audit_logs_actor_user_id",
        "monitoring_audit_logs",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_monitoring_audit_logs_session_id",
        "monitoring_audit_logs",
        ["session_id"],
    )
    op.create_index(
        "ix_monitoring_audit_logs_action",
        "monitoring_audit_logs",
        ["action"],
    )
    op.create_index(
        "ix_monitoring_audit_session_created",
        "monitoring_audit_logs",
        ["session_id", "created_at"],
    )
    op.create_index(
        "ix_monitoring_audit_actor_created",
        "monitoring_audit_logs",
        ["actor_user_id", "created_at"],
    )


def downgrade() -> None:
    """Revert Phase 9 MediaPipe and Gemini AI monitoring schema extensions."""
    op.drop_table("monitoring_audit_logs")
    op.drop_table("monitoring_configurations")
    op.drop_table("gemini_analyses")
    op.drop_table("monitoring_aggregates")

    with op.batch_alter_table("observation_signals") as batch_op:
        batch_op.drop_constraint(
            "uq_obs_signals_session_client_event_id", type_="unique"
        )
        batch_op.drop_index("ix_observation_signals_client_event_id")
        batch_op.drop_column("client_event_id")

    with op.batch_alter_table("monitoring_sessions") as batch_op:
        batch_op.drop_index("ix_monitoring_sessions_retention_expires_at")
        batch_op.drop_column("retention_expires_at")
        batch_op.drop_column("total_paused_seconds")
        batch_op.drop_column("resumed_at")
        batch_op.drop_column("paused_at")
