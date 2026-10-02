"""Create Assessment System schema.

Revision ID: 0004_assessment_system
Revises: 0003_course_learning_management
Create Date: 2026-10-02 20:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_assessment_system"
down_revision: str | None = "0003_course_learning_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    """Create questions, question_options, assessments, assessment_questions,
    assessment_attempts, attempt_answers, and assessment_results tables.
    """
    # 1. Create questions table
    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "course_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "creator_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column(
            "question_type",
            sa.String(length=50),
            server_default="SINGLE_CHOICE",
            nullable=False,
        ),
        sa.Column(
            "difficulty",
            sa.String(length=50),
            server_default="MEDIUM",
            nullable=False,
        ),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("points", sa.Float(), server_default="1.0", nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="ACTIVE",
            nullable=False,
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
    op.create_index("ix_questions_course_id", "questions", ["course_id"], unique=False)
    op.create_index(
        "ix_questions_creator_id", "questions", ["creator_id"], unique=False
    )
    op.create_index(
        "ix_questions_question_type", "questions", ["question_type"], unique=False
    )
    op.create_index(
        "ix_questions_difficulty", "questions", ["difficulty"], unique=False
    )
    op.create_index("ix_questions_status", "questions", ["status"], unique=False)

    # 2. Create question_options table
    op.create_table(
        "question_options",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "question_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("option_text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "is_correct", sa.Boolean(), server_default=sa.false(), nullable=False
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
        "ix_question_options_question_id",
        "question_options",
        ["question_id"],
        unique=False,
    )

    # 3. Create assessments table
    op.create_table(
        "assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "course_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "lesson_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("lessons.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "class_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("classes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "creator_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "assessment_type",
            sa.String(length=50),
            server_default="QUIZ",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("time_limit_minutes", sa.Integer(), nullable=True),
        sa.Column("max_attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "passing_score_percentage",
            sa.Float(),
            server_default="60.0",
            nullable=False,
        ),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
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
        "ix_assessments_course_id", "assessments", ["course_id"], unique=False
    )
    op.create_index(
        "ix_assessments_lesson_id", "assessments", ["lesson_id"], unique=False
    )
    op.create_index(
        "ix_assessments_class_id", "assessments", ["class_id"], unique=False
    )
    op.create_index(
        "ix_assessments_creator_id", "assessments", ["creator_id"], unique=False
    )
    op.create_index(
        "ix_assessments_assessment_type",
        "assessments",
        ["assessment_type"],
        unique=False,
    )
    op.create_index("ix_assessments_status", "assessments", ["status"], unique=False)

    # 4. Create assessment_questions table
    op.create_table(
        "assessment_questions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), server_default="1", nullable=False),
        sa.Column("points", sa.Float(), server_default="1.0", nullable=False),
        sa.Column(
            "question_type_snapshot",
            sa.String(length=50),
            server_default="SINGLE_CHOICE",
            nullable=False,
        ),
        sa.Column("question_text_snapshot", sa.Text(), nullable=False),
        sa.Column("options_snapshot", json_type, nullable=False),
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
        "ix_assessment_questions_assessment_id",
        "assessment_questions",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        "ix_assessment_questions_question_id",
        "assessment_questions",
        ["question_id"],
        unique=False,
    )

    # 5. Create assessment_attempts table
    op.create_table(
        "assessment_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attempt_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="IN_PROGRESS",
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
            "assessment_id",
            "student_id",
            "attempt_number",
            name="uq_attempt_assessment_student_number",
        ),
    )
    op.create_index(
        "ix_assessment_attempts_assessment_id",
        "assessment_attempts",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        "ix_assessment_attempts_student_id",
        "assessment_attempts",
        ["student_id"],
        unique=False,
    )
    op.create_index(
        "ix_assessment_attempts_status",
        "assessment_attempts",
        ["status"],
        unique=False,
    )

    # 6. Create attempt_answers table
    op.create_table(
        "attempt_answers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "attempt_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("selected_option_ids", json_type, nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("score_awarded", sa.Float(), server_default="0.0", nullable=False),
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
            "attempt_id",
            "question_id",
            name="uq_attempt_question_answer",
        ),
    )
    op.create_index(
        "ix_attempt_answers_attempt_id",
        "attempt_answers",
        ["attempt_id"],
        unique=False,
    )
    op.create_index(
        "ix_attempt_answers_question_id",
        "attempt_answers",
        ["question_id"],
        unique=False,
    )

    # 7. Create assessment_results table
    op.create_table(
        "assessment_results",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "attempt_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("total_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("max_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("percentage", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("passed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("correct_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("incorrect_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("graded_at", sa.DateTime(timezone=True), nullable=False),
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
        "ix_assessment_results_attempt_id",
        "assessment_results",
        ["attempt_id"],
        unique=True,
    )
    op.create_index(
        "ix_assessment_results_assessment_id",
        "assessment_results",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        "ix_assessment_results_student_id",
        "assessment_results",
        ["student_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop assessment_results, attempt_answers, assessment_attempts,
    assessment_questions, assessments, question_options, and questions tables.
    """
    op.drop_table("assessment_results")
    op.drop_table("attempt_answers")
    op.drop_table("assessment_attempts")
    op.drop_table("assessment_questions")
    op.drop_table("assessments")
    op.drop_table("question_options")
    op.drop_table("questions")
