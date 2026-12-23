"""API endpoints for Class cohort management and student enrollments."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import SystemPermission, SystemRole
from backend.app.models.auth import User
from backend.app.models.course import EnrollmentStatus
from backend.app.schemas.course import (
    AvailableClassListResponse,
    ClassResponse,
    ClassUpdate,
    EnrollmentCreate,
    EnrollmentListResponse,
    EnrollmentResponse,
)
from backend.app.services.course_service import CourseService

router = APIRouter()

require_teacher_course_read = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_READ,)
)
require_teacher_course_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_UPDATE,)
)
require_teacher_course_delete = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_DELETE,)
)
require_teacher_student_read = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.STUDENT_READ,)
)
require_student_course_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.COURSE_READ,)
)


@router.get(
    "",
    response_model=AvailableClassListResponse,
    status_code=status.HTTP_200_OK,
    summary="List open published classes available for enrollment",
    dependencies=[Depends(require_teacher_course_read)],
)
async def list_available_classes(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    course_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AvailableClassListResponse:
    """List published classes under published courses for discovery and joining."""
    items, pagination = await service.list_available_classes(
        current_user,
        course_id=course_id,
        search=search,
        page=page,
        page_size=page_size,
    )
    return AvailableClassListResponse(items=items, pagination=pagination)


@router.get(
    "/{class_id}",
    response_model=ClassResponse,
    status_code=status.HTTP_200_OK,
    summary="Get class details by ID",
    dependencies=[Depends(require_permissions(SystemPermission.COURSE_READ))],
)
async def get_class(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> ClassResponse:
    """Retrieve class cohort information."""
    class_ = await service.get_class(class_id, current_user)
    return ClassResponse.model_validate(class_)


@router.patch(
    "/{class_id}",
    response_model=ClassResponse,
    status_code=status.HTTP_200_OK,
    summary="Update class metadata",
    dependencies=[Depends(require_teacher_course_update)],
)
async def update_class(
    class_id: uuid.UUID,
    payload: ClassUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> ClassResponse:
    """Update class attributes or assigned teacher."""
    class_ = await service.update_class(class_id, payload, current_user)
    return ClassResponse.model_validate(class_)


@router.delete(
    "/{class_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a class",
    dependencies=[Depends(require_teacher_course_delete)],
)
async def delete_class(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete a class cohort and its enrollments."""
    await service.delete_class(class_id, current_user)


# ==============================================================================
# ENROLLMENT ENDPOINTS
# ==============================================================================


@router.get(
    "/enrollments/me",
    response_model=EnrollmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated student enrollments",
    dependencies=[Depends(require_student_course_read)],
)
async def list_my_enrollments(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    status: EnrollmentStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> EnrollmentListResponse:
    """List class enrollments for the authenticated student."""
    items, pagination = await service.list_my_enrollments(
        current_user, status_filter=status, page=page, page_size=page_size
    )
    result = []
    for e in items:
        resp = EnrollmentResponse.model_validate(e)
        if e.student:
            resp.student_name = e.student.full_name
            resp.student_email = e.student.email
        result.append(resp)
    return EnrollmentListResponse(items=result, pagination=pagination)


@router.post(
    "/{class_id}/enrollments",
    response_model=EnrollmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enroll student into a class",
)
async def enroll_student(
    class_id: uuid.UUID,
    payload: EnrollmentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> EnrollmentResponse:
    """Enroll the authenticated student or enroll a student by teacher/admin."""
    enrollment = await service.enroll_student(class_id, payload, current_user)
    resp = EnrollmentResponse.model_validate(enrollment)
    if enrollment.student:
        resp.student_name = enrollment.student.full_name
        resp.student_email = enrollment.student.email
    return resp


@router.get(
    "/{class_id}/enrollments",
    response_model=EnrollmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List students enrolled in class",
    dependencies=[Depends(require_teacher_student_read)],
)
async def list_class_enrollments(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    status: EnrollmentStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> EnrollmentListResponse:
    """List student roster in a cohort. Restricted to educators and admins."""
    items, pagination = await service.list_class_enrollments(
        class_id, current_user, status_filter=status, page=page, page_size=page_size
    )
    result = []
    for e in items:
        resp = EnrollmentResponse.model_validate(e)
        if e.student:
            resp.student_name = e.student.full_name
            resp.student_email = e.student.email
        result.append(resp)

    return EnrollmentListResponse(items=result, pagination=pagination)


@router.delete(
    "/{class_id}/enrollments/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove student enrollment",
)
async def unenroll_student(
    class_id: uuid.UUID,
    student_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Unenroll a student from a class cohort."""
    await service.unenroll_student(class_id, student_id, current_user)
