"""API endpoints for Lesson management and content attachment (videos, documents)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_roles,
)
from backend.app.models.auth import SystemRole, User
from backend.app.schemas.course import (
    DocumentCreate,
    DocumentResponse,
    LessonResponse,
    LessonUpdate,
    VideoCreate,
    VideoResponse,
)
from backend.app.services.course_service import CourseService

router = APIRouter()


@router.get(
    "/{lesson_id}",
    response_model=LessonResponse,
    status_code=status.HTTP_200_OK,
    summary="Get lesson details by ID",
)
async def get_lesson(
    lesson_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> LessonResponse:
    """Retrieve instructional lesson details."""
    lesson = await service.get_lesson(lesson_id, current_user)
    return LessonResponse.model_validate(lesson)


@router.patch(
    "/{lesson_id}",
    response_model=LessonResponse,
    status_code=status.HTTP_200_OK,
    summary="Update lesson content",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    "/{lesson_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register document metadata for lesson",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
