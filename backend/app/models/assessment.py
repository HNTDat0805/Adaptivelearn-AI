"""SQLAlchemy 2.0 domain persistence entities for Assessment System.

Defines Question Bank, Question Options, Assessment, Assessment Questions (Snapshots),
Assessment Attempts, Attempt Answers, and Assessment Results.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from backend.app.models.auth import User
from backend.app.models.course import Class, Course, Lesson

if TYPE_CHECKING:
    from backend.app.models.monitoring import MonitoringSession

# Platform JSON type: JSONB on PostgreSQL, standard JSON on SQLite
JSONType = JSON().with_variant(JSONB, "postgresql")


class QuestionType(StrEnum):
    """Supported question types for assessment items."""

    SINGLE_CHOICE = "SINGLE_CHOICE"
    MULTIPLE_CHOICE = "MULTIPLE_CHOICE"
    TRUE_FALSE = "TRUE_FALSE"


class QuestionDifficulty(StrEnum):
    """Cognitive difficulty tier for question taxonomy."""

    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class QuestionStatus(StrEnum):
    """Lifecycle states for questions in the question bank."""

    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class AssessmentType(StrEnum):
    """Classification of educational assessments."""

    ASSIGNMENT = "ASSIGNMENT"
    QUIZ = "QUIZ"
    EXAM = "EXAM"


class AssessmentStatus(StrEnum):
    """Lifecycle states for assessments."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    CLOSED = "CLOSED"
    ARCHIVED = "ARCHIVED"


class AttemptStatus(StrEnum):
    """Execution status states for student assessment attempts."""

    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    GRADED = "GRADED"
    EXPIRED = "EXPIRED"


# ==============================================================================
# QUESTION BANK ENTITIES
# ==============================================================================


class Question(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Question entity belonging to a Course curriculum question bank."""

    __tablename__ = "questions"

    course_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    question_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    question_type: Mapped[str] = mapped_column(
        String(50),
        default=QuestionType.SINGLE_CHOICE.value,
        index=True,
        nullable=False,
    )
    difficulty: Mapped[str] = mapped_column(
        String(50),
        default=QuestionDifficulty.MEDIUM.value,
        index=True,
        nullable=False,
    )
    explanation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    points: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=QuestionStatus.ACTIVE.value,
        index=True,
        nullable=False,
    )

    # Relationships
    course: Mapped["Course"] = relationship(
        "Course",
        foreign_keys=[course_id],
        lazy="selectin",
    )
    creator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[creator_id],
        lazy="selectin",
    )
    options: Mapped[list["QuestionOption"]] = relationship(
        "QuestionOption",
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="QuestionOption.position",
        lazy="selectin",
    )


class QuestionOption(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Answer choice item attached to a Question."""

    __tablename__ = "question_options"

    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    option_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    position: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    is_correct: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Relationships
    question: Mapped["Question"] = relationship(
        "Question",
        back_populates="options",
        lazy="selectin",
    )


# ==============================================================================
# ASSESSMENT ENTITIES
# ==============================================================================


class Assessment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Assessment entity supporting Assignment, Quiz, and Exam configurations."""

    __tablename__ = "assessments"

    course_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lessons.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    class_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("classes.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    assessment_type: Mapped[str] = mapped_column(
        String(50),
        default=AssessmentType.QUIZ.value,
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=AssessmentStatus.DRAFT.value,
        index=True,
        nullable=False,
    )
    time_limit_minutes: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    passing_score_percentage: Mapped[float] = mapped_column(
        Float,
        default=60.0,
        nullable=False,
    )
    start_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    end_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    require_camera: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    prevent_tab_switch: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    max_violations: Mapped[int] = mapped_column(
        Integer,
        default=3,
        server_default=text("3"),
        nullable=False,
    )

    # Relationships
    course: Mapped["Course"] = relationship(
        "Course",
        foreign_keys=[course_id],
        lazy="selectin",
    )
    lesson: Mapped["Lesson | None"] = relationship(
        "Lesson",
        foreign_keys=[lesson_id],
        lazy="selectin",
    )
    class_: Mapped["Class | None"] = relationship(
        "Class",
        foreign_keys=[class_id],
        lazy="selectin",
    )
    creator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[creator_id],
        lazy="selectin",
    )
    assessment_questions: Mapped[list["AssessmentQuestion"]] = relationship(
        "AssessmentQuestion",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="AssessmentQuestion.position",
        lazy="selectin",
    )
    attempts: Mapped[list["AssessmentAttempt"]] = relationship(
        "AssessmentAttempt",
        back_populates="assessment",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class AssessmentQuestion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Link bridging Assessment to a Question with immutable snapshot semantics."""

    __tablename__ = "assessment_questions"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    position: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    points: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False,
    )
    # Snapshots prevent downstream Question Bank edits from corrupting attempts
    question_type_snapshot: Mapped[str] = mapped_column(
        String(50),
        default=QuestionType.SINGLE_CHOICE.value,
        nullable=False,
    )
    question_text_snapshot: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    options_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType,
        nullable=False,
    )

    # Relationships
    assessment: Mapped["Assessment"] = relationship(
        "Assessment",
        back_populates="assessment_questions",
        lazy="selectin",
    )
    question: Mapped["Question"] = relationship(
        "Question",
        foreign_keys=[question_id],
        lazy="selectin",
    )


# ==============================================================================
# ATTEMPT & SUBMISSION ENTITIES
# ==============================================================================


class AssessmentAttempt(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Student attempt instance for an Assessment."""

    __tablename__ = "assessment_attempts"

    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default=AttemptStatus.IN_PROGRESS.value,
        index=True,
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    violation_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    violation_events: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONType,
        nullable=True,
    )
    auto_submitted_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "student_id",
            "attempt_number",
            name="uq_attempt_assessment_student_number",
        ),
    )

    # Relationships
    assessment: Mapped["Assessment"] = relationship(
        "Assessment",
        back_populates="attempts",
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
    answers: Mapped[list["AttemptAnswer"]] = relationship(
        "AttemptAnswer",
        back_populates="attempt",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    result: Mapped["AssessmentResult | None"] = relationship(
        "AssessmentResult",
        back_populates="attempt",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    monitoring_sessions: Mapped[list["MonitoringSession"]] = relationship(
        "MonitoringSession",
        back_populates="attempt",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class AttemptAnswer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Individual question answer recorded for an assessment attempt."""

    __tablename__ = "attempt_answers"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    selected_option_ids: Mapped[list[str]] = mapped_column(
        JSONType,
        nullable=False,
    )
    is_correct: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    score_awarded: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "attempt_id",
            "question_id",
            name="uq_attempt_question_answer",
        ),
    )

    # Relationships
    attempt: Mapped["AssessmentAttempt"] = relationship(
        "AssessmentAttempt",
        back_populates="answers",
        lazy="selectin",
    )
    question: Mapped["Question"] = relationship(
        "Question",
        foreign_keys=[question_id],
        lazy="selectin",
    )


class AssessmentResult(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Final graded result and evaluation summary for an assessment attempt."""

    __tablename__ = "assessment_results"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    total_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    max_score: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    percentage: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        nullable=False,
    )
    passed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    correct_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    incorrect_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    graded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    attempt: Mapped["AssessmentAttempt"] = relationship(
        "AssessmentAttempt",
        back_populates="result",
        lazy="selectin",
    )
    assessment: Mapped["Assessment"] = relationship(
        "Assessment",
        foreign_keys=[assessment_id],
        lazy="selectin",
    )
    student: Mapped["User"] = relationship(
        "User",
        foreign_keys=[student_id],
        lazy="selectin",
    )
