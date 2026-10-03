"""Repository handling database queries for Learning Analytics."""

import uuid
from datetime import datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
)
from backend.app.models.course import (
    Class,
    Course,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
)


class AnalyticsRepository:
    """Data access layer for aggregated student learning analytics."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_student_active_enrollments(
        self, student_id: uuid.UUID
    ) -> list[Enrollment]:
        """Fetch all active enrollments for a student with joined Class and Course."""
        stmt = (
            select(Enrollment)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .options(
                selectinload(Enrollment.class_).selectinload(Class.course),
            )
        )
        res = await self._session.scalars(stmt)
        return list(res.all())

    async def is_student_enrolled_in_course(
        self, student_id: uuid.UUID, course_id: uuid.UUID
    ) -> bool:
        """Check if student is actively enrolled in any class under the given course."""
        stmt = (
            select(Enrollment.id)
            .join(Class, Enrollment.class_id == Class.id)
            .where(
                Enrollment.student_id == student_id,
                Class.course_id == course_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .limit(1)
        )
        res = await self._session.scalar(stmt)
        return res is not None

    async def get_student_lesson_progress(
        self,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        since: datetime | None = None,
    ) -> list[LessonProgress]:
        """Fetch student lesson progress, optionally filtered by course/time."""
        stmt = (
            select(LessonProgress)
            .where(LessonProgress.student_id == student_id)
            .options(
                selectinload(LessonProgress.lesson),
                selectinload(LessonProgress.course),
            )
            .order_by(LessonProgress.last_accessed_at.asc())
        )
        if course_id is not None:
            stmt = stmt.where(LessonProgress.course_id == course_id)
        if since is not None:
            stmt = stmt.where(LessonProgress.last_accessed_at >= since)

        res = await self._session.scalars(stmt)
        return list(res.all())

    async def get_published_lessons_for_courses(
        self, course_ids: list[uuid.UUID]
    ) -> list[Lesson]:
        """Fetch all published lessons across the specified courses."""
        if not course_ids:
            return []
        stmt = (
            select(Lesson)
            .where(
                Lesson.course_id.in_(course_ids),
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.position.asc())
        )
        res = await self._session.scalars(stmt)
        return list(res.all())

    async def get_published_assessments_for_courses(
        self, course_ids: list[uuid.UUID]
    ) -> list[Assessment]:
        """Fetch all published assessments across the specified courses."""
        if not course_ids:
            return []
        stmt = (
            select(Assessment)
            .where(
                Assessment.course_id.in_(course_ids),
                Assessment.status == AssessmentStatus.PUBLISHED.value,
            )
            .order_by(Assessment.created_at.asc())
        )
        res = await self._session.scalars(stmt)
        return list(res.all())

    async def get_student_assessment_attempts(
        self,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        since: datetime | None = None,
    ) -> list[AssessmentAttempt]:
        """Fetch assessment attempts with results, ordered chronologically."""
        stmt = (
            select(AssessmentAttempt)
            .where(AssessmentAttempt.student_id == student_id)
            .options(
                selectinload(AssessmentAttempt.result),
                selectinload(AssessmentAttempt.assessment),
            )
            .order_by(AssessmentAttempt.started_at.asc())
        )
        if since is not None:
            stmt = stmt.where(AssessmentAttempt.started_at >= since)

        res = await self._session.scalars(stmt)
        attempts = list(res.all())

        if course_id is not None:
            attempts = [
                att
                for att in attempts
                if att.assessment is not None and att.assessment.course_id == course_id
            ]

        return attempts

    async def get_course_by_id(self, course_id: uuid.UUID) -> Course | None:
        """Fetch course entity by ID."""
        stmt = select(Course).where(Course.id == course_id)
        return cast(Course | None, await self._session.scalar(stmt))
