"""Add nullable deferred file_content binary fallback column to documents.

Revision ID: 0018_document_file_content
Revises: 0017_monitoring_durations
Create Date: 2026-12-26 15:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018_document_file_content"
down_revision: str | None = "0017_monitoring_durations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Idempotently add nullable file_content column to documents."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "documents" not in set(inspector.get_table_names()):
        return

    cols = {col["name"] for col in inspector.get_columns("documents")}
    if "file_content" not in cols:
        with op.batch_alter_table("documents") as batch_op:
            batch_op.add_column(
                sa.Column("file_content", sa.LargeBinary(), nullable=True)
            )


def downgrade() -> None:
    """Idempotently drop file_content column from documents."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "documents" not in set(inspector.get_table_names()):
        return

    cols = {col["name"] for col in inspector.get_columns("documents")}
    if "file_content" in cols:
        with op.batch_alter_table("documents") as batch_op:
            batch_op.drop_column("file_content")

