"""Create Phase 10 Teacher Intelligence schema.

Revision ID: 0007_teacher_intelligence
Revises: 0006_ai_monitoring_system
Create Date: 2026-10-05 14:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_teacher_intelligence"
down_revision: str | None = "0006_ai_monitoring_system"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Create teacher_alerts and teacher_interventions tables with indexes."""
    # 1. Create teacher_alerts table
    op.create_table(
        "teacher_alerts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "class_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "alert_type",
            sa.String(100),
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.String(50),
            server_default="MEDIUM",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(50),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column(
            "title",
            sa.String(255),
            nullable=False,
        ),
        sa.Column(
            "message",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "signal_data",
            json_type,
            nullable=True,
        ),
        sa.Column(
            "acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "acknowledged_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resolved_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "resolved_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resolution_notes",
            sa.Text(),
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
            onupdate=sa.func.now(),
            nullable=False,
        ),
    )

    # Indexes on teacher_alerts
    op.create_index(
        "ix_teacher_alerts_class_id",
        "teacher_alerts",
        ["class_id"],
    )
    op.create_index(
        "ix_teacher_alerts_student_id",
        "teacher_alerts",
        ["student_id"],
    )
    op.create_index(
        "ix_teacher_alerts_alert_type",
        "teacher_alerts",
        ["alert_type"],
    )
    op.create_index(
        "ix_teacher_alerts_severity",
        "teacher_alerts",
        ["severity"],
    )
    op.create_index(
        "ix_teacher_alerts_status",
        "teacher_alerts",
        ["status"],
    )
    op.create_index(
        "ix_teacher_alerts_class_status",
        "teacher_alerts",
        ["class_id", "status"],
    )
    op.create_index(
        "ix_teacher_alerts_student_status",
        "teacher_alerts",
        ["student_id", "status"],
    )
    op.create_index(
        "ix_teacher_alerts_dedup",
        "teacher_alerts",
        ["class_id", "student_id", "alert_type", "status"],
    )

    # 2. Create teacher_interventions table
    op.create_table(
        "teacher_interventions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "teacher_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "class_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "alert_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("teacher_alerts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "intervention_type",
            sa.String(100),
            nullable=False,
        ),
        sa.Column(
            "notes",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "action_taken",
            sa.String(255),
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
            onupdate=sa.func.now(),
            nullable=False,
        ),
    )

    # Indexes on teacher_interventions
    op.create_index(
        "ix_teacher_interventions_teacher_id",
        "teacher_interventions",
        ["teacher_id"],
    )
    op.create_index(
        "ix_teacher_interventions_student_id",
        "teacher_interventions",
        ["student_id"],
    )
    op.create_index(
        "ix_teacher_interventions_class_id",
        "teacher_interventions",
        ["class_id"],
    )
    op.create_index(
        "ix_teacher_interventions_alert_id",
        "teacher_interventions",
        ["alert_id"],
    )
    op.create_index(
        "ix_teacher_interventions_intervention_type",
        "teacher_interventions",
        ["intervention_type"],
    )
    op.create_index(
        "ix_teacher_interventions_class_student",
        "teacher_interventions",
        ["class_id", "student_id"],
    )
    op.create_index(
        "ix_teacher_interventions_teacher",
        "teacher_interventions",
        ["teacher_id", "created_at"],
    )


def downgrade() -> None:
    """Drop teacher_interventions and teacher_alerts tables."""
    op.drop_table("teacher_interventions")
    op.drop_table("teacher_alerts")
