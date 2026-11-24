"""Support classroom-scoped background AI monitoring sessions.

Revision ID: 0011_classroom_bg_monitoring
Revises: 0010_online_classroom_sessions
Create Date: 2026-11-24 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_classroom_bg_monitoring"
down_revision: str | None = "0010_online_classroom_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow classroom-scoped monitoring sessions and optional attempt_id."""
    with op.batch_alter_table("monitoring_sessions") as batch_op:
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column(
                "classroom_session_id",
                sa.Uuid(as_uuid=True),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_monitoring_sessions_classroom_session_id",
            "classroom_sessions",
            ["classroom_session_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            "ix_monitoring_sessions_classroom_session_id",
            ["classroom_session_id"],
        )
        batch_op.create_index(
            "ix_monitoring_sessions_classroom_student_status",
            ["classroom_session_id", "student_id", "status"],
        )

    with op.batch_alter_table("observation_signals") as batch_op:
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=True,
        )

    with op.batch_alter_table("monitoring_aggregates") as batch_op:
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=True,
        )


def downgrade() -> None:
    """Revert classroom monitoring columns (only safe if no classroom-only rows)."""
    with op.batch_alter_table("monitoring_aggregates") as batch_op:
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )

    with op.batch_alter_table("observation_signals") as batch_op:
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )

    with op.batch_alter_table("monitoring_sessions") as batch_op:
        batch_op.drop_index("ix_monitoring_sessions_classroom_student_status")
        batch_op.drop_index("ix_monitoring_sessions_classroom_session_id")
        batch_op.drop_constraint(
            "fk_monitoring_sessions_classroom_session_id",
            type_="foreignkey",
        )
        batch_op.drop_column("classroom_session_id")
        batch_op.alter_column(
            "attempt_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )
