"""Pydantic V2 schemas for Course, Class, Enrollment, Lesson, Video, and Document."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.models.course import (
    ClassStatus,
    ContentStatus,
    CourseStatus,
    EnrollmentStatus,
    LessonStatus,
)


class PaginationMeta(BaseModel):
    """Metadata describing query pagination results."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1, description="Current 1-based page number")
    page_size: int = Field(ge=1, le=100, description="Number of items per page")
    total: int = Field(ge=0, description="Total count of matching items")
    pages: int = Field(ge=0, description="Total number of pages available")


# ==============================================================================
# COURSE SCHEMAS
# ==============================================================================


class CourseCreate(BaseModel):
    """Request payload to create a new instructional course."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255, description="Course title")
    description: str | None = Field(default=None, description="Detailed syllabus")
    slug: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        description="URL-friendly slug (auto-generated if omitted)",
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str | None) -> str | None:
        if v is not None:
            clean = v.strip().lower()
            if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", clean):
                raise ValueError(
                    "Slug must contain only lowercase alphanumeric characters "
                    "and hyphens."
                )
            return clean
        return None


class CourseUpdate(BaseModel):
    """Request payload to update an existing course."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    status: CourseStatus | None = Field(default=None)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str | None) -> str | None:
        if v is not None:
            clean = v.strip().lower()
            if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", clean):
                raise ValueError(
                    "Slug must contain only lowercase alphanumeric characters "
                    "and hyphens."
                )
            return clean
        return None


class CourseResponse(BaseModel):
    """Response representation of a Course entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    slug: str
    description: str | None
    creator_id: uuid.UUID
    status: CourseStatus
    created_at: datetime
    updated_at: datetime


class CourseListResponse(BaseModel):
    """Paginated list response of Course entities."""

    model_config = ConfigDict(extra="forbid")

    items: list[CourseResponse]
    pagination: PaginationMeta


# ==============================================================================
# CLASS SCHEMAS
# ==============================================================================


class ClassCreate(BaseModel):
    """Request payload to create a new Class cohort."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=255, description="Cohort name")
    description: str | None = Field(default=None)
    teacher_id: uuid.UUID | None = Field(
        default=None,
        description="Assigned educator (defaults to creator if teacher)",
    )
    status: ClassStatus = Field(
        default=ClassStatus.DRAFT,
        description="Initial cohort publication status (defaults to DRAFT)",
    )


class ClassUpdate(BaseModel):
    """Request payload to update an existing Class."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    teacher_id: uuid.UUID | None = Field(default=None)
    status: ClassStatus | None = Field(default=None)


class ClassResponse(BaseModel):
    """Response representation of a Class entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    name: str
    description: str | None
    status: ClassStatus
    created_at: datetime
    updated_at: datetime


class ClassListResponse(BaseModel):
    """Paginated list response of Class entities."""

    model_config = ConfigDict(extra="forbid")

    items: list[ClassResponse]
    pagination: PaginationMeta


class AvailableClassResponse(BaseModel):
    """Public/discoverable Class cohort item for learner enrollment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    course_slug: str
    course_description: str | None = None
    teacher_id: uuid.UUID
    teacher_name: str | None = None
    name: str
    description: str | None = None
    status: ClassStatus
    student_count: int = 0
    is_enrolled: bool = False
    created_at: datetime
    updated_at: datetime


class AvailableClassListResponse(BaseModel):
    """Paginated list response of open published classes."""

    model_config = ConfigDict(extra="forbid")

    items: list[AvailableClassResponse]
    pagination: PaginationMeta


# ==============================================================================
# ENROLLMENT SCHEMAS
# ==============================================================================


class EnrollmentCreate(BaseModel):
    """Request payload to enroll a student into a class."""

    model_config = ConfigDict(extra="forbid")

    student_id: uuid.UUID | None = Field(
        default=None,
        description="ID of student to enroll (defaults to authenticated student)",
    )


class EnrollmentUpdate(BaseModel):
    """Request payload to update student enrollment status."""

    model_config = ConfigDict(extra="forbid")

    status: EnrollmentStatus


class EnrollmentResponse(BaseModel):
    """Response representation of an Enrollment entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    class_id: uuid.UUID
    status: EnrollmentStatus
    enrolled_at: datetime
    created_at: datetime
    updated_at: datetime
    student_name: str | None = None
    student_email: str | None = None


class EnrollmentListResponse(BaseModel):
    """Paginated list response of Enrollment entities."""

    model_config = ConfigDict(extra="forbid")

    items: list[EnrollmentResponse]
    pagination: PaginationMeta


