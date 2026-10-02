"""API endpoints for managing individual Video and Document content items."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_roles,
)
from backend.app.models.auth import SystemRole, User
from backend.app.schemas.course import (
    DocumentResponse,
    DocumentUpdate,
    VideoResponse,
    VideoUpdate,
)
from backend.app.services.course_service import CourseService

router = APIRouter()


# ==============================================================================
# VIDEO ENDPOINTS
# ==============================================================================


@router.get(
    "/videos/{video_id}",
    response_model=VideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Get video metadata",
)
async def get_video(
    video_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> VideoResponse:
    """Retrieve video metadata."""
    video = await service.get_video(video_id, current_user)
    return VideoResponse.model_validate(video)


@router.patch(
    "/videos/{video_id}",
    response_model=VideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Update video metadata",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def update_video(
    video_id: uuid.UUID,
    payload: VideoUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> VideoResponse:
    """Update video title, storage reference, or position."""
    video = await service.update_video(video_id, payload, current_user)
    return VideoResponse.model_validate(video)


@router.delete(
    "/videos/{video_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete video",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def delete_video(
    video_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete video metadata reference."""
    await service.delete_video(video_id, current_user)


# ==============================================================================
# DOCUMENT ENDPOINTS
# ==============================================================================


@router.get(
    "/documents/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get document metadata and access URL",
)
async def get_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> DocumentResponse:
    """Retrieve document metadata along with an authorized access URL."""
    doc, access_url = await service.get_document(document_id, current_user)
    resp = DocumentResponse.model_validate(doc)
    resp.access_url = access_url
    return resp


@router.patch(
    "/documents/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update document metadata",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def update_document(
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> DocumentResponse:
    """Update document metadata attributes."""
    updated = await service.update_document(document_id, payload, current_user)
    return DocumentResponse.model_validate(updated)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete document",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete document and remove binary object from storage."""
    await service.delete_document(document_id, current_user)
