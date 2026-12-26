"""Remove unused Gemini monitoring table and configuration columns.

Revision ID: 0016_remove_gemini_monitoring
Revises: 0015_exam_proctor_signaling
Create Date: 2026-12-26 11:55:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0016_remove_gemini_monitoring"
down_revision: str | None = "0015_exam_proctor_signaling"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Drop gemini_analyses table and unused Gemini columns idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "gemini_analyses" in existing_tables:
        op.drop_table("gemini_analyses")

    if "monitoring_configurations" in existing_tables:
        cols = {
            col["name"]
            for col in inspector.get_columns("monitoring_configurations")
        }
        to_drop = [
            name
            for name in (
                "gemini_analysis_enabled",
                "gemini_analysis_interval_seconds",
            )
            if name in cols
        ]
        if to_drop:
            with op.batch_alter_table("monitoring_configurations") as batch_op:
                for col_name in to_drop:
                    batch_op.drop_column(col_name)


def downgrade() -> None:
    """Restore gemini_analyses table and Gemini configuration columns."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "monitoring_configurations" in existing_tables:
        cols = {
            col["name"]
            for col in inspector.get_columns("monitoring_configurations")
        }
        with op.batch_alter_table("monitoring_configurations") as batch_op:
            if "gemini_analysis_enabled" not in cols:
                batch_op.add_column(
                    sa.Column(
                        "gemini_analysis_enabled",
                        sa.Boolean(),
                        server_default=sa.text("false"),
                        nullable=False,
                    )
                )
            if "gemini_analysis_interval_seconds" not in cols:
                batch_op.add_column(
                    sa.Column(
                        "gemini_analysis_interval_seconds",
                        sa.Float(),
                        server_default=sa.text("60.0"),
                        nullable=False,
                    )
                )

    if "gemini_analyses" not in existing_tables:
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
        op.create_index(
            "ix_gemini_analyses_session_id", "gemini_analyses", ["session_id"]
        )
        op.create_index(
            "ix_gemini_analyses_aggregate_id", "gemini_analyses", ["aggregate_id"]
        )
        op.create_index(
            "ix_gemini_analyses_student_id", "gemini_analyses", ["student_id"]
        )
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

