"""API endpoints for Course management, course-scoped classes, and lessons."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import SystemPermission, SystemRole
from backend.app.db.session import get_db_session
from backend.app.models.auth import User
from backend.app.models.course import CourseStatus
from backend.app.schemas.course import (
    ClassCreate,
    ClassListResponse,
    ClassResponse,
    CourseCreate,
    CourseListResponse,
    CourseResponse,
    CourseUpdate,
    LessonCreate,
    LessonListResponse,
    LessonReorderRequest,
    LessonResponse,
    PaginationMeta,
)
from backend.app.schemas.student import CourseProgressResponse
from backend.app.services import audit_service
from backend.app.services.course_service import CourseService

router = APIRouter()

require_teacher_course_create = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_CREATE,)
)
require_teacher_course_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_UPDATE,)
)
require_teacher_course_delete = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_DELETE,)
)
require_teacher_lesson_create = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_CREATE,)
)
require_teacher_lesson_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_UPDATE,)
)
require_student_course_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.COURSE_READ,)
)


@router.post(
    "",
    response_model=CourseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new course",
    dependencies=[Depends(require_teacher_course_create)],
)
async def create_course(
    payload: CourseCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> CourseResponse:
    """Create a new course draft. Restricted to educators and administrators."""
    course = await service.create_course(payload, current_user)
    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COURSE_CREATED",
        resource_type="Course",
        resource_id=str(course.id),
        metadata={"title": course.title, "status": course.status},
    )
    return CourseResponse.model_validate(course)


@router.get(
    "",
    response_model=CourseListResponse,
    status_code=status.HTTP_200_OK,
    summary="List available courses",
    dependencies=[Depends(require_permissions(SystemPermission.COURSE_READ))],
)
async def list_courses(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    status: CourseStatus | None = Query(default=None, description="Status filter"),
    mine_only: bool = Query(
        default=False,
        description="When true, return only courses created by the current user",
    ),
) -> CourseListResponse:
    """List published courses for students, or accessible courses for educators."""
    items, pagination = await service.list_courses(
        current_user,
        status_filter=status,
        mine_only=mine_only,
        page=page,
        page_size=page_size,
    )
    return CourseListResponse(
        items=[CourseResponse.model_validate(c) for c in items],
        pagination=pagination,
    )


@router.get(
    "/{course_id}",
    response_model=CourseResponse,
    status_code=status.HTTP_200_OK,
    summary="Get course by ID",
    dependencies=[Depends(require_permissions(SystemPermission.COURSE_READ))],
)
async def get_course(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseResponse:
    """Retrieve detailed course information."""
    course = await service.get_course(course_id, current_user)
    return CourseResponse.model_validate(course)


@router.patch(
    "/{course_id}",
    response_model=CourseResponse,
    status_code=status.HTTP_200_OK,
    summary="Update course metadata or status",
    dependencies=[Depends(require_teacher_course_update)],
)
async def update_course(
    course_id: uuid.UUID,
    payload: CourseUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> CourseResponse:
    """Update course attributes or publication status. Restricted to owner or admin."""
    course = await service.update_course(course_id, payload, current_user)
    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="COURSE_UPDATED",
        resource_type="Course",
        resource_id=str(course.id),
        metadata={"title": course.title, "status": course.status},
    )
    return CourseResponse.model_validate(course)


@router.delete(
    "/{course_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a course",
    dependencies=[Depends(require_teacher_course_delete)],
)
async def delete_course(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete a course and all cascaded content. Restricted to owner or admin."""
    await service.delete_course(course_id, current_user)


# ==============================================================================
# COURSE-SCOPED CLASS ROUTES
# ==============================================================================


@router.post(
    "/{course_id}/classes",
    response_model=ClassResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new class for a course",
    dependencies=[Depends(require_teacher_course_update)],
)
async def create_class(
    course_id: uuid.UUID,
    payload: ClassCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> ClassResponse:
    """Create a new teaching cohort tied to a course."""
    class_ = await service.create_class(course_id, payload, current_user)
    return ClassResponse.model_validate(class_)


@router.get(
    "/{course_id}/classes",
    response_model=ClassListResponse,
    status_code=status.HTTP_200_OK,
    summary="List classes belonging to a course",
    dependencies=[Depends(require_permissions(SystemPermission.COURSE_READ))],
)
async def list_course_classes(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ClassListResponse:
    """List cohorts under a specific course."""
    items, pagination = await service.list_classes_by_course(
        course_id, current_user, page=page, page_size=page_size
    )
    return ClassListResponse(
        items=[ClassResponse.model_validate(c) for c in items],
        pagination=pagination,
    )


# ==============================================================================
# COURSE-SCOPED LESSON ROUTES
# ==============================================================================


@router.post(
    "/{course_id}/lessons",
    response_model=LessonResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a lesson in a course",
    dependencies=[Depends(require_teacher_lesson_create)],
)
async def create_lesson(
    course_id: uuid.UUID,
    payload: LessonCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonResponse:
    """Add a new lesson module to a course syllabus."""
    lesson = await service.create_lesson(course_id, payload, current_user)
    return LessonResponse.model_validate(lesson)


@router.get(
    "/{course_id}/lessons",
    response_model=LessonListResponse,
    status_code=status.HTTP_200_OK,
    summary="List lessons for a course",
    dependencies=[Depends(require_permissions(SystemPermission.LESSON_READ))],
)
async def list_course_lessons(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonListResponse:
    """Retrieve ordered lessons for a course."""
    items, pagination = await service.list_lessons(course_id, current_user)
    return LessonListResponse(
        items=[LessonResponse.model_validate(lesson) for lesson in items],
        pagination=pagination,
    )


@router.post(
    "/{course_id}/lessons/reorder",
    response_model=LessonListResponse,
    status_code=status.HTTP_200_OK,
    summary="Reorder course lessons",
    dependencies=[Depends(require_teacher_lesson_update)],
)
async def reorder_lessons(
    course_id: uuid.UUID,
    payload: LessonReorderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonListResponse:
    """Batch reorder lesson positions."""
    updated = await service.reorder_lessons(course_id, payload.orders, current_user)
    return LessonListResponse(
        items=[LessonResponse.model_validate(lesson) for lesson in updated],
        pagination=PaginationMeta(
            page=1, page_size=len(updated) or 1, total=len(updated), pages=1
        ),
    )


@router.get(
    "/{course_id}/progress",
    response_model=CourseProgressResponse,
    status_code=status.HTTP_200_OK,
    summary="Get course learning progress for student",
    dependencies=[Depends(require_student_course_read)],
)
async def get_course_progress(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> CourseProgressResponse:
    """Retrieve completion metrics for a course."""
    return await service.get_course_progress(course_id, current_user)
