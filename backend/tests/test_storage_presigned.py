"""Tests for P4 S3/Backblaze B2 presigned PUT/GET storage, anti-replay, and IDOR."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from botocore.exceptions import ClientError
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    StorageError,
)
from backend.app.core.errors import (
    ValidationError as AppValidationError,
)
from backend.app.infrastructure.redis import InMemoryRedisClient, RedisService
from backend.app.infrastructure.storage.base import (
    PresignedUploadTarget,
    StoredObjectMetadata,
)
from backend.app.infrastructure.storage.local import LocalStorageService
from backend.app.infrastructure.storage.s3 import S3StorageService
from backend.app.models.auth import Role, SystemRole, User
from backend.app.models.course import (
    Course,
    CourseStatus,
    Document,
    Lesson,
    LessonStatus,
)
from backend.app.schemas.course import (
    DocumentCompleteUploadRequest,
    DocumentPresignUploadRequest,
)
from backend.app.services.course_service import CourseService


def _make_user(role_name: SystemRole, uid: uuid.UUID | None = None) -> User:
    u = User(
        id=uid or uuid.uuid4(),
        email=f"{uuid.uuid4().hex[:6]}@adaptivelearn.ai",
        password_hash="x",
        full_name="Test User",
        is_active=True,
    )
    u.roles = [Role(name=role_name.value, description="")]
    return u


def _make_lesson(owner_id: uuid.UUID) -> Lesson:
    course = Course(
        id=uuid.uuid4(),
        title="Course",
        slug="course",
        creator_id=owner_id,
        status=CourseStatus.PUBLISHED.value,
    )
    lesson = Lesson(
        id=uuid.uuid4(),
        course_id=course.id,
        title="Lesson 1",
        position=1,
        status=LessonStatus.PUBLISHED.value,
    )
    lesson.course = course
    return lesson


class _FakeS3Storage:
    supports_presigned_urls = True

    def __init__(self) -> None:
        self.objects: dict[str, StoredObjectMetadata] = {}
        self.deleted_keys: list[str] = []

    async def generate_presigned_upload_url(
        self, path: str, content_type: str, expires_in: int = 900
    ) -> PresignedUploadTarget:
        return PresignedUploadTarget(
            url=f"https://s3.us-west-004.backblazeb2.com/test-bucket/{path}?sig=ok",
            method="PUT",
            headers={"Content-Type": content_type},
            expires_in=expires_in,
        )

    async def head_object(self, path: str) -> StoredObjectMetadata:
        meta = self.objects.get(path)
        if meta is None:
            raise StorageError(message="Not found", status_code=404)
        return meta

    async def delete(self, path: str) -> bool:
        self.deleted_keys.append(path)
        return self.objects.pop(path, None) is not None

    async def generate_access_url(
        self,
        path: str,
        expires_in: int = 300,
        *,
        filename: str | None = None,  # noqa: ARG002
        content_type: str | None = None,  # noqa: ARG002
    ) -> str:
        return (
            f"https://s3.us-west-004.backblazeb2.com/test-bucket/{path}"
            f"?X-Amz-Expires={expires_in}"
        )


def test_presign_request_rejects_client_supplied_storage_key() -> None:
    """extra='forbid' prevents clients from injecting arbitrary object keys."""
    with pytest.raises(ValidationError):
        DocumentPresignUploadRequest(
            file_name="notes.pdf",
            content_type="application/pdf",
            file_size=1024,
            storage_key="../../etc/passwd",  # type: ignore[call-arg]
        )


def test_s3_storage_backblaze_b2_presign_and_head_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S3StorageService supports separate public endpoint and B2 path style."""
    created_clients: list[dict[str, Any]] = []

    class _MockClient:
        def __init__(self, ep: str | None) -> None:
            self.ep = ep

        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:  # noqa: N803
            _ = (Bucket, Key)
            return {
                "ContentLength": 2048,
                "ContentType": "application/pdf",
                "ETag": '"abc123"',
            }

        def generate_presigned_url(
            self,
            ClientMethod: str,  # noqa: N803
            Params: dict[str, Any],  # noqa: N803
            ExpiresIn: int,  # noqa: N803
            HttpMethod: str | None = None,  # noqa: N803
        ) -> str:
            _ = HttpMethod
            return (
                f"{self.ep}/{Params['Bucket']}/{Params['Key']}"
                f"?method={ClientMethod}&exp={ExpiresIn}"
            )

    class _MockSession:
        def client(self, _svc: str, **kwargs: Any) -> _MockClient:
            created_clients.append(kwargs)
            return _MockClient(kwargs.get("endpoint_url"))

    monkeypatch.setattr(
        "backend.app.infrastructure.storage.s3.boto3.session.Session",
        _MockSession,
    )

    svc = S3StorageService(
        bucket="adaptivelearn-b2",
        endpoint_url="https://internal.s3.local",
        public_endpoint_url="https://s3.us-west-004.backblazeb2.com",
        access_key="key",
        secret_key="secret",
        region_name="us-west-004",
        addressing_style="path",
    )
    assert len(created_clients) == 2
    assert svc.supports_presigned_urls is True


