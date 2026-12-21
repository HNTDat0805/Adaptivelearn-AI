"""Add proctor_signals table for serverless HTTP exam proctoring signaling.

Revision ID: 0015_exam_proctor_signaling
Revises: 0014_classroom_signaling_relay
Create Date: 2026-12-21 14:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_exam_proctor_signaling"
down_revision: str | None = "0014_classroom_signaling_relay"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create proctor_signals table and lookup indexes."""
    op.create_table(
        "proctor_signals",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("sender_role", sa.String(length=16), nullable=False),
        sa.Column("watcher_id", sa.String(length=64), nullable=True),
        sa.Column("signal_type", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["monitoring_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_proctor_signals_session_id",
        "proctor_signals",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        "ix_proctor_signals_watcher_id",
        "proctor_signals",
        ["watcher_id"],
        unique=False,
    )
    op.create_index(
        "ix_proctor_signals_created_at",
        "proctor_signals",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_proctor_signals_session_id_id",
        "proctor_signals",
        ["session_id", "id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop proctor_signals indexes and table."""
    op.drop_index("ix_proctor_signals_session_id_id", table_name="proctor_signals")
    op.drop_index("ix_proctor_signals_created_at", table_name="proctor_signals")
    op.drop_index("ix_proctor_signals_watcher_id", table_name="proctor_signals")
    op.drop_index("ix_proctor_signals_session_id", table_name="proctor_signals")
    op.drop_table("proctor_signals")

