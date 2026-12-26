"""API endpoints for managing individual Video and Document content items."""

import re
import uuid
from collections.abc import AsyncIterator
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import (
    get_course_service,
    get_current_user,
    get_jwt_service,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    has_permission,
)
from backend.app.core.errors import (
    AuthenticationError,
    ForbiddenError,
    InvalidTokenError,
    TokenExpiredError,
    TokenTypeMismatchError,
)
from backend.app.core.rate_limit import build_ip_rate_limit_dependency
from backend.app.core.security import JWTService, TokenType, ensure_token_not_revoked
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import Role, User
from backend.app.schemas.course import (
    DocumentResponse,
    DocumentUpdate,
    VideoResponse,
    VideoUpdate,
)
from backend.app.services.course_service import CourseService

router = APIRouter()

require_teacher_lesson_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_UPDATE,)
)
require_teacher_lesson_delete = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.LESSON_DELETE,)
)


# ==============================================================================
# VIDEO ENDPOINTS
# ==============================================================================


async def _resolve_video_stream_user(
    request: Request,
    token: str | None,
    db: AsyncSession,
    jwt_svc: JWTService,
    redis_svc: RedisService,
) -> User:
    """Authenticate video streaming requests via Bearer header or ?token= param."""
    token_str: str | None = None
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.strip():
        parts = auth_header.strip().split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationError(
                message="Invalid authentication scheme; Bearer token required",
                code="INVALID_SCHEME",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        token_str = parts[1].strip()
    elif token and token.strip():
        token_str = token.strip()

    if not token_str:
        raise AuthenticationError(
            message="Authentication credentials were not provided",
            code="NOT_AUTHENTICATED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = jwt_svc.decode_token(token_str, expected_type=TokenType.ACCESS)
    except TokenExpiredError:
        raise
    except TokenTypeMismatchError as exc:
        raise InvalidTokenError(
            message="Invalid token type: access token required"
        ) from exc

    try:
        user_uuid = uuid.UUID(payload.sub)
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError(
            message="Invalid subject identifier in authentication token"
        ) from exc

    await ensure_token_not_revoked(redis_svc, payload.jti)

    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == user_uuid)
    )
    if user is None:
        raise AuthenticationError(
            message="User account associated with this token does not exist",
            code="USER_NOT_FOUND",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AuthenticationError(
            message="User account is deactivated",
            code="USER_INACTIVE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


def _parse_byte_range(range_header: str, total_size: int) -> tuple[int, int] | None:
    """Parse a single HTTP Range header (`bytes=start-end`). Returns None if invalid."""
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match:
        return None
    start_str, end_str = match.groups()
    if not start_str and not end_str:
        return None
    if not start_str:
        suffix = int(end_str)
        if suffix <= 0:
            return None
        start = max(0, total_size - suffix)
        end = total_size - 1
        return start, end
    start = int(start_str)
    end = int(end_str) if end_str else total_size - 1
    if start >= total_size or start > end:
        return None
    end = min(end, total_size - 1)
    return start, end


async def _slice_async_stream(
    stream: AsyncIterator[bytes],
    start: int,
    end: int,
) -> AsyncIterator[bytes]:
    """Yield only bytes in inclusive range [start, end] from an async byte stream."""
    offset = 0
    async for chunk in stream:
        chunk_len = len(chunk)
        chunk_start = offset
        chunk_end = offset + chunk_len - 1
        offset += chunk_len
        if chunk_end < start:
            continue
        if chunk_start > end:
            break
        slice_start = max(0, start - chunk_start)
        slice_end = min(chunk_len, end - chunk_start + 1)
        yield chunk[slice_start:slice_end]


@router.get(
    "/videos/{video_id}/stream",
    status_code=status.HTTP_200_OK,
    summary="Stream uploaded lesson video with HTTP Range support",
    response_class=StreamingResponse,
)
async def stream_video(
    video_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
    service: Annotated[CourseService, Depends(get_course_service)],
    token: str | None = Query(
        default=None,
        description="Optional access token for native HTML5 <video> playback.",
    ),
) -> Response:
    """Authorize access and stream lesson video bytes with HTTP Range support."""
    current_user = await _resolve_video_stream_user(
        request, token, db, jwt_svc, redis_svc
    )
    if not has_permission(current_user, SystemPermission.LESSON_READ):
        raise ForbiddenError(
            message="User lacks required permissions to perform this action",
            code="FORBIDDEN_PERMISSION",
        )
    _video, stream, content_length, media_type = await service.stream_video(
        video_id, current_user
    )

    base_headers = {
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }

    range_header = request.headers.get("range")
    if range_header and content_length is not None and content_length > 0:
        parsed_range = _parse_byte_range(range_header, content_length)
        if parsed_range is None:
            return Response(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                headers={
                    **base_headers,
                    "Content-Range": f"bytes */{content_length}",
                },
            )
        start, end = parsed_range
        sliced_length = end - start + 1
        return StreamingResponse(
            _slice_async_stream(stream, start, end),
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=media_type,
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{content_length}",
                "Content-Length": str(sliced_length),
            },
        )

    if content_length is not None:
        base_headers["Content-Length"] = str(content_length)

    return StreamingResponse(
        stream,
        status_code=status.HTTP_200_OK,
        media_type=media_type,
        headers=base_headers,
    )


@router.get(
    "/videos/{video_id}",
    response_model=VideoResponse,
    status_code=status.HTTP_200_OK,
    summary="Get video metadata",
    dependencies=[Depends(require_permissions(SystemPermission.LESSON_READ))],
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
    dependencies=[Depends(require_teacher_lesson_update)],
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
    dependencies=[Depends(require_teacher_lesson_delete)],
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
    "/documents/{document_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Download document binary content",
    response_class=StreamingResponse,
    dependencies=[
        Depends(require_permissions(SystemPermission.LESSON_READ)),
        Depends(
            build_ip_rate_limit_dependency(
                scope="document_download",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def download_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> Response:
    """Authorize user access and stream document binary content or redirect."""
    doc, stream, content_length = await service.download_document(
        document_id, current_user
    )
    if stream is None:
        return RedirectResponse(
            url=doc.storage_path.strip(),
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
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
    dependencies=[Depends(require_permissions(SystemPermission.LESSON_READ))],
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
    dependencies=[Depends(require_teacher_lesson_update)],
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
    dependencies=[Depends(require_teacher_lesson_delete)],
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CourseService, Depends(get_course_service)],
) -> None:
    """Delete document and remove binary object from storage."""
    await service.delete_document(document_id, current_user)