# ==============================================================================
# LESSON SCHEMAS
# ==============================================================================


class LessonCreate(BaseModel):
    """Request payload to create a new Lesson in a Course."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None)
    position: int | None = Field(
        default=None,
        ge=1,
        description="Deterministic position index (appended if omitted)",
    )


class LessonUpdate(BaseModel):
    """Request payload to update an existing Lesson."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    position: int | None = Field(default=None, ge=1)
    status: LessonStatus | None = Field(default=None)


class LessonResponse(BaseModel):
    """Response representation of a Lesson entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    description: str | None
    position: int
    status: LessonStatus
    created_at: datetime
    updated_at: datetime


class LessonListResponse(BaseModel):
    """List response of Lesson entities."""

    model_config = ConfigDict(extra="forbid")

    items: list[LessonResponse]
    pagination: PaginationMeta


class LessonReorderItem(BaseModel):
    """Item for specifying the position of a lesson."""

    model_config = ConfigDict(extra="forbid")

    lesson_id: uuid.UUID
    position: int = Field(ge=1)


class LessonReorderRequest(BaseModel):
    """Batch reorder request payload for course lessons."""

    model_config = ConfigDict(extra="forbid")

    orders: list[LessonReorderItem] = Field(min_length=1)


# ==============================================================================
# VIDEO SCHEMAS
# ==============================================================================


class VideoCreate(BaseModel):
    """Request payload to register video metadata for a lesson."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None)
    storage_path: str = Field(min_length=1, max_length=500)
    duration_seconds: int | None = Field(default=None, ge=0)
    position: int | None = Field(default=None, ge=1)


class VideoUpdate(BaseModel):
    """Request payload to update video metadata."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    storage_path: str | None = Field(default=None, min_length=1, max_length=500)
    duration_seconds: int | None = Field(default=None, ge=0)
    position: int | None = Field(default=None, ge=1)
    status: ContentStatus | None = Field(default=None)


class VideoResponse(BaseModel):
    """Response representation of a Video metadata entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    title: str
    description: str | None
    storage_path: str
    duration_seconds: int | None
    position: int
    status: ContentStatus
    created_at: datetime
    updated_at: datetime


# ==============================================================================
# DOCUMENT SCHEMAS
# ==============================================================================


class DocumentCreate(BaseModel):
    """Request payload to register document metadata for a lesson."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None)
    storage_path: str = Field(min_length=1, max_length=500)
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size: int = Field(ge=0)
    position: int | None = Field(default=None, ge=1)


class DocumentUpdate(BaseModel):
    """Request payload to update document metadata."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    position: int | None = Field(default=None, ge=1)
    status: ContentStatus | None = Field(default=None)


class DocumentResponse(BaseModel):
    """Response representation of a Document metadata entity."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    title: str
    description: str | None
    storage_path: str
    file_name: str
    mime_type: str
    file_size: int
    position: int
    status: ContentStatus
    created_at: datetime
    updated_at: datetime
    access_url: str | None = None


class DocumentPresignUploadRequest(BaseModel):
    """Request payload to initiate a direct presigned upload to object storage."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    file_size: int = Field(gt=0)


class DocumentPresignUploadResponse(BaseModel):
    """Server-generated upload target (never accepts client object keys)."""

    model_config = ConfigDict(extra="forbid")

    upload_id: str | None = None
    upload_strategy: Literal["presigned_put", "proxy_upload"]
    upload_url: str
    method: Literal["PUT", "POST"]
    headers: dict[str, str] = Field(default_factory=dict)
    expires_in: int
    file_name: str
    mime_type: str
    max_size_bytes: int


class DocumentCompleteUploadRequest(BaseModel):
    """Finalize a verified presigned upload and register Document metadata."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None)
    position: int | None = Field(default=None, ge=1)


class DocumentDownloadUrlResponse(BaseModel):
    """Authorized document download descriptor (presigned GET or proxy stream)."""

    model_config = ConfigDict(extra="forbid")

    document_id: uuid.UUID
    download_url: str
    strategy: Literal["presigned_get", "proxy_stream"]
    expires_in: int | None = None
    file_name: str
    mime_type: str
    file_size: int


class LessonDetailResponse(LessonResponse):
    """Detailed Lesson entity including attached instructional content."""

    videos: list[VideoResponse] = Field(default_factory=list)
    documents: list[DocumentResponse] = Field(default_factory=list)
    is_completed: bool = False
    last_accessed_at: datetime | None = None
