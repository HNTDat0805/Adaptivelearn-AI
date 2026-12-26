"""Add head_down and eye_closure duration thresholds to monitoring_configurations.

Revision ID: 0017_monitoring_durations
Revises: 0016_remove_gemini_monitoring
Create Date: 2026-12-26 15:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017_monitoring_durations"
down_revision: str | None = "0016_remove_gemini_monitoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add head_down_threshold_seconds and eye_closure_threshold_seconds columns."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "monitoring_configurations" not in set(inspector.get_table_names()):
        return

    cols = {col["name"] for col in inspector.get_columns("monitoring_configurations")}
    to_add: list[sa.Column[float]] = []
    if "head_down_threshold_seconds" not in cols:
        to_add.append(
            sa.Column(
                "head_down_threshold_seconds",
                sa.Float(),
                server_default=sa.text("12.0"),
                nullable=False,
            )
        )
    if "eye_closure_threshold_seconds" not in cols:
        to_add.append(
            sa.Column(
                "eye_closure_threshold_seconds",
                sa.Float(),
                server_default=sa.text("3.0"),
                nullable=False,
            )
        )

    if to_add:
        with op.batch_alter_table("monitoring_configurations") as batch_op:
            for column in to_add:
                batch_op.add_column(column)


def downgrade() -> None:
    """Drop head_down_threshold_seconds and eye_closure_threshold_seconds columns."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "monitoring_configurations" not in set(inspector.get_table_names()):
        return

    cols = {col["name"] for col in inspector.get_columns("monitoring_configurations")}
    to_drop = [
        name
        for name in ("eye_closure_threshold_seconds", "head_down_threshold_seconds")
        if name in cols
    ]
    if to_drop:
        with op.batch_alter_table("monitoring_configurations") as batch_op:
            for col_name in to_drop:
                batch_op.drop_column(col_name)
