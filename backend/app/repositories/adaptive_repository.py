"""Repository for Phase 8 Adaptive Learning: constant-query learning evidence loading.

Every method issues a single set-based query (no per-topic / per-attempt lookups) so
the number of queries is independent of data volume (no N+1).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentResult,
    AssessmentStatus,
    AttemptAnswer,
    AttemptStatus,
    Question,
)
from backend.app.models.auth import User
from backend.app.models.course import (
    Class,
    Course,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
)


@dataclass(frozen=True, slots=True)
class TopicInfo:
    """A learning topic. The Course domain's lesson is the topic unit."""

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    position: int
    is_accessed: bool
    is_completed: bool


@dataclass(frozen=True, slots=True)
class AssessmentInfo:
    """Published assessment usable as practice/assessment content."""

    id: uuid.UUID
    course_id: uuid.UUID
    lesson_id: uuid.UUID | None
    title: str
    assessment_type: str


@dataclass(frozen=True, slots=True)
class AnswerEvidence:
    """One graded answer with the context needed for mastery estimation."""

    attempt_id: uuid.UUID
    question_id: uuid.UUID
    is_correct: bool
    difficulty: str
    answered_at: datetime
    topic_id: uuid.UUID | None
    course_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class AttemptEvidence:
    """One graded attempt with pass/fail outcome and timing."""

    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    topic_id: uuid.UUID | None
    course_id: uuid.UUID
    passed: bool
    percentage: float
    started_at: datetime
    submitted_at: datetime | None
    time_limit_minutes: int | None


class AdaptiveRepository:
    """Data access layer providing authoritative learning evidence."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def student_exists(self, student_id: uuid.UUID) -> bool:
        """Return True when a user with the given ID exists."""
        found = await self._session.scalar(
            select(User.id).where(User.id == student_id).limit(1)
        )
        return found is not None

    async def get_enrolled_course_ids(self, student_id: uuid.UUID) -> list[uuid.UUID]:
        """Return distinct course IDs of the student's active enrollments."""
        stmt = (
            select(Class.course_id)
            .join(Enrollment, Enrollment.class_id == Class.id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .distinct()
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_teacher_scoped_course_ids(
        self, teacher_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[uuid.UUID]:
        """Courses of the student's active enrollments the teacher may inspect.

        A teacher is in scope for a course when they teach the student's class or
        created the course. An empty result means the student is out of scope.
        """
        stmt = (
            select(Class.course_id)
            .join(Enrollment, Enrollment.class_id == Class.id)
            .join(Course, Class.course_id == Course.id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
                (Class.teacher_id == teacher_id) | (Course.creator_id == teacher_id),
            )
            .distinct()
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_topics(
        self, student_id: uuid.UUID, course_ids: list[uuid.UUID]
    ) -> list[TopicInfo]:
        """Published lessons with the student's access/completion flags (one query)."""
        if not course_ids:
            return []
        stmt = (
            select(
                Lesson.id,
                Lesson.course_id,
                Lesson.title,
                Lesson.position,
                LessonProgress.id,
                LessonProgress.is_completed,
            )
            .outerjoin(
                LessonProgress,
                (LessonProgress.lesson_id == Lesson.id)
                & (LessonProgress.student_id == student_id),
            )
            .where(
                Lesson.course_id.in_(course_ids),
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.course_id, Lesson.position.asc(), Lesson.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            TopicInfo(
                id=r[0],
                course_id=r[1],
                title=r[2],
                position=r[3],
                is_accessed=r[4] is not None,
                is_completed=bool(r[5]),
            )
            for r in rows
        ]

    async def get_published_assessments(
        self, course_ids: list[uuid.UUID]
    ) -> list[AssessmentInfo]:
        """Published assessments across the given courses (one query)."""
        if not course_ids:
            return []
        stmt = (
            select(
                Assessment.id,
                Assessment.course_id,
                Assessment.lesson_id,
                Assessment.title,
                Assessment.assessment_type,
            )
            .where(
                Assessment.course_id.in_(course_ids),
                Assessment.status == AssessmentStatus.PUBLISHED.value,
            )
            .order_by(Assessment.created_at.asc(), Assessment.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            AssessmentInfo(
                id=r[0],
                course_id=r[1],
                lesson_id=r[2],
                title=r[3],
                assessment_type=r[4],
            )
            for r in rows
        ]

    async def get_graded_answers(
        self, student_id: uuid.UUID, course_ids: list[uuid.UUID]
    ) -> list[AnswerEvidence]:
        """All graded answers of the student with question difficulty (one query)."""
        if not course_ids:
            return []
        answered_at = func.coalesce(
            AssessmentAttempt.submitted_at, AssessmentAttempt.started_at
        )
        stmt = (
            select(
                AttemptAnswer.attempt_id,
                AttemptAnswer.question_id,
                AttemptAnswer.is_correct,
                Question.difficulty,
                answered_at,
                Assessment.lesson_id,
                Assessment.course_id,
            )
            .select_from(AttemptAnswer)
            .join(AssessmentAttempt, AttemptAnswer.attempt_id == AssessmentAttempt.id)
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .join(Question, AttemptAnswer.question_id == Question.id)
            .where(
                AssessmentAttempt.student_id == student_id,
                AssessmentAttempt.status == AttemptStatus.GRADED.value,
                AttemptAnswer.is_correct.is_not(None),
                Assessment.course_id.in_(course_ids),
            )
            .order_by(answered_at.asc(), AttemptAnswer.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            AnswerEvidence(
                attempt_id=r[0],
                question_id=r[1],
                is_correct=bool(r[2]),
                difficulty=r[3],
                answered_at=r[4],
                topic_id=r[5],
                course_id=r[6],
            )
            for r in rows
        ]

    async def get_graded_attempts(
        self, student_id: uuid.UUID, course_ids: list[uuid.UUID]
    ) -> list[AttemptEvidence]:
        """Graded attempts with results and assessment time limits (one query)."""
        if not course_ids:
            return []
        stmt = (
            select(
                AssessmentAttempt.id,
                AssessmentAttempt.assessment_id,
                Assessment.lesson_id,
                Assessment.course_id,
                AssessmentResult.passed,
                AssessmentResult.percentage,
                AssessmentAttempt.started_at,
                AssessmentAttempt.submitted_at,
                Assessment.time_limit_minutes,
            )
            .select_from(AssessmentAttempt)
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .join(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
            .where(
                AssessmentAttempt.student_id == student_id,
                AssessmentAttempt.status == AttemptStatus.GRADED.value,
                Assessment.course_id.in_(course_ids),
            )
            .order_by(AssessmentAttempt.started_at.asc(), AssessmentAttempt.id)
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            AttemptEvidence(
                attempt_id=r[0],
                assessment_id=r[1],
                topic_id=r[2],
                course_id=r[3],
                passed=bool(r[4]),
                percentage=float(r[5]),
                started_at=r[6],
                submitted_at=r[7],
                time_limit_minutes=r[8],
            )
            for r in rows
        ]
