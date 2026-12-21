"""Add classroom_signals table for serverless HTTP WebRTC signaling fallback.

Revision ID: 0014_classroom_signaling_relay
Revises: 0013_split_teacher_student
Create Date: 2026-12-21 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014_classroom_signaling_relay"
down_revision: str | None = "0013_split_teacher_student"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create classroom_signals table and lookup indexes."""
    op.create_table(
        "classroom_signals",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("sender_id", sa.Uuid(), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("signal_type", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["classroom_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_classroom_signals_session_id",
        "classroom_signals",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        "ix_classroom_signals_sender_id",
        "classroom_signals",
        ["sender_id"],
        unique=False,
    )
    op.create_index(
        "ix_classroom_signals_target_user_id",
        "classroom_signals",
        ["target_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_classroom_signals_created_at",
        "classroom_signals",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_classroom_signals_session_id_id",
        "classroom_signals",
        ["session_id", "id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop classroom_signals indexes and table."""
    op.drop_index("ix_classroom_signals_session_id_id", table_name="classroom_signals")
    op.drop_index("ix_classroom_signals_created_at", table_name="classroom_signals")
    op.drop_index("ix_classroom_signals_target_user_id", table_name="classroom_signals")
    op.drop_index("ix_classroom_signals_sender_id", table_name="classroom_signals")
    op.drop_index("ix_classroom_signals_session_id", table_name="classroom_signals")
    op.drop_table("classroom_signals")
