"""Data access repository for course and learning content entities."""

import uuid
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.assessment import Assessment, AssessmentQuestion, Question
from backend.app.models.auth import User
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Document,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
    Video,
)


class CourseRepository:
    """Encapsulates database operations for Course and Learning management."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """Expose underlying AsyncSession for coordinated domain services."""
        return self._session

    # ==========================================================================
    # COURSE OPERATIONS
    # ==========================================================================

    async def create_course(self, course: Course) -> Course:
        """Persist a new Course entity."""
        self._session.add(course)
        await self._session.commit()
        await self._session.refresh(course)
        return course

    async def get_course_by_id(
        self,
        course_id: uuid.UUID,
        *,
        include_relations: bool = False,
    ) -> Course | None:
        """Retrieve a Course by its UUID primary key."""
        stmt = select(Course).where(Course.id == course_id)
        if include_relations:
            stmt = stmt.options(
                selectinload(Course.lessons).selectinload(Lesson.videos),
                selectinload(Course.lessons).selectinload(Lesson.documents),
                selectinload(Course.classes),
                selectinload(Course.creator),
            )
        else:
            stmt = stmt.options(selectinload(Course.creator))
        return cast(Course | None, await self._session.scalar(stmt))

    async def get_course_by_slug(self, slug: str) -> Course | None:
        """Retrieve a Course by its unique slug."""
        stmt = select(Course).where(Course.slug == slug)
        return cast(Course | None, await self._session.scalar(stmt))

    async def list_courses(
        self,
        *,
        creator_id: uuid.UUID | None = None,
        status: CourseStatus | str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Course], int]:
        """Retrieve paginated courses filtered by optional creator or status."""
        query = select(Course)
        count_query = select(func.count(Course.id))

        if creator_id is not None:
            query = query.where(Course.creator_id == creator_id)
            count_query = count_query.where(Course.creator_id == creator_id)

        if status is not None:
            status_val = (
                status.value if isinstance(status, CourseStatus) else str(status)
            )
            query = query.where(Course.status == status_val)
            count_query = count_query.where(Course.status == status_val)

        total = await self._session.scalar(count_query) or 0

        query = (
            query.order_by(Course.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Course.creator))
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def update_course(self, course: Course) -> Course:
        """Flush changes to a Course entity."""
        await self._session.commit()
        await self._session.refresh(course)
        return course

    async def delete_course(self, course: Course) -> None:
        """Delete a Course entity and cascades cleanly across assessment_questions."""
        # AssessmentQuestion.question_id uses ON DELETE RESTRICT, which conflicts when
        # PostgreSQL cascades deletes from courses -> questions before assessments.
        await self._session.execute(
            delete(AssessmentQuestion).where(
                or_(
                    AssessmentQuestion.assessment_id.in_(
                        select(Assessment.id).where(Assessment.course_id == course.id)
                    ),
                    AssessmentQuestion.question_id.in_(
                        select(Question.id).where(Question.course_id == course.id)
                    ),
                )
            )
        )
        await self._session.delete(course)
        await self._session.commit()

    # ==========================================================================
    # CLASS OPERATIONS
    # ==========================================================================

    async def create_class(self, class_: Class) -> Class:
        """Persist a new Class cohort."""
        self._session.add(class_)
        await self._session.commit()
        await self._session.refresh(class_)
        return class_

    async def get_class_by_id(
        self,
        class_id: uuid.UUID,
        *,
        include_relations: bool = False,
    ) -> Class | None:
        """Retrieve a Class cohort by ID."""
        stmt = select(Class).where(Class.id == class_id)
        if include_relations:
            stmt = stmt.options(
                selectinload(Class.course),
                selectinload(Class.teacher),
                selectinload(Class.enrollments).selectinload(Enrollment.student),
            )
        else:
            stmt = stmt.options(
                selectinload(Class.course),
                selectinload(Class.teacher),
            )
        return cast(Class | None, await self._session.scalar(stmt))

    async def list_classes_by_course(
        self,
        course_id: uuid.UUID,
        *,
        status: ClassStatus | str | None = None,
        enrolled_student_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Class], int]:
        """List paginated classes belonging to a Course."""
        query = select(Class).where(Class.course_id == course_id)
        count_query = select(func.count(Class.id)).where(Class.course_id == course_id)

        if status is not None:
            status_val = (
                status.value if isinstance(status, ClassStatus) else str(status)
            )
            query = query.where(Class.status == status_val)
            count_query = count_query.where(Class.status == status_val)

        if enrolled_student_id is not None:
            enrolled_filter = exists(
                select(Enrollment.id).where(
                    Enrollment.class_id == Class.id,
                    Enrollment.student_id == enrolled_student_id,
                    Enrollment.status == EnrollmentStatus.ACTIVE.value,
                )
            )
            query = query.where(enrolled_filter)
            count_query = count_query.where(enrolled_filter)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Class.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Class.teacher), selectinload(Class.course))
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def list_classes_by_teacher(
        self,
        teacher_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Class], int]:
        """List paginated classes assigned to an educator."""
        query = select(Class).where(Class.teacher_id == teacher_id)
        count_query = select(func.count(Class.id)).where(Class.teacher_id == teacher_id)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Class.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Class.course), selectinload(Class.teacher))
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def list_available_classes(
        self,
        *,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Class], int, dict[uuid.UUID, int], set[uuid.UUID]]:
        """List published classes under published courses with enrollment counts."""
        filters = [
            Class.status == ClassStatus.PUBLISHED.value,
            Course.status == CourseStatus.PUBLISHED.value,
        ]
        if course_id is not None:
            filters.append(Class.course_id == course_id)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Class.name.ilike(pattern),
                    Course.title.ilike(pattern),
                    Class.description.ilike(pattern),
                )
            )

        count_query = (
            select(func.count(Class.id))
            .select_from(Class)
            .join(Course, Class.course_id == Course.id)
            .where(*filters)
        )
        total = int(await self._session.scalar(count_query) or 0)

        query = (
            select(Class)
            .join(Course, Class.course_id == Course.id)
            .where(*filters)
            .order_by(Class.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Class.course), selectinload(Class.teacher))
        )
        classes = list((await self._session.scalars(query)).all())
        if not classes:
            return [], total, {}, set()

        class_ids = [c.id for c in classes]

        count_stmt = (
            select(Enrollment.class_id, func.count(Enrollment.id))
            .where(
                Enrollment.class_id.in_(class_ids),
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .group_by(Enrollment.class_id)
        )
        counts = {
            row[0]: int(row[1])
            for row in (await self._session.execute(count_stmt)).all()
        }

        enrolled_stmt = select(Enrollment.class_id).where(
            Enrollment.student_id == student_id,
            Enrollment.class_id.in_(class_ids),
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        enrolled_ids = set((await self._session.scalars(enrolled_stmt)).all())

        return classes, total, counts, enrolled_ids

    async def update_class(self, class_: Class) -> Class:
        """Flush changes to a Class entity."""
        await self._session.commit()
        await self._session.refresh(class_)
        return class_

    async def delete_class(self, class_: Class) -> None:
        """Delete a Class entity."""
        await self._session.delete(class_)
        await self._session.commit()

    # ==========================================================================
    # ENROLLMENT OPERATIONS
    # ==========================================================================

    async def create_enrollment(self, enrollment: Enrollment) -> Enrollment:
        """Persist a new Student enrollment record."""
        self._session.add(enrollment)
        await self._session.commit()
        await self._session.refresh(enrollment)
        return enrollment

    async def get_enrollment(
        self,
        student_id: uuid.UUID,
        class_id: uuid.UUID,
    ) -> Enrollment | None:
        """Retrieve enrollment for a specific student in a specific class."""
        stmt = (
            select(Enrollment)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.class_id == class_id,
            )
            .options(selectinload(Enrollment.student), selectinload(Enrollment.class_))
        )
        return cast(Enrollment | None, await self._session.scalar(stmt))

    async def get_enrollment_by_id(self, enrollment_id: uuid.UUID) -> Enrollment | None:
        """Retrieve an enrollment by its ID."""
        stmt = (
            select(Enrollment)
            .where(Enrollment.id == enrollment_id)
            .options(selectinload(Enrollment.student), selectinload(Enrollment.class_))
        )
        return cast(Enrollment | None, await self._session.scalar(stmt))

    async def list_enrollments_by_class(
        self,
        class_id: uuid.UUID,
        *,
        status: EnrollmentStatus | str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Enrollment], int]:
        """List paginated student enrollments in a class."""
        query = select(Enrollment).where(Enrollment.class_id == class_id)
        count_query = select(func.count(Enrollment.id)).where(
            Enrollment.class_id == class_id
        )

        if status is not None:
            status_val = (
                status.value if isinstance(status, EnrollmentStatus) else str(status)
            )
            query = query.where(Enrollment.status == status_val)
            count_query = count_query.where(Enrollment.status == status_val)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Enrollment.enrolled_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Enrollment.student))
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def list_enrollments_by_student(
        self,
        student_id: uuid.UUID,
        *,
        status: EnrollmentStatus | str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Enrollment], int]:
        """List paginated class enrollments for a student."""
        query = select(Enrollment).where(Enrollment.student_id == student_id)
        count_query = select(func.count(Enrollment.id)).where(
            Enrollment.student_id == student_id
        )

        if status is not None:
            status_val = (
                status.value if isinstance(status, EnrollmentStatus) else str(status)
            )
            query = query.where(Enrollment.status == status_val)
            count_query = count_query.where(Enrollment.status == status_val)

        total = await self._session.scalar(count_query) or 0

        query = (
            query.order_by(Enrollment.enrolled_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(
                selectinload(Enrollment.class_).selectinload(Class.course),
                selectinload(Enrollment.class_).selectinload(Class.teacher),
                selectinload(Enrollment.student),
            )
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def is_student_enrolled_in_course(
        self,
        student_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> bool:
        """Check if a student has an active enrollment in any class of a course."""
        stmt = (
            select(func.count(Enrollment.id))
            .join(Class, Enrollment.class_id == Class.id)
            .where(
                Enrollment.student_id == student_id,
                Class.course_id == course_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        )
        count = await self._session.scalar(stmt) or 0
        return count > 0

    async def update_enrollment(self, enrollment: Enrollment) -> Enrollment:
        """Flush changes to an Enrollment entity."""
        await self._session.commit()
        await self._session.refresh(enrollment)
        return enrollment

    async def delete_enrollment(self, enrollment: Enrollment) -> None:
        """Delete an Enrollment entity."""
        await self._session.delete(enrollment)
        await self._session.commit()

    # ==========================================================================
    # LESSON OPERATIONS
    # ==========================================================================

    async def create_lesson(self, lesson: Lesson) -> Lesson:
        """Persist a new Lesson entity."""
        self._session.add(lesson)
        await self._session.commit()
        await self._session.refresh(lesson)
        return lesson

    async def get_lesson_by_id(
        self,
        lesson_id: uuid.UUID,
        *,
        include_content: bool = True,
    ) -> Lesson | None:
        """Retrieve a Lesson by ID with its content items."""
        stmt = select(Lesson).where(Lesson.id == lesson_id)
        if include_content:
            stmt = stmt.options(
                selectinload(Lesson.course),
                selectinload(Lesson.videos),
                selectinload(Lesson.documents),
            )
        else:
            stmt = stmt.options(selectinload(Lesson.course))
        return cast(Lesson | None, await self._session.scalar(stmt))

    async def list_lessons_by_course(
        self,
        course_id: uuid.UUID,
        *,
        status: LessonStatus | str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Lesson], int]:
        """List lessons belonging to a Course, ordered deterministically by position."""
        query = select(Lesson).where(Lesson.course_id == course_id)
        count_query = select(func.count(Lesson.id)).where(Lesson.course_id == course_id)

        if status is not None:
            status_val = (
                status.value if isinstance(status, LessonStatus) else str(status)
            )
            query = query.where(Lesson.status == status_val)
            count_query = count_query.where(Lesson.status == status_val)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Lesson.position.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(
                selectinload(Lesson.videos),
                selectinload(Lesson.documents),
            )
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def get_next_lesson_position(self, course_id: uuid.UUID) -> int:
        """Calculate the next integer position for a new lesson in a course."""
        stmt = select(func.max(Lesson.position)).where(Lesson.course_id == course_id)
        max_pos = await self._session.scalar(stmt)
        return (max_pos or 0) + 1

    async def reorder_lessons(
        self,
        course_id: uuid.UUID,
        orders: list[tuple[uuid.UUID, int]],
    ) -> list[Lesson]:
        """Batch update positions of lessons in a course."""
        for lesson_id, pos in orders:
            stmt = select(Lesson).where(
                Lesson.id == lesson_id,
                Lesson.course_id == course_id,
            )
            lesson = await self._session.scalar(stmt)
            if lesson:
                lesson.position = pos
        await self._session.commit()

        # Fetch re-ordered lessons
        fetch_stmt = (
            select(Lesson)
            .where(Lesson.course_id == course_id)
            .order_by(Lesson.position.asc())
            .options(selectinload(Lesson.videos), selectinload(Lesson.documents))
        )
        result = await self._session.scalars(fetch_stmt)
        return list(result.all())

    async def update_lesson(self, lesson: Lesson) -> Lesson:
        """Flush changes to a Lesson entity."""
        await self._session.commit()
        await self._session.refresh(lesson)
        return lesson

    async def delete_lesson(self, lesson: Lesson) -> None:
        """Delete a Lesson entity."""
        await self._session.delete(lesson)
        await self._session.commit()

    # ==========================================================================
    # CONTENT OPERATIONS (VIDEOS & DOCUMENTS)
    # ==========================================================================

    async def create_video(self, video: Video) -> Video:
        """Persist a new Video metadata record."""
        self._session.add(video)
        await self._session.commit()
        await self._session.refresh(video)
        return video

    async def get_video_by_id(self, video_id: uuid.UUID) -> Video | None:
        """Retrieve a Video by ID."""
        stmt = (
            select(Video)
            .where(Video.id == video_id)
            .options(selectinload(Video.lesson).selectinload(Lesson.course))
        )
        return cast(Video | None, await self._session.scalar(stmt))

    async def list_videos_by_lesson(self, lesson_id: uuid.UUID) -> list[Video]:
        """List videos for a lesson ordered by position."""
        stmt = (
            select(Video)
            .where(Video.lesson_id == lesson_id)
            .order_by(Video.position.asc())
        )
        result = await self._session.scalars(stmt)
        return list(result.all())

    async def update_video(self, video: Video) -> Video:
        """Flush changes to a Video entity."""
        await self._session.commit()
        await self._session.refresh(video)
        return video

    async def delete_video(self, video: Video) -> None:
        """Delete a Video entity."""
        await self._session.delete(video)
        await self._session.commit()

    async def create_document(self, document: Document) -> Document:
        """Persist a new Document metadata record."""
        self._session.add(document)
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def get_document_by_id(self, document_id: uuid.UUID) -> Document | None:
        """Retrieve a Document by ID."""
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .options(selectinload(Document.lesson).selectinload(Lesson.course))
        )
        return cast(Document | None, await self._session.scalar(stmt))

    async def get_document_file_content(self, document_id: uuid.UUID) -> bytes | None:
        """Fetch deferred binary fallback bytes stored on a Document row."""
        stmt = select(Document.file_content).where(Document.id == document_id)
        raw = await self._session.scalar(stmt)
        return bytes(raw) if raw is not None else None

    async def list_documents_by_lesson(self, lesson_id: uuid.UUID) -> list[Document]:
        """List documents for a lesson ordered by position."""
        stmt = (
            select(Document)
            .where(Document.lesson_id == lesson_id)
            .order_by(Document.position.asc())
        )
        result = await self._session.scalars(stmt)
        return list(result.all())

    async def update_document(self, document: Document) -> Document:
        """Flush changes to a Document entity."""
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def delete_document(self, document: Document) -> None:
        """Delete a Document entity."""
        await self._session.delete(document)
        await self._session.commit()

    # ==========================================================================
    # LESSON PROGRESS & LEARNING STATE OPERATIONS
    # ==========================================================================

    async def get_lesson_progress(
        self, student_id: uuid.UUID, lesson_id: uuid.UUID
    ) -> LessonProgress | None:
        """Retrieve progress record for a student on a specific lesson."""
        stmt = select(LessonProgress).where(
            LessonProgress.student_id == student_id,
            LessonProgress.lesson_id == lesson_id,
        )
        return cast(LessonProgress | None, await self._session.scalar(stmt))

    async def record_lesson_progress(
        self,
        student_id: uuid.UUID,
        lesson_id: uuid.UUID,
        course_id: uuid.UUID,
        is_completed: bool | None = None,
    ) -> LessonProgress:
        """Upsert student progress for a lesson. Retries and repeats are safe."""
        stmt = select(LessonProgress).where(
            LessonProgress.student_id == student_id,
            LessonProgress.lesson_id == lesson_id,
        )
        progress = await self._session.scalar(stmt)
        now = datetime.now(UTC)

        if progress is None:
            completed_flag = bool(is_completed) if is_completed is not None else False
            progress = LessonProgress(
                student_id=student_id,
                lesson_id=lesson_id,
                course_id=course_id,
                is_completed=completed_flag,
                completed_at=now if completed_flag else None,
                last_accessed_at=now,
            )
            self._session.add(progress)
        else:
            progress.last_accessed_at = now
            progress.course_id = course_id
            if is_completed is not None:
                progress.is_completed = is_completed
                if is_completed:
                    if progress.completed_at is None:
                        progress.completed_at = now
                else:
                    progress.completed_at = None

        await self._session.commit()
        await self._session.refresh(progress)
        return progress

    async def get_course_progress(
        self, student_id: uuid.UUID, course_id: uuid.UUID
    ) -> tuple[int, int, list[LessonProgress], LessonProgress | None]:
        """Compute student progress state for a course.

        Returns:
            A tuple of (total_published, completed_count, records, last_accessed).
        """

        # Fetch all published lessons in position order
        lessons_stmt = (
            select(Lesson)
            .where(
                Lesson.course_id == course_id,
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.position.asc())
        )
        lessons_res = await self._session.scalars(lessons_stmt)
        published_lessons = list(lessons_res.all())
        total_lessons = len(published_lessons)

        # Get all progress records for student in this course
        progress_stmt = (
            select(LessonProgress)
            .where(
                LessonProgress.student_id == student_id,
                LessonProgress.course_id == course_id,
            )
            .order_by(LessonProgress.last_accessed_at.desc())
        )
        progress_res = await self._session.scalars(progress_stmt)
        progress_records = list(progress_res.all())

        completed_count = sum(1 for p in progress_records if p.is_completed)
        last_accessed = progress_records[0] if progress_records else None

        return total_lessons, completed_count, progress_records, last_accessed

    async def list_student_active_enrollment_summaries(
        self,
        student_id: uuid.UUID,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Fetch flat projection rows of active enrolled published courses."""
        stmt = (
            select(
                Course.id.label("course_id"),
                Class.id.label("class_id"),
                Course.title.label("course_title"),
                Course.slug.label("course_slug"),
                Course.description.label("course_description"),
                Class.name.label("class_name"),
                User.full_name.label("teacher_name"),
                Enrollment.enrolled_at.label("enrolled_at"),
            )
            .select_from(Enrollment)
            .join(Class, Enrollment.class_id == Class.id)
            .join(Course, Class.course_id == Course.id)
            .outerjoin(User, Class.teacher_id == User.id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
                Course.status == CourseStatus.PUBLISHED.value,
            )
            .order_by(Enrollment.enrolled_at.desc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).mappings().all()
        return [dict(row) for row in rows]

    async def get_student_dashboard_progress_batch(
        self,
        student_id: uuid.UUID,
        course_ids: list[uuid.UUID],
    ) -> tuple[
        dict[uuid.UUID, list[uuid.UUID]],
        dict[uuid.UUID, list[tuple[uuid.UUID, bool]]],
    ]:
        """Batch-fetch published lessons and progress across multiple courses."""
        if not course_ids:
            return {}, {}

        lessons_stmt = (
            select(Lesson.course_id, Lesson.id)
            .where(
                Lesson.course_id.in_(course_ids),
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.course_id.asc(), Lesson.position.asc())
        )
        lessons_by_course: dict[uuid.UUID, list[uuid.UUID]] = {
            cid: [] for cid in course_ids
        }
        for cid, lid in (await self._session.execute(lessons_stmt)).all():
            lessons_by_course.setdefault(cid, []).append(lid)

        progress_stmt = (
            select(
                LessonProgress.course_id,
                LessonProgress.lesson_id,
                LessonProgress.is_completed,
            )
            .where(
                LessonProgress.student_id == student_id,
                LessonProgress.course_id.in_(course_ids),
            )
            .order_by(LessonProgress.last_accessed_at.desc())
        )
        progress_by_course: dict[uuid.UUID, list[tuple[uuid.UUID, bool]]] = {
            cid: [] for cid in course_ids
        }
        for cid, lid, is_done in (await self._session.execute(progress_stmt)).all():
            progress_by_course.setdefault(cid, []).append((lid, bool(is_done)))

        return lessons_by_course, progress_by_course

    async def list_student_lesson_history(
        self, student_id: uuid.UUID, limit: int = 50
    ) -> list[LessonProgress]:
        """List recently accessed or completed lessons for student history."""
        stmt = (
            select(LessonProgress)
            .where(LessonProgress.student_id == student_id)
            .order_by(LessonProgress.last_accessed_at.desc())
            .limit(limit)
            .options(
                selectinload(LessonProgress.lesson),
                selectinload(LessonProgress.course),
            )
        )
        res = await self._session.scalars(stmt)
        return list(res.all())
