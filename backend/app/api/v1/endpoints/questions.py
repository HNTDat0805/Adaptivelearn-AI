"""API endpoints for Question Bank management."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status

from backend.app.api.deps import (
    get_assessment_service,
    get_current_user,
    require_role_and_permissions,
)
from backend.app.core.authorization import SystemPermission, SystemRole
from backend.app.models.assessment import (
    QuestionDifficulty,
    QuestionStatus,
    QuestionType,
)
from backend.app.models.auth import User
from backend.app.schemas.assessment import (
    QuestionBulkCreateRequest,
    QuestionBulkCreateResponse,
    QuestionCreate,
    QuestionListResponse,
    QuestionResponse,
    QuestionScanResponse,
    QuestionUpdate,
)
from backend.app.services.assessment_service import AssessmentService
from backend.app.services.question_import_service import scan_question_bank_document

router = APIRouter()

require_teacher_assessment_create = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_CREATE,)
)
require_teacher_assessment_read = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_READ,)
)
require_teacher_assessment_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_UPDATE,)
)


@router.post(
    "",
    response_model=QuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create question in Question Bank",
    dependencies=[Depends(require_teacher_assessment_create)],
)
async def create_question(
    payload: QuestionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> QuestionResponse:
    """Create a new question item with option choices for a course."""
    question = await service.create_question(payload, current_user)
    return QuestionResponse.model_validate(question)


@router.get(
    "",
    response_model=QuestionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List questions in Course Question Bank",
    dependencies=[Depends(require_teacher_assessment_read)],
)
@router.get(
    "/course/{course_id}",
    response_model=QuestionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List questions in Course Question Bank by path",
    dependencies=[Depends(require_teacher_assessment_read)],
)
async def list_course_questions(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
    difficulty: QuestionDifficulty | None = Query(default=None),
    question_type: QuestionType | None = Query(default=None),
    status: QuestionStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> QuestionListResponse:
    """List paginated questions belonging to a course curriculum."""
    items, pagination = await service.list_questions(
        course_id=course_id,
        current_user=current_user,
        difficulty=difficulty,
        question_type=question_type,
        status=status,
        page=page,
        page_size=page_size,
    )
    return QuestionListResponse(
        items=[QuestionResponse.model_validate(q) for q in items],
        pagination=pagination,
    )


@router.post(
    "/course/{course_id}/scan",
    response_model=QuestionScanResponse,
    status_code=status.HTTP_200_OK,
    summary="Scan PDF/Word file into preview Question Bank items",
    dependencies=[Depends(require_teacher_assessment_create)],
)
async def scan_course_questions_file(
    course_id: uuid.UUID,
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> QuestionScanResponse:
    """Parse uploaded `.pdf`, `.docx`, or `.txt` into Question Bank preview items."""
    await service.verify_course_question_ownership(course_id, current_user)
    raw_bytes = await file.read()
    return scan_question_bank_document(
        filename=file.filename or "questions.docx",
        raw_bytes=raw_bytes,
    )


@router.post(
    "/course/{course_id}/bulk",
    response_model=QuestionBulkCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk import scanned questions into Course Question Bank",
    dependencies=[Depends(require_teacher_assessment_create)],
)
async def bulk_create_course_questions(
    course_id: uuid.UUID,
    payload: QuestionBulkCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> QuestionBulkCreateResponse:
    """Persist reviewed questions into the specified course's Question Bank."""
    created = await service.bulk_create_questions(
        course_id=course_id,
        items=payload.questions,
        creator=current_user,
    )
    return QuestionBulkCreateResponse(
        created_count=len(created),
        items=[QuestionResponse.model_validate(q) for q in created],
    )


@router.get(
    "/{question_id}",
    response_model=QuestionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Question Bank item details",
    dependencies=[Depends(require_teacher_assessment_read)],
)
async def get_question(
    question_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> QuestionResponse:
    """Retrieve full question details including answer options."""
    question = await service.get_question(question_id, current_user)
    return QuestionResponse.model_validate(question)


@router.patch(
    "/{question_id}",
    response_model=QuestionResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Question Bank item",
    dependencies=[Depends(require_teacher_assessment_update)],
)
async def update_question(
    question_id: uuid.UUID,
    payload: QuestionUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> QuestionResponse:
    """Update question prompt, taxonomy, or active status."""
    question = await service.update_question(question_id, payload, current_user)
    return QuestionResponse.model_validate(question)


@router.delete(
    "/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Question Bank item",
    dependencies=[Depends(require_teacher_assessment_update)],
)
async def delete_question(
    question_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> None:
    """Delete a question from the question bank."""
    await service.delete_question(question_id, current_user)