@pytest.mark.asyncio
async def test_s3_head_object_maps_404_to_storage_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing S3 object raises StorageError(404)."""

    class _MockClient:
        def head_object(self, **_kwargs: Any) -> dict[str, Any]:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}},
                "HeadObject",
            )

    class _MockSession:
        def client(self, _svc: str, **_kwargs: Any) -> _MockClient:
            return _MockClient()

    monkeypatch.setattr(
        "backend.app.infrastructure.storage.s3.boto3.session.Session",
        _MockSession,
    )
    svc = S3StorageService(
        bucket="b", endpoint_url="https://s3.us-west-004.backblazeb2.com"
    )
    with pytest.raises(StorageError) as exc_info:
        await svc.head_object("courses/a/missing.pdf")
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_presigned_upload_complete_replay_and_idor_guards() -> None:
    """Full presign -> HEAD verify -> complete, plus IDOR, replay, and size guards."""
    owner = _make_user(SystemRole.TEACHER)
    other_teacher = _make_user(SystemRole.TEACHER)
    lesson = _make_lesson(owner.id)
    storage = _FakeS3Storage()
    redis_svc = RedisService(client=InMemoryRedisClient())
    settings = Settings(_env_file=None, MAX_DOCUMENT_UPLOAD_SIZE_BYTES=5000)  # type: ignore[call-arg]

    svc = CourseService(
        session=MagicMock(),
        storage=storage,  # type: ignore[arg-type]
        settings=settings,
        redis_svc=redis_svc,
    )
    svc._repo.get_lesson_by_id = AsyncMock(return_value=lesson)  # type: ignore[method-assign]
    svc._repo.list_documents_by_lesson = AsyncMock(return_value=[])  # type: ignore[method-assign]

    async def _create_doc(doc: Document) -> Document:
        doc.id = uuid.uuid4()
        return doc

    svc._repo.create_document = _create_doc  # type: ignore[method-assign]

    presign = await svc.create_document_upload_presign(
        lesson.id,
        DocumentPresignUploadRequest(
            file_name="lecture_01.pdf",
            content_type="application/pdf",
            file_size=1200,
        ),
        owner,
    )
    assert presign.upload_strategy == "presigned_put"
    assert presign.upload_id is not None

    # Extract server-generated storage key stored in Redis intent
    intent = await redis_svc.get_json(f"upload_intent:doc:{presign.upload_id}")
    assert isinstance(intent, dict)
    server_key = intent["storage_key"]
    assert server_key.startswith(f"courses/{lesson.course_id}/lessons/{lesson.id}/")

    # Other teacher cannot complete someone else's upload intent (IDOR)
    other_lesson = _make_lesson(other_teacher.id)
    svc._repo.get_lesson_by_id = AsyncMock(return_value=other_lesson)  # type: ignore[method-assign]
    with pytest.raises(ForbiddenError):
        await svc.complete_document_upload(
            other_lesson.id,
            presign.upload_id,
            DocumentCompleteUploadRequest(title="Hijack"),
            other_teacher,
        )

    # Restore owner lesson; object not yet uploaded -> ValidationError
    svc._repo.get_lesson_by_id = AsyncMock(return_value=lesson)  # type: ignore[method-assign]
    with pytest.raises(AppValidationError, match="not found in storage"):
        await svc.complete_document_upload(
            lesson.id,
            presign.upload_id,
            DocumentCompleteUploadRequest(title="Missing"),
            owner,
        )

    # Replay after claimed intent returns 409 ConflictError
    with pytest.raises(ConflictError):
        await svc.complete_document_upload(
            lesson.id,
            presign.upload_id,
            DocumentCompleteUploadRequest(title="Replay"),
            owner,
        )

    # Happy path: fresh presign + uploaded object passes HEAD check
    presign2 = await svc.create_document_upload_presign(
        lesson.id,
        DocumentPresignUploadRequest(
            file_name="lecture_02.pdf",
            content_type="application/pdf",
            file_size=1500,
        ),
        owner,
    )
    assert presign2.upload_id is not None
    intent2 = await redis_svc.get_json(f"upload_intent:doc:{presign2.upload_id}")
    server_key2 = intent2["storage_key"]
    storage.objects[server_key2] = StoredObjectMetadata(
        size_bytes=1500, content_type="application/pdf"
    )
    created = await svc.complete_document_upload(
        lesson.id,
        presign2.upload_id,
        DocumentCompleteUploadRequest(title="Lecture 2"),
        owner,
    )
    assert created.storage_path == server_key2
    assert created.file_size == 1500

    # Oversized object in storage is deleted and rejected
    presign3 = await svc.create_document_upload_presign(
        lesson.id,
        DocumentPresignUploadRequest(
            file_name="big.pdf",
            content_type="application/pdf",
            file_size=1000,
        ),
        owner,
    )
    assert presign3.upload_id is not None
    intent3 = await redis_svc.get_json(f"upload_intent:doc:{presign3.upload_id}")
    server_key3 = intent3["storage_key"]
    storage.objects[server_key3] = StoredObjectMetadata(size_bytes=999999)
    with pytest.raises(AppValidationError, match="exceeds"):
        await svc.complete_document_upload(
            lesson.id,
            presign3.upload_id,
            DocumentCompleteUploadRequest(title="Too Big"),
            owner,
        )
    assert server_key3 in storage.deleted_keys

    # Unknown upload_id returns 404
    with pytest.raises(NotFoundError):
        await svc.complete_document_upload(
            lesson.id,
            uuid.uuid4().hex,
            DocumentCompleteUploadRequest(title="Unknown"),
            owner,
        )


@pytest.mark.asyncio
async def test_download_url_rbac_and_local_fallback(tmp_path: Any) -> None:
    """S3 returns presigned_get; Local returns proxy_stream; unenrolled gets 403."""
    owner = _make_user(SystemRole.TEACHER)
    student = _make_user(SystemRole.STUDENT)
    lesson = _make_lesson(owner.id)
    doc = Document(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        title="Slides",
        storage_path="courses/c/lessons/l/slides.pdf",
        file_name="slides.pdf",
        mime_type="application/pdf",
        file_size=1024,
        position=1,
        status="PUBLISHED",
    )
    doc.lesson = lesson

    # S3 presigned GET
    s3_svc = CourseService(
        session=MagicMock(),
        storage=_FakeS3Storage(),  # type: ignore[arg-type]
        settings=Settings(
            _env_file=None,  # type: ignore[call-arg]
            STORAGE_PRESIGNED_DOWNLOAD_EXPIRE_SECONDS=300,
        ),
    )
    s3_svc._repo.get_document_by_id = AsyncMock(return_value=doc)  # type: ignore[method-assign]
    s3_svc._repo.is_student_enrolled_in_course = AsyncMock(return_value=False)  # type: ignore[method-assign]

    with pytest.raises(ForbiddenError):
        await s3_svc.get_document_download_url(doc.id, student)

    s3_svc._repo.is_student_enrolled_in_course = AsyncMock(return_value=True)  # type: ignore[method-assign]
    dl = await s3_svc.get_document_download_url(doc.id, student)
    assert dl.strategy == "presigned_get"
    assert dl.expires_in == 300
    assert "backblazeb2.com" in dl.download_url

    # Local fallback returns proxy_stream
    local_svc = CourseService(
        session=MagicMock(),
        storage=LocalStorageService(root_dir=tmp_path),
        settings=Settings(_env_file=None),  # type: ignore[call-arg]
    )
    local_svc._repo.get_document_by_id = AsyncMock(return_value=doc)  # type: ignore[method-assign]
    dl_local = await local_svc.get_document_download_url(doc.id, owner)
    assert dl_local.strategy == "proxy_stream"
    assert dl_local.download_url == f"/api/v1/documents/{doc.id}/download"
