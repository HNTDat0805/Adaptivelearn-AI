"""Business domain logic and use-cases for Course and Learning Management."""

import math
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    assert_class_ownership,
    assert_course_ownership,
    has_any_role,
    has_permission,
    is_admin,
    is_teacher,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    StorageError,
    ValidationError,
)
from backend.app.core.logging import get_logger
from backend.app.infrastructure.storage.base import StorageService
from backend.app.models.auth import User
from backend.app.models.course import (
    Class,
    ClassStatus,
    ContentStatus,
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
from backend.app.repositories.course_repository import CourseRepository
from backend.app.schemas.course import (
    AvailableClassResponse,
    ClassCreate,
    ClassUpdate,
    CourseCreate,
    CourseUpdate,
    DocumentCreate,
    DocumentUpdate,
    EnrollmentCreate,
    LessonCreate,
    LessonReorderItem,
    LessonUpdate,
    PaginationMeta,
    VideoCreate,
    VideoUpdate,
)
from backend.app.schemas.student import (
    CourseProgressResponse,
    StudentEnrolledCourseItem,
    StudentLessonHistoryItem,
)

logger = get_logger(__name__)


def generate_slug(title: str) -> str:
    """Generate a clean, URL-friendly slug from a title string."""
    clean = title.strip().lower()
    clean = re.sub(r"[^\w\s-]", "", clean)
    clean = re.sub(r"[\s_-]+", "-", clean)
    slug = clean.strip("-")
    return slug or "course"


def _is_external_url(path: str | None) -> bool:
    """Return True if path is an external HTTP(S) URL rather than a storage key."""
    if not path:
        return False
    lowered = path.strip().lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def _infer_video_media_type(path: str) -> str:
    """Infer MIME type for an uploaded video file based on extension."""
    ext = Path(path).suffix.lower()
    return {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".ogg": "video/ogg",
    }.get(ext, "application/octet-stream")


def _infer_document_mime_type(path: str) -> str:
    """Infer MIME type for an uploaded document file based on extension."""
    ext = Path(path).suffix.lower()
    return {
        ".pdf": "application/pdf",
        ".docx": (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        ".doc": "application/msword",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }.get(ext, "application/octet-stream")


_MAX_DB_DOCUMENT_FALLBACK_BYTES = 15 * 1024 * 1024


class CourseService:
    """Service orchestrating course, class, lesson, and content use-cases."""

    def __init__(
        self,
        session: AsyncSession,
        storage: StorageService,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._repo = CourseRepository(session)
        self._storage = storage
        self._settings = settings or get_settings()

    def _is_admin(self, user: User) -> bool:
        """Check if user has system administrator privileges."""
        return is_admin(user)

    def _check_course_ownership(self, course: Course, user: User) -> None:
        """Assert that user is course owner or system admin."""
        assert_course_ownership(course, user)

    def _check_class_ownership(self, class_: Class, user: User) -> None:
        """Assert that user is class teacher, course owner, or admin."""
        assert_class_ownership(class_, user)

    # ==========================================================================
    # COURSE DOMAIN USE-CASES
    # ==========================================================================

    async def create_course(self, payload: CourseCreate, creator: User) -> Course:
        """Create a new course in DRAFT state."""
        base_slug = payload.slug or generate_slug(payload.title)
        slug = base_slug
        suffix = 1
        while await self._repo.get_course_by_slug(slug) is not None:
            suffix += 1
            slug = f"{base_slug}-{suffix}"

        course = Course(
            title=payload.title,
            slug=slug,
            description=payload.description,
            creator_id=creator.id,
            status=CourseStatus.DRAFT.value,
        )
        created = await self._repo.create_course(course)
        logger.info(
            "Course created successfully: id=%s slug=%s creator_id=%s",
            created.id,
            created.slug,
            creator.id,
        )
        return created

    async def get_course(
        self,
        course_id: uuid.UUID,
        current_user: User | None = None,
    ) -> Course:
        """Retrieve course details by ID applying publication visibility rules."""
        course = await self._repo.get_course_by_id(course_id, include_relations=True)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        # Visibility check: DRAFT courses visible only to creator or admin
        if course.status == CourseStatus.DRAFT.value:
            if not current_user or (
                not self._is_admin(current_user)
                and course.creator_id != current_user.id
            ):
                raise NotFoundError(f"Course with ID {course_id} not found")

        return course

    async def list_courses(
        self,
        current_user: User,
        *,
        status_filter: CourseStatus | None = None,
        mine_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Course], PaginationMeta]:
        """List courses tailored to the requester's role and ownership."""
        is_admin = self._is_admin(current_user)

        if mine_only:
            items, total = await self._repo.list_courses(
                creator_id=current_user.id,
                status=status_filter,
                page=page,
                page_size=page_size,
            )
        elif is_admin:
            items, total = await self._repo.list_courses(
                status=status_filter, page=page, page_size=page_size
            )
        elif status_filter == CourseStatus.DRAFT:
            # Users querying DRAFT see only their own authored draft courses
            items, total = await self._repo.list_courses(
                creator_id=current_user.id,
                status=CourseStatus.DRAFT,
                page=page,
                page_size=page_size,
            )
        else:
            # Standard catalog view shows published courses
            items, total = await self._repo.list_courses(
                status=CourseStatus.PUBLISHED,
                page=page,
                page_size=page_size,
            )

        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def update_course(
        self,
        course_id: uuid.UUID,
        payload: CourseUpdate,
        current_user: User,
    ) -> Course:
        """Update course metadata and enforce lifecycle transitions."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)

        # Prevent modifications to archived courses unless unarchiving
        if (
            course.status == CourseStatus.ARCHIVED.value
            and payload.status != CourseStatus.DRAFT
            and payload.status != CourseStatus.PUBLISHED
        ):
            raise ValidationError(
                "Archived courses cannot be modified without changing status."
            )

        if payload.title is not None:
            course.title = payload.title
        if payload.description is not None:
            course.description = payload.description

        if payload.slug is not None and payload.slug != course.slug:
            existing = await self._repo.get_course_by_slug(payload.slug)
            if existing and existing.id != course.id:
                raise ConflictError(
                    f"Slug '{payload.slug}' is already in use by another course",
                    code="SLUG_CONFLICT",
                )
            course.slug = payload.slug

        if payload.status is not None:
            old_status = course.status
            course.status = payload.status.value
            logger.info(
                "Course %s status transition: %s -> %s by user %s",
                course.id,
                old_status,
                course.status,
                current_user.id,
            )

        return await self._repo.update_course(course)

    async def delete_course(
        self,
        course_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Delete course entity, uploaded lesson documents, and cascaded data."""
        course = await self._repo.get_course_by_id(course_id, include_relations=True)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)
        for lesson in course.lessons:
            for doc in lesson.documents:
                if not _is_external_url(doc.storage_path):
                    try:
                        await self._storage.delete(doc.storage_path)
                    except Exception as exc:
                        logger.warning(
                            "Failed to delete storage file %s "
                            "during course delete %s: %s",
                            doc.storage_path,
                            course_id,
                            exc,
                        )
            for video in lesson.videos:
                if not _is_external_url(video.storage_path):
                    try:
                        await self._storage.delete(video.storage_path)
                    except Exception as exc:
                        logger.warning(
                            "Failed to delete video %s during course delete %s: %s",
                            video.storage_path,
                            course_id,
                            exc,
                        )
        await self._repo.delete_course(course)
        logger.info("Course deleted: id=%s by user=%s", course_id, current_user.id)

    # ==========================================================================
    # CLASS DOMAIN USE-CASES
    # ==========================================================================

    async def _validate_user_exists(self, user_id: uuid.UUID) -> User:
        """Load target user with roles or raise 404 NotFoundError."""
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        target = await self._session.scalar(
            select(User).options(selectinload(User.roles)).where(User.id == user_id)
        )
        if target is None:
            raise NotFoundError(f"User with ID {user_id} not found")
        return target

    async def _validate_teacher_assignment(self, teacher_id: uuid.UUID) -> None:
        """Ensure assigned class teacher exists, is active, and is TEACHER/ADMIN."""
        target = await self._validate_user_exists(teacher_id)
        if not target.is_active:
            raise ValidationError("Assigned teacher account must be active")
        if not (is_teacher(target) or is_admin(target)):
            raise ValidationError("Assigned teacher must possess TEACHER or ADMIN role")

    async def create_class(
        self,
        course_id: uuid.UUID,
        payload: ClassCreate,
        current_user: User,
    ) -> Class:
        """Create a new teaching cohort for a course."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)

        teacher_id = payload.teacher_id or current_user.id
        if teacher_id != current_user.id:
            await self._validate_teacher_assignment(teacher_id)
        class_ = Class(
            course_id=course_id,
            teacher_id=teacher_id,
            name=payload.name,
            description=payload.description,
            status=payload.status.value,
        )
        created = await self._repo.create_class(class_)
        logger.info(
            "Class created: id=%s course_id=%s teacher_id=%s",
            created.id,
            course_id,
            teacher_id,
        )
        return created

    async def get_class(
        self,
        class_id: uuid.UUID,
        current_user: User,
    ) -> Class:
        """Retrieve class details by ID verifying access."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        # Allow creator, assigned teacher, admin, or enrolled students
        if not self._is_admin(current_user):
            is_course_owner = (
                class_.course is not None
                and class_.course.creator_id == current_user.id
            )
            if (
                class_.course is not None
                and class_.course.status == CourseStatus.DRAFT.value
                and not is_course_owner
            ):
                raise NotFoundError(f"Class with ID {class_id} not found")
            if class_.teacher_id != current_user.id and not is_course_owner:
                enrollment = await self._repo.get_enrollment(
                    student_id=current_user.id, class_id=class_id
                )
                if enrollment is None or enrollment.status != EnrollmentStatus.ACTIVE:
                    if class_.status == ClassStatus.DRAFT.value:
                        raise NotFoundError(f"Class with ID {class_id} not found")

        return class_

    async def list_classes_by_course(
        self,
        course_id: uuid.UUID,
        current_user: User,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Class], PaginationMeta]:
        """List classes belonging to a course."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        if (
            course.status == CourseStatus.DRAFT.value
            and not self._is_admin(current_user)
            and course.creator_id != current_user.id
        ):
            raise NotFoundError(f"Course with ID {course_id} not found")

        # Students can only view classes they already joined (must use class code)
        can_view_all_course_classes = (
            self._is_admin(current_user)
            or is_teacher(current_user)
            or course.creator_id == current_user.id
        )
        status_filter = None
        enrolled_student_id = None
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            status_filter = ClassStatus.PUBLISHED
        if not can_view_all_course_classes:
            enrolled_student_id = current_user.id

        items, total = await self._repo.list_classes_by_course(
            course_id,
            status=status_filter,
            enrolled_student_id=enrolled_student_id,
            page=page,
            page_size=page_size,
        )
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def list_available_classes(
        self,
        current_user: User,
        *,
        course_id: uuid.UUID | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AvailableClassResponse], PaginationMeta]:
        """List open published classes under published courses for enrollment."""
        classes, total, counts, enrolled_ids = await self._repo.list_available_classes(
            student_id=current_user.id,
            course_id=course_id,
            search=search,
            page=page,
            page_size=page_size,
        )
        items = [
            AvailableClassResponse(
                id=c.id,
                course_id=c.course_id,
                course_title=c.course.title if c.course else "",
                course_slug=c.course.slug if c.course else "",
                course_description=c.course.description if c.course else None,
                teacher_id=c.teacher_id,
                teacher_name=c.teacher.full_name if c.teacher else None,
                name=c.name,
                description=c.description,
                status=ClassStatus(c.status),
                student_count=counts.get(c.id, 0),
                is_enrolled=c.id in enrolled_ids,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
            for c in classes
        ]
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def update_class(
        self,
        class_id: uuid.UUID,
        payload: ClassUpdate,
        current_user: User,
    ) -> Class:
        """Update class attributes."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        self._check_class_ownership(class_, current_user)

        if payload.name is not None:
            class_.name = payload.name
        if payload.description is not None:
            class_.description = payload.description
        if payload.teacher_id is not None:
            if payload.teacher_id != class_.teacher_id:
                await self._validate_teacher_assignment(payload.teacher_id)
            class_.teacher_id = payload.teacher_id
        if payload.status is not None:
            class_.status = payload.status.value

        return await self._repo.update_class(class_)

    async def delete_class(
        self,
        class_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Delete a class cohort."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        self._check_class_ownership(class_, current_user)
        await self._repo.delete_class(class_)
        logger.info("Class deleted: id=%s by user=%s", class_id, current_user.id)

    # ==========================================================================
    # ENROLLMENT DOMAIN USE-CASES
    # ==========================================================================

    async def enroll_student(
        self,
        class_id: uuid.UUID,
        payload: EnrollmentCreate,
        current_user: User,
    ) -> Enrollment:
        """Enroll a student in a class preventing duplicates."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        # Determine target student
        target_student_id = payload.student_id or current_user.id

        # If enrolling another user, requester must be teacher of class or admin
        # with COURSE_UPDATE permission and the target user must exist.
        if target_student_id != current_user.id:
            if not has_permission(current_user, SystemPermission.COURSE_UPDATE):
                raise ForbiddenError(
                    "User lacks required permissions to enroll another student",
                    code="FORBIDDEN_PERMISSION",
                )
            self._check_class_ownership(class_, current_user)
            await self._validate_user_exists(target_student_id)
        else:
            # Self-enrollment requires STUDENT (or ADMIN) role + COURSE_READ perm
            if not has_any_role(current_user, SystemRole.STUDENT, SystemRole.ADMIN):
                raise ForbiddenError(
                    "Only student accounts may self-enroll in a class",
                    code="FORBIDDEN_ROLE",
                )
            if not has_permission(current_user, SystemPermission.COURSE_READ):
                raise ForbiddenError(
                    "User lacks required permissions to enroll in a class",
                    code="FORBIDDEN_PERMISSION",
                )
            # Self-enrollment: both class and parent course must be published
            if (
                class_.course is None
                or class_.course.status != CourseStatus.PUBLISHED.value
            ):
                raise ForbiddenError(
                    "Cannot enroll in an unpublished course",
                    code="COURSE_NOT_PUBLISHED",
                )
            if class_.status != ClassStatus.PUBLISHED.value:
                raise ForbiddenError(
                    "Cannot enroll in an unpublished class",
                    code="CLASS_NOT_PUBLISHED",
                )

        existing = await self._repo.get_enrollment(target_student_id, class_id)
        if existing:
            if existing.status == EnrollmentStatus.ACTIVE.value:
                raise ConflictError(
                    "Student is already actively enrolled in this class",
                    code="DUPLICATE_ENROLLMENT",
                )
            # Re-activate previously dropped enrollment
            existing.status = EnrollmentStatus.ACTIVE.value
            return await self._repo.update_enrollment(existing)

        enrollment = Enrollment(
            student_id=target_student_id,
            class_id=class_id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        created = await self._repo.create_enrollment(enrollment)
        logger.info(
            "Student enrolled: student_id=%s class_id=%s",
            target_student_id,
            class_id,
        )
        return created

    async def list_class_enrollments(
        self,
        class_id: uuid.UUID,
        current_user: User,
        *,
        status_filter: EnrollmentStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Enrollment], PaginationMeta]:
        """List students enrolled in a class (educators and admins only)."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        self._check_class_ownership(class_, current_user)

        items, total = await self._repo.list_enrollments_by_class(
            class_id, status=status_filter, page=page, page_size=page_size
        )
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def unenroll_student(
        self,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Remove or drop student enrollment."""
        class_ = await self._repo.get_class_by_id(class_id, include_relations=True)
        if class_ is None:
            raise NotFoundError(f"Class with ID {class_id} not found")

        # Allow student self-drop or teacher/admin removal
        if student_id != current_user.id:
            if not has_permission(current_user, SystemPermission.COURSE_UPDATE):
                raise ForbiddenError(
                    "User lacks required permissions to remove another student",
                    code="FORBIDDEN_PERMISSION",
                )
            self._check_class_ownership(class_, current_user)
        else:
            if not has_any_role(current_user, SystemRole.STUDENT, SystemRole.ADMIN):
                raise ForbiddenError(
                    "Only student accounts may self-unenroll from a class",
                    code="FORBIDDEN_ROLE",
                )
            if not has_permission(current_user, SystemPermission.COURSE_READ):
                raise ForbiddenError(
                    "User lacks required permissions to unenroll from a class",
                    code="FORBIDDEN_PERMISSION",
                )

        enrollment = await self._repo.get_enrollment(student_id, class_id)
        if enrollment is None:
            raise NotFoundError("Enrollment record not found")

        await self._repo.delete_enrollment(enrollment)
        logger.info(
            "Enrollment removed: student_id=%s class_id=%s by user=%s",
            student_id,
            class_id,
            current_user.id,
        )

    # ==========================================================================
    # LESSON DOMAIN USE-CASES
    # ==========================================================================

    async def create_lesson(
        self,
        course_id: uuid.UUID,
        payload: LessonCreate,
        current_user: User,
    ) -> Lesson:
        """Add a deterministic position lesson to a course."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)

        position = (
            payload.position
            if payload.position is not None
            else await self._repo.get_next_lesson_position(course_id)
        )
        lesson = Lesson(
            course_id=course_id,
            title=payload.title,
            description=payload.description,
            position=position,
            status=payload.status.value,
        )
        created = await self._repo.create_lesson(lesson)
        logger.info(
            "Lesson created: id=%s course_id=%s position=%d",
            created.id,
            course_id,
            created.position,
        )
        return created

    async def get_lesson(
        self,
        lesson_id: uuid.UUID,
        current_user: User,
    ) -> Lesson:
        """Retrieve lesson and enforce student enrollment access."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=True)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        course = lesson.course
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            if course.status != CourseStatus.PUBLISHED.value:
                raise ForbiddenError(
                    "Course is not published",
                    code="COURSE_NOT_PUBLISHED",
                )
            # User is a student: verify active enrollment in course
            enrolled = await self._repo.is_student_enrolled_in_course(
                current_user.id, course.id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be actively enrolled in a class for this course "
                    "to access its lessons",
                    code="NOT_ENROLLED",
                )
            if lesson.status == LessonStatus.DRAFT.value:
                raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        return lesson

    async def list_lessons(
        self,
        course_id: uuid.UUID,
        current_user: User,
    ) -> tuple[list[Lesson], PaginationMeta]:
        """List deterministic ordered lessons for a course."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        status_filter = None
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            if course.status != CourseStatus.PUBLISHED.value:
                raise ForbiddenError(
                    "Course is not published",
                    code="COURSE_NOT_PUBLISHED",
                )
            # Enrolled student check
            enrolled = await self._repo.is_student_enrolled_in_course(
                current_user.id, course_id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be actively enrolled in a class for this course "
                    "to view syllabus lessons",
                    code="NOT_ENROLLED",
                )
            status_filter = LessonStatus.PUBLISHED

        items, total = await self._repo.list_lessons_by_course(
            course_id, status=status_filter
        )
        pagination = PaginationMeta(
            page=1, page_size=len(items) or 1, total=total, pages=1
        )
        return items, pagination

    async def update_lesson(
        self,
        lesson_id: uuid.UUID,
        payload: LessonUpdate,
        current_user: User,
    ) -> Lesson:
        """Update lesson content or position."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=False)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        if payload.title is not None:
            lesson.title = payload.title
        if payload.description is not None:
            lesson.description = payload.description
        if payload.position is not None:
            lesson.position = payload.position
        if payload.status is not None:
            lesson.status = payload.status.value

        return await self._repo.update_lesson(lesson)

    async def reorder_lessons(
        self,
        course_id: uuid.UUID,
        orders: list[LessonReorderItem],
        current_user: User,
    ) -> list[Lesson]:
        """Batch reorder lessons in a course."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)
        order_tuples = [(item.lesson_id, item.position) for item in orders]
        return await self._repo.reorder_lessons(course_id, order_tuples)

    async def delete_lesson(
        self,
        lesson_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Delete lesson and attached content."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=True)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        # Clean up storage for documents
        for doc in lesson.documents:
            if not _is_external_url(doc.storage_path):
                try:
                    await self._storage.delete(doc.storage_path)
                except Exception as exc:
                    logger.warning(
                        "Failed to delete storage file %s for document %s: %s",
                        doc.storage_path,
                        doc.id,
                        exc,
                    )

        # Clean up storage for internally uploaded videos
        for video in lesson.videos:
            if not _is_external_url(video.storage_path):
                try:
                    await self._storage.delete(video.storage_path)
                except Exception as exc:
                    logger.warning(
                        "Failed to delete storage video %s for video %s: %s",
                        video.storage_path,
                        video.id,
                        exc,
                    )

        await self._repo.delete_lesson(lesson)
        logger.info("Lesson deleted: id=%s by user=%s", lesson_id, current_user.id)

    # ==========================================================================
    # VIDEO DOMAIN USE-CASES
    # ==========================================================================

    async def create_video(
        self,
        lesson_id: uuid.UUID,
        payload: VideoCreate,
        current_user: User,
    ) -> Video:
        """Attach video metadata to a lesson."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=False)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        existing_videos = await self._repo.list_videos_by_lesson(lesson_id)
        position = (
            payload.position
            if payload.position is not None
            else len(existing_videos) + 1
        )

        video = Video(
            lesson_id=lesson_id,
            title=payload.title,
            description=payload.description,
            storage_path=payload.storage_path,
            duration_seconds=payload.duration_seconds,
            position=position,
            status=ContentStatus.PUBLISHED.value,
        )
        return await self._repo.create_video(video)

    async def get_video(
        self,
        video_id: uuid.UUID,
        current_user: User,
    ) -> Video:
        """Retrieve video metadata verifying access."""
        video = await self._repo.get_video_by_id(video_id)
        if video is None:
            raise NotFoundError(f"Video with ID {video_id} not found")

        course = video.lesson.course
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            if course.status != CourseStatus.PUBLISHED.value:
                raise ForbiddenError(
                    "Course is not published",
                    code="COURSE_NOT_PUBLISHED",
                )
            if video.lesson.status == LessonStatus.DRAFT.value:
                raise NotFoundError(f"Video with ID {video_id} not found")
            enrolled = await self._repo.is_student_enrolled_in_course(
                current_user.id, course.id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be actively enrolled in this course to view videos",
                    code="NOT_ENROLLED",
                )
            if video.status == ContentStatus.DRAFT.value:
                raise NotFoundError(f"Video with ID {video_id} not found")

        return video

    async def update_video(
        self,
        video_id: uuid.UUID,
        payload: VideoUpdate,
        current_user: User,
    ) -> Video:
        """Update video metadata."""
        video = await self._repo.get_video_by_id(video_id)
        if video is None:
            raise NotFoundError(f"Video with ID {video_id} not found")

        self._check_course_ownership(video.lesson.course, current_user)

        if payload.title is not None:
            video.title = payload.title
        if payload.description is not None:
            video.description = payload.description
        if payload.storage_path is not None:
            video.storage_path = payload.storage_path
        if payload.duration_seconds is not None:
            video.duration_seconds = payload.duration_seconds
        if payload.position is not None:
            video.position = payload.position
        if payload.status is not None:
            video.status = payload.status.value

        return await self._repo.update_video(video)

    def _validate_uploaded_video(
        self,
        filename: str,
        content_type: str,
        file_size: int,
    ) -> str:
        """Verify uploaded video security: MIME, extension, size, path traversal."""
        if any(ord(c) < 32 for c in filename):
            raise ValidationError("Invalid characters detected in filename.")

        safe_name = Path(filename).name.strip()
        if not safe_name or ".." in filename or "/" in filename or "\\" in filename:
            raise ValidationError("Invalid or unsafe filename detected.")

        ext = Path(safe_name).suffix.lower()
        if ext not in self._settings.ALLOWED_VIDEO_EXTENSIONS:
            raise ValidationError(
                f"Video extension '{ext}' is not permitted. Allowed: "
                f"{', '.join(self._settings.ALLOWED_VIDEO_EXTENSIONS)}"
            )

        stem = Path(safe_name).stem
        clean_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", stem) or "video"
        sanitized_name = f"{clean_stem}{ext}"

        clean_content_type = content_type.lower().split(";")[0].strip()
        if (
            clean_content_type != "application/octet-stream"
            and clean_content_type not in self._settings.ALLOWED_VIDEO_MIME_TYPES
        ):
            raise ValidationError(
                f"Video MIME type '{clean_content_type}' is not supported."
            )

        if file_size <= 0:
            raise ValidationError("Uploaded video file is empty.")

        if file_size > self._settings.MAX_VIDEO_UPLOAD_SIZE_BYTES:
            max_mb = self._settings.MAX_VIDEO_UPLOAD_SIZE_BYTES // (1024 * 1024)
            raise ValidationError(
                f"Video size exceeds maximum permitted limit of {max_mb} MB."
            )

        return sanitized_name

    async def upload_video(
        self,
        lesson_id: uuid.UUID,
        file: UploadFile,
        title: str,
        description: str | None,
        current_user: User,
    ) -> Video:
        """Securely validate, store, and attach an uploaded video file to a lesson."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=False)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        chunk_size = 1024 * 1024
        file_bytes = bytearray()
        while chunk := await file.read(chunk_size):
            file_bytes.extend(chunk)
            if len(file_bytes) > self._settings.MAX_VIDEO_UPLOAD_SIZE_BYTES:
                max_mb = self._settings.MAX_VIDEO_UPLOAD_SIZE_BYTES // (1024 * 1024)
                raise ValidationError(
                    f"Video size exceeds maximum permitted limit of {max_mb} MB."
                )

        contents = bytes(file_bytes)
        raw_name = file.filename or "video.mp4"
        content_type = file.content_type or "video/mp4"
        safe_name = self._validate_uploaded_video(raw_name, content_type, len(contents))
        resolved_mime = (
            _infer_video_media_type(safe_name)
            if content_type.lower().startswith("application/octet-stream")
            else content_type.lower().split(";")[0].strip()
        )

        storage_key = (
            f"courses/{lesson.course_id}/lessons/{lesson_id}/videos/"
            f"{uuid.uuid4().hex}_{safe_name}"
        )
        await self._storage.upload(
            file_data=contents,
            destination_path=storage_key,
            content_type=resolved_mime,
        )

        existing_videos = await self._repo.list_videos_by_lesson(lesson_id)
        video = Video(
            lesson_id=lesson_id,
            title=title.strip(),
            description=description.strip() if description else None,
            storage_path=storage_key,
            position=len(existing_videos) + 1,
            status=ContentStatus.PUBLISHED.value,
        )
        return await self._repo.create_video(video)

    async def stream_video(
        self,
        video_id: uuid.UUID,
        current_user: User,
    ) -> tuple[Video, AsyncIterator[bytes], int | None, str]:
        """Authorize access and return a streaming handle for an uploaded video."""
        video = await self.get_video(video_id, current_user)
        if _is_external_url(video.storage_path):
            raise ValidationError(
                "External video URLs cannot be streamed through internal storage."
            )
        media_type = _infer_video_media_type(video.storage_path)
        stream, content_length = await self._storage.open_download_stream(
            video.storage_path
        )
        return video, stream, content_length, media_type

    async def delete_video(
        self,
        video_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Delete video metadata record and remove uploaded storage file if internal."""
        video = await self._repo.get_video_by_id(video_id)
        if video is None:
            raise NotFoundError(f"Video with ID {video_id} not found")

        self._check_course_ownership(video.lesson.course, current_user)
        if not _is_external_url(video.storage_path):
            try:
                await self._storage.delete(video.storage_path)
            except Exception as exc:
                logger.warning(
                    "Failed to delete storage video %s for video %s: %s",
                    video.storage_path,
                    video_id,
                    exc,
                )
        await self._repo.delete_video(video)

    # ==========================================================================
    # DOCUMENT DOMAIN USE-CASES
    # ==========================================================================

    def _validate_uploaded_file(
        self,
        filename: str,
        content_type: str,
        file_size: int,
    ) -> str:
        """Verify upload security: MIME, extension, size, path traversal."""
        # 1. Reject control characters and null bytes
        if any(ord(c) < 32 for c in filename):
            raise ValidationError("Invalid characters detected in filename.")

        # 2. Path traversal & filename safety
        safe_name = Path(filename).name.strip()
        if not safe_name or ".." in filename or "/" in filename or "\\" in filename:
            raise ValidationError("Invalid or unsafe filename detected.")

        # 3. Block dangerous executable substrings or secondary extensions
        dangerous_extensions = {
            ".exe",
            ".bat",
            ".cmd",
            ".sh",
            ".bin",
            ".py",
            ".js",
            ".html",
            ".htm",
            ".php",
            ".vbs",
            ".msi",
            ".dll",
            ".com",
        }
        all_suffixes = {s.lower() for s in Path(safe_name).suffixes}
        if dangerous_extensions.intersection(all_suffixes):
            raise ValidationError(
                "File extension is not permitted: "
                "Dangerous executable file extension detected."
            )

        # 4. Primary extension validation
        ext = Path(safe_name).suffix.lower()
        if ext not in self._settings.ALLOWED_DOCUMENT_EXTENSIONS:
            raise ValidationError(
                f"File extension '{ext}' is not permitted. Allowed: "
                f"{', '.join(self._settings.ALLOWED_DOCUMENT_EXTENSIONS)}"
            )

        # 5. Sanitize stem to strictly alphanumeric characters, dashes, and underscores
        stem = Path(safe_name).stem
        clean_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", stem)
        if not clean_stem:
            clean_stem = "document"
        sanitized_name = f"{clean_stem}{ext}"

        # 6. MIME validation (allow generic octet-stream when extension is allowed)
        clean_content_type = content_type.lower().split(";")[0].strip()
        if (
            clean_content_type not in ("", "application/octet-stream")
            and clean_content_type not in self._settings.ALLOWED_DOCUMENT_MIME_TYPES
        ):
            raise ValidationError(f"MIME type '{clean_content_type}' is not supported.")

        # 7. File size check
        if file_size > self._settings.MAX_DOCUMENT_UPLOAD_SIZE_BYTES:
            max_mb = self._settings.MAX_DOCUMENT_UPLOAD_SIZE_BYTES // (1024 * 1024)
            raise ValidationError(
                f"File size exceeds maximum permitted limit of {max_mb} MB."
            )

        return sanitized_name

    async def upload_document(
        self,
        lesson_id: uuid.UUID,
        file: UploadFile,
        title: str,
        description: str | None,
        current_user: User,
    ) -> Document:
        """Securely validate, store, and record document metadata."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=False)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        # Read file with size bounding to prevent memory exhaustion
        chunk_size = 1024 * 1024  # 1MB chunks
        file_bytes = bytearray()
        while chunk := await file.read(chunk_size):
            file_bytes.extend(chunk)
            if len(file_bytes) > self._settings.MAX_DOCUMENT_UPLOAD_SIZE_BYTES:
                max_mb = self._settings.MAX_DOCUMENT_UPLOAD_SIZE_BYTES // (1024 * 1024)
                raise ValidationError(
                    f"File size exceeds maximum permitted limit of {max_mb} MB."
                )
        contents = bytes(file_bytes)
        file_size = len(contents)
        raw_name = file.filename or "document.pdf"
        content_type = file.content_type or "application/octet-stream"

        safe_name = self._validate_uploaded_file(raw_name, content_type, file_size)
        clean_content_type = content_type.lower().split(";")[0].strip()
        resolved_mime = (
            _infer_document_mime_type(safe_name)
            if clean_content_type in ("", "application/octet-stream")
            else clean_content_type
        )

        # Generate isolated storage key
        storage_key = (
            f"courses/{lesson.course_id}/lessons/{lesson_id}/"
            f"{uuid.uuid4().hex}_{safe_name}"
        )

        # Upload through storage abstraction
        await self._storage.upload(
            file_data=contents,
            destination_path=storage_key,
            content_type=resolved_mime,
        )

        existing_docs = await self._repo.list_documents_by_lesson(lesson_id)
        position = len(existing_docs) + 1

        # Store DB binary fallback for local/ephemeral serverless storage so downloads
        # survive /tmp eviction or suspended Blob stores.
        db_fallback_content = (
            contents
            if (
                self._settings.STORAGE_BACKEND == "local"
                and file_size <= _MAX_DB_DOCUMENT_FALLBACK_BYTES
            )
            else None
        )

        document = Document(
            lesson_id=lesson_id,
            title=title,
            description=description,
            storage_path=storage_key,
            file_name=safe_name,
            mime_type=resolved_mime,
            file_size=file_size,
            file_content=db_fallback_content,
            position=position,
            status=ContentStatus.PUBLISHED.value,
        )
        created = await self._repo.create_document(document)
        logger.info(
            "Document uploaded: id=%s lesson_id=%s size=%d path=%s",
            created.id,
            lesson_id,
            file_size,
            storage_key,
        )
        return created

    async def register_document_metadata(
        self,
        lesson_id: uuid.UUID,
        payload: DocumentCreate,
        current_user: User,
    ) -> Document:
        """Register document metadata referencing external storage."""
        lesson = await self._repo.get_lesson_by_id(lesson_id, include_content=False)
        if lesson is None:
            raise NotFoundError(f"Lesson with ID {lesson_id} not found")

        self._check_course_ownership(lesson.course, current_user)

        existing_docs = await self._repo.list_documents_by_lesson(lesson_id)
        position = (
            payload.position if payload.position is not None else len(existing_docs) + 1
        )

        document = Document(
            lesson_id=lesson_id,
            title=payload.title,
            description=payload.description,
            storage_path=payload.storage_path,
            file_name=payload.file_name,
            mime_type=payload.mime_type,
            file_size=payload.file_size,
            position=position,
            status=ContentStatus.PUBLISHED.value,
        )
        return await self._repo.create_document(document)

    async def _get_authorized_document(
        self,
        document_id: uuid.UUID,
        current_user: User,
    ) -> Document:
        """Load document and enforce ownership/enrollment authorization."""
        document = await self._repo.get_document_by_id(document_id)
        if document is None:
            raise NotFoundError(f"Document with ID {document_id} not found")

        course = document.lesson.course
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            if course.status != CourseStatus.PUBLISHED.value:
                raise ForbiddenError(
                    "Course is not published",
                    code="COURSE_NOT_PUBLISHED",
                )
            if document.lesson.status == LessonStatus.DRAFT.value:
                raise NotFoundError(f"Document with ID {document_id} not found")
            enrolled = await self._repo.is_student_enrolled_in_course(
                current_user.id, course.id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be actively enrolled in this course to access documents",
                    code="NOT_ENROLLED",
                )
            if document.status == ContentStatus.DRAFT.value:
                raise NotFoundError(f"Document with ID {document_id} not found")

        return document

    async def get_document(
        self,
        document_id: uuid.UUID,
        current_user: User,
    ) -> tuple[Document, str]:
        """Retrieve document metadata and authenticated download or external URL."""
        document = await self._get_authorized_document(document_id, current_user)
        if _is_external_url(document.storage_path):
            return document, document.storage_path.strip()
        access_url = f"{self._settings.API_PREFIX}/documents/{document.id}/download"
        return document, access_url

    async def download_document(
        self,
        document_id: uuid.UUID,
        current_user: User,
    ) -> tuple[Document, AsyncIterator[bytes] | None, int | None]:
        """Authorize access and open a binary download stream or DB fallback."""
        document = await self._get_authorized_document(document_id, current_user)
        if _is_external_url(document.storage_path):
            return document, None, None
        try:
            stream, content_length = await self._storage.open_download_stream(
                document.storage_path
            )
            return document, stream, content_length
        except StorageError:
            db_bytes = await self._repo.get_document_file_content(document.id)
            if db_bytes is None:
                raise

            async def _db_stream(chunk_size: int = 65536) -> AsyncIterator[bytes]:
                for offset in range(0, len(db_bytes), chunk_size):
                    yield db_bytes[offset : offset + chunk_size]

            return document, _db_stream(), len(db_bytes)

    async def update_document(
        self,
        document_id: uuid.UUID,
        payload: DocumentUpdate,
        current_user: User,
    ) -> Document:
        """Update document metadata attributes."""
        document = await self._repo.get_document_by_id(document_id)
        if document is None:
            raise NotFoundError(f"Document with ID {document_id} not found")

        self._check_course_ownership(document.lesson.course, current_user)

        if payload.title is not None:
            document.title = payload.title
        if payload.description is not None:
            document.description = payload.description
        if payload.position is not None:
            document.position = payload.position
        if payload.status is not None:
            document.status = payload.status.value

        return await self._repo.update_document(document)

    async def delete_document(
        self,
        document_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Delete document record and clean up underlying storage."""
        document = await self._repo.get_document_by_id(document_id)
        if document is None:
            raise NotFoundError(f"Document with ID {document_id} not found")

        self._check_course_ownership(document.lesson.course, current_user)

        if not _is_external_url(document.storage_path):
            try:
                await self._storage.delete(document.storage_path)
            except Exception as exc:
                logger.warning(
                    "Failed to delete storage file %s for document %s: %s",
                    document.storage_path,
                    document.id,
                    exc,
                )

        await self._repo.delete_document(document)
        logger.info("Document deleted: id=%s by user=%s", document_id, current_user.id)

    # ==========================================================================
    # STUDENT LEARNING EXPERIENCE OPERATIONS
    # ==========================================================================

    async def list_my_enrollments(
        self,
        current_user: User,
        status_filter: EnrollmentStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Enrollment], PaginationMeta]:
        """List class enrollments belonging to the authenticated student."""
        items, total = await self._repo.list_enrollments_by_student(
            current_user.id,
            status=status_filter,
            page=page,
            page_size=page_size,
        )
        pages = (total + page_size - 1) // page_size if total > 0 else 0
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total=total,
            pages=pages,
        )
        return items, pagination

    async def record_lesson_progress(
        self,
        lesson_id: uuid.UUID,
        current_user: User,
        is_completed: bool | None = None,
    ) -> LessonProgress:
        """Persist or update student lesson progress and completion."""
        lesson = await self.get_lesson(lesson_id, current_user)
        progress = await self._repo.record_lesson_progress(
            student_id=current_user.id,
            lesson_id=lesson.id,
            course_id=lesson.course_id,
            is_completed=is_completed,
        )
        logger.info(
            "Lesson progress recorded: student=%s lesson=%s completed=%s",
            current_user.id,
            lesson_id,
            progress.is_completed,
        )
        return progress

    async def get_lesson_progress(
        self,
        lesson_id: uuid.UUID,
        current_user: User,
    ) -> LessonProgress | None:
        """Retrieve existing progress record for user and lesson if any."""
        return await self._repo.get_lesson_progress(current_user.id, lesson_id)

    async def get_course_progress(
        self,
        course_id: uuid.UUID,
        current_user: User,
    ) -> CourseProgressResponse:
        """Compute aggregated course completion metrics for an enrolled student."""
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        # Student authorization check: must be enrolled or educator/admin
        if not self._is_admin(current_user) and course.creator_id != current_user.id:
            enrolled = await self._repo.is_student_enrolled_in_course(
                current_user.id, course.id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be enrolled in this course to view progress",
                    code="NOT_ENROLLED",
                )

        (
            total_lessons,
            completed_count,
            progress_records,
            last_accessed,
        ) = await self._repo.get_course_progress(current_user.id, course_id)

        pct = (
            round((completed_count / total_lessons * 100.0), 1)
            if total_lessons > 0
            else 0.0
        )
        # Keep only completed IDs belonging to currently published lessons
        published_lessons, _ = await self._repo.list_lessons_by_course(
            course_id, status=LessonStatus.PUBLISHED.value, page_size=1000
        )
        published_id_set = {lsn.id for lsn in published_lessons}
        completed_ids = [
            p.lesson_id
            for p in progress_records
            if p.is_completed and p.lesson_id in published_id_set
        ]
        if total_lessons > 0:
            completed_count = len(set(completed_ids))
            pct = round((completed_count / total_lessons * 100.0), 1)

        # Determine next incomplete published lesson in standard LMS curriculum order
        incomplete_lesson_ids = [
            lsn.id for lsn in published_lessons if lsn.id not in completed_ids
        ]
        next_lesson_id: uuid.UUID | None = (
            incomplete_lesson_ids[0] if incomplete_lesson_ids else None
        )

        return CourseProgressResponse(
            course_id=course_id,
            total_lessons=total_lessons,
            completed_lessons=completed_count,
            progress_percentage=pct,
            completed_lesson_ids=completed_ids,
            last_accessed_lesson_id=last_accessed.lesson_id if last_accessed else None,
            next_lesson_id=next_lesson_id,
        )

    async def get_student_learning_history(
        self,
        current_user: User,
        limit: int = 50,
    ) -> list[StudentLessonHistoryItem]:
        """Retrieve recent lesson activity and completion history."""
        progresses = await self._repo.list_student_lesson_history(
            current_user.id, limit=limit
        )
        from backend.app.schemas.student import StudentLessonHistoryItem

        items: list[StudentLessonHistoryItem] = []
        for p in progresses:
            if p.lesson and p.course:
                items.append(
                    StudentLessonHistoryItem(
                        lesson_id=p.lesson_id,
                        lesson_title=p.lesson.title,
                        course_id=p.course_id,
                        course_title=p.course.title,
                        is_completed=p.is_completed,
                        last_accessed_at=p.last_accessed_at,
                        completed_at=p.completed_at,
                    )
                )
        return items

    async def get_student_dashboard_courses(
        self,
        current_user: User,
    ) -> list[StudentEnrolledCourseItem]:
        """Retrieve active enrolled courses with batched progress calculation."""
        from backend.app.schemas.student import StudentEnrolledCourseItem

        rows = await self._repo.list_student_active_enrollment_summaries(
            current_user.id, limit=100
        )
        if not rows:
            return []

        course_ids = list(dict.fromkeys(row["course_id"] for row in rows))
        (
            lessons_by_course,
            progress_by_course,
        ) = await self._repo.get_student_dashboard_progress_batch(
            current_user.id, course_ids
        )

        course_items: list[StudentEnrolledCourseItem] = []
        for row in rows:
            cid = row["course_id"]
            published_lesson_ids = lessons_by_course.get(cid, [])
            published_lesson_set = set(published_lesson_ids)
            total = len(published_lesson_ids)
            progresses = progress_by_course.get(cid, [])
            completed_ids = {
                lid
                for lid, is_done in progresses
                if is_done and lid in published_lesson_set
            }
            completed = len(completed_ids)
            last_accessed_lid = progresses[0][0] if progresses else None
            pct = round((completed / total * 100.0), 1) if total > 0 else 0.0

            next_lid = None
            for lid in published_lesson_ids:
                if lid not in completed_ids:
                    next_lid = lid
                    break

            course_items.append(
                StudentEnrolledCourseItem(
                    course_id=cid,
                    class_id=row["class_id"],
                    course_title=row["course_title"],
                    course_slug=row["course_slug"],
                    course_description=row["course_description"],
                    class_name=row["class_name"],
                    teacher_name=row["teacher_name"],
                    enrolled_at=row["enrolled_at"],
                    total_lessons=total,
                    completed_lessons=completed,
                    progress_percentage=pct,
                    last_accessed_lesson_id=last_accessed_lid,
                    next_lesson_id=next_lid,
                )
            )
        return course_items
