"""API endpoints for Lesson management and content attachment (videos, documents)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    can_manage_course,
    is_admin,
)
from backend.app.core.rate_limit import build_ip_rate_limit_dependency
from backend.app.models.auth import User
from backend.app.schemas.course import (
    DocumentCreate,
    DocumentResponse,
    LessonDetailResponse,
    LessonResponse,
    LessonUpdate,
    VideoCreate,
    VideoResponse,
)
from backend.app.schemas.student import (
    LessonProgressResponse,
    LessonProgressUpdate,
)
from backend.app.services.course_service import CourseService

router = APIRouter()

require_student_lesson_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.LESSON_READ,)
)
require_teacher_lesson_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_UPDATE,)
)
require_teacher_lesson_delete = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_DELETE,)
)


@router.get(
    "/{lesson_id}",
    response_model=LessonDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get lesson details by ID",
    dependencies=[Depends(require_permissions(SystemPermission.LESSON_READ))],
)
async def get_lesson(
    lesson_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonDetailResponse:
    """Retrieve instructional lesson details including attached media."""
    lesson = await service.get_lesson(lesson_id, current_user)
    resp = LessonDetailResponse.model_validate(lesson)
    is_course_manager = (
        can_manage_course(current_user, lesson.course)
        if lesson.course is not None
        else is_admin(current_user)
    )
    if not is_course_manager:
        progress = await service.record_lesson_progress(lesson_id, current_user)
        resp.is_completed = progress.is_completed
        resp.last_accessed_at = progress.last_accessed_at
    else:
        existing_progress = await service.get_lesson_progress(lesson_id, current_user)
        if existing_progress:
            resp.is_completed = existing_progress.is_completed
            resp.last_accessed_at = existing_progress.last_accessed_at
    return resp


@router.post(
    "/{lesson_id}/progress",
    response_model=LessonProgressResponse,
    status_code=status.HTTP_200_OK,
    summary="Record or toggle lesson progress",
    dependencies=[Depends(require_student_lesson_read)],
)
async def update_lesson_progress(
    lesson_id: uuid.UUID,
    payload: LessonProgressUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonProgressResponse:
    """Record student lesson completion state."""
    progress = await service.record_lesson_progress(
        lesson_id, current_user, is_completed=payload.is_completed
    )
    return LessonProgressResponse.model_validate(progress)


@router.patch(
    "/{lesson_id}",
    response_model=LessonResponse,
    status_code=status.HTTP_200_OK,
    summary="Update lesson content",
    dependencies=[Depends(require_teacher_lesson_update)],
)
async def update_lesson(
    lesson_id: uuid.UUID,
    payload: LessonUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonResponse:
    """Update lesson title, description, position, or status."""
    lesson = await service.update_lesson(lesson_id, payload, current_user)
    return LessonResponse.model_validate(lesson)


@router.delete(
    "/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a lesson",
    dependencies=[Depends(require_teacher_lesson_delete)],
)
async def delete_lesson(
    lesson_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete a lesson and its attached media/documents."""
    await service.delete_lesson(lesson_id, current_user)


# ==============================================================================
# CONTENT ATTACHMENT ENDPOINTS
# ==============================================================================


@router.post(
    "/{lesson_id}/videos",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Attach video metadata to lesson",
    dependencies=[Depends(require_teacher_lesson_update)],
)
async def create_video(
    lesson_id: uuid.UUID,
    payload: VideoCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> VideoResponse:
    """Attach a video metadata reference to an instructional lesson."""
    video = await service.create_video(lesson_id, payload, current_user)
    return VideoResponse.model_validate(video)


@router.post(
    "/{lesson_id}/videos/upload",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload video file to lesson",
    dependencies=[
        Depends(require_teacher_lesson_update),
        Depends(
            build_ip_rate_limit_dependency(
                scope="video_upload",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def upload_video(
    lesson_id: uuid.UUID,
    file: Annotated[
        UploadFile,
        File(description="Video binary file (MP4/WEBM/MOV/OGG)"),
    ],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    description: Annotated[str | None, Form()] = None,
) -> VideoResponse:
    """Securely upload a lesson video file into object storage and register metadata."""
    video = await service.upload_video(
        lesson_id=lesson_id,
        file=file,
        title=title,
        description=description,
        current_user=current_user,
    )
    return VideoResponse.model_validate(video)


@router.post(
    "/{lesson_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register document metadata for lesson",
    dependencies=[Depends(require_teacher_lesson_update)],
)
async def register_document_metadata(
    lesson_id: uuid.UUID,
    payload: DocumentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> DocumentResponse:
    """Register document metadata referencing external or pre-uploaded storage."""
    document = await service.register_document_metadata(
        lesson_id, payload, current_user
    )
    return DocumentResponse.model_validate(document)


@router.post(
    "/{lesson_id}/documents/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload document file to lesson",
    dependencies=[
        Depends(require_teacher_lesson_update),
        Depends(
            build_ip_rate_limit_dependency(
                scope="document_upload",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def upload_document(
    lesson_id: uuid.UUID,
    file: Annotated[
        UploadFile,
        File(description="Document binary file (PDF/DOCX/TXT)"),
    ],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
    description: Annotated[str | None, Form()] = None,
) -> DocumentResponse:
    """Securely upload a document file into object storage and register metadata."""
    document = await service.upload_document(
        lesson_id=lesson_id,
        file=file,
        title=title,
        description=description,
        current_user=current_user,
    )
    return DocumentResponse.model_validate(document)
