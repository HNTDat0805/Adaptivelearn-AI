"""Add exam proctoring policy and attempt violation tracking columns.

Revision ID: 0012_exam_proctoring_violations
Revises: 0011_classroom_bg_monitoring
Create Date: 2026-12-11 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0012_exam_proctoring_violations"
down_revision: str | None = "0011_classroom_bg_monitoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Add strict exam proctoring flags and attempt violation columns."""
    with op.batch_alter_table("assessments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "require_camera",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "prevent_tab_switch",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "max_violations",
                sa.Integer(),
                server_default=sa.text("3"),
                nullable=False,
            )
        )

    op.execute(
        "UPDATE assessments SET require_camera = true, prevent_tab_switch = true "
        "WHERE assessment_type = 'EXAM'"
    )

    with op.batch_alter_table("assessment_attempts") as batch_op:
        batch_op.add_column(
            sa.Column(
                "violation_count",
                sa.Integer(),
                server_default=sa.text("0"),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "violation_events",
                JSONType,
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column(
                "auto_submitted_reason",
                sa.String(length=255),
                nullable=True,
            )
        )


def downgrade() -> None:
    """Drop exam proctoring policy and attempt violation columns."""
    with op.batch_alter_table("assessment_attempts") as batch_op:
        batch_op.drop_column("auto_submitted_reason")
        batch_op.drop_column("violation_events")
        batch_op.drop_column("violation_count")

    with op.batch_alter_table("assessments") as batch_op:
        batch_op.drop_column("max_violations")
        batch_op.drop_column("prevent_tab_switch")
        batch_op.drop_column("require_camera")
