"""API endpoints for managing individual Video and Document content items."""

import re
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    require_teacher,
)
from backend.app.core.rate_limit import build_ip_rate_limit_dependency
from backend.app.models.auth import User
from backend.app.schemas.course import (
    DocumentDownloadUrlResponse,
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
    dependencies=[Depends(require_teacher)],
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
    dependencies=[Depends(require_teacher)],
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


def _build_content_disposition(filename: str) -> str:
    """Build a safe RFC 5987 Content-Disposition header without header injection."""
    clean = re.sub(r"[\r\n\"]", "_", filename).strip() or "document"
    ascii_fallback = re.sub(r"[^A-Za-z0-9._-]", "_", clean).strip("._") or "document"
    utf8_encoded = quote(clean, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


@router.get(
    "/documents/{document_id}/download-url",
    response_model=DocumentDownloadUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authorized document download URL (presigned GET or proxy stream)",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="document_download",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        )
    ],
)
async def get_document_download_url(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> DocumentDownloadUrlResponse:
    """Authorize access and issue a short-lived presigned URL on S3/B2 or proxy URL."""
    return await service.get_document_download_url(document_id, current_user)


@router.get(
    "/documents/{document_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Download document binary content",
    response_class=StreamingResponse,
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="document_download",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        )
    ],
)
async def download_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> StreamingResponse:
    """Authorize user access and stream document binary content via StorageService."""
    doc, stream, content_length = await service.download_document(
        document_id, current_user
    )
    media_type = (doc.mime_type or "application/octet-stream").split(";")[0].strip()
    headers = {
        "Content-Disposition": _build_content_disposition(doc.file_name or doc.title),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    if content_length is not None:
        headers["Content-Length"] = str(content_length)

    return StreamingResponse(
        stream,
        media_type=media_type,
        headers=headers,
    )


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
    dependencies=[Depends(require_teacher)],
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
    dependencies=[Depends(require_teacher)],
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete document and remove binary object from storage."""
    await service.delete_document(document_id, current_user)
