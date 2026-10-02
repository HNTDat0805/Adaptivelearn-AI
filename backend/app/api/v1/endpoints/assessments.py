"""API endpoints for Assessments, Attempts, Submissions, and Results."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import (
    get_assessment_service,
    get_current_user,
    require_roles,
)
from backend.app.models.auth import SystemRole, User
from backend.app.schemas.assessment import (
    AssessmentCreate,
    AssessmentListResponse,
    AssessmentQuestionAdd,
    AssessmentQuestionResponse,
    AssessmentResponse,
    AssessmentResultResponse,
    AssessmentUpdate,
    AttemptListResponse,
    AttemptResponse,
    AttemptStartResponse,
    AttemptSubmitRequest,
    StudentAssessmentListResponse,
    StudentAssessmentResponse,
)
from backend.app.services.assessment_service import AssessmentService

router = APIRouter()


# ==============================================================================
# ASSESSMENT CRUD ENDPOINTS
# ==============================================================================


@router.post(
    "",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an assessment",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def create_assessment(
    payload: AssessmentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResponse:
    """Create a new Assignment, Quiz, or Exam in DRAFT status."""
    assessment = await service.create_assessment(payload, current_user)
    return AssessmentResponse.model_validate(assessment)


@router.get(
    "",
    response_model=StudentAssessmentListResponse | AssessmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List available assessments",
)
async def list_assessments(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
    course_id: uuid.UUID | None = Query(default=None),
    class_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    """List assessments with role-based visibility filtering."""
    items, pagination = await service.list_assessments(
        current_user,
        course_id=course_id,
        class_id=class_id,
        page=page,
        page_size=page_size,
    )
    is_teacher = any(
        r.name in (SystemRole.TEACHER.value, SystemRole.ADMIN.value)
        for r in current_user.roles
    )
    if is_teacher:
        return AssessmentListResponse(
            items=[AssessmentResponse.model_validate(a) for a in items],
            pagination=pagination,
        )
    return StudentAssessmentListResponse(
        items=[StudentAssessmentResponse.model_validate(a) for a in items],
        pagination=pagination,
    )


@router.get(
    "/{assessment_id}",
    response_model=AssessmentResponse | StudentAssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get assessment details",
)
async def get_assessment(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> Any:
    """Retrieve assessment details. Students receive sanitized schema."""
    assessment = await service.get_assessment(assessment_id, current_user)
    is_educator = any(
        r.name in (SystemRole.TEACHER.value, SystemRole.ADMIN.value)
        for r in current_user.roles
    )
    if is_educator:
        return AssessmentResponse.model_validate(assessment)
    return StudentAssessmentResponse.model_validate(assessment)


@router.patch(
    "/{assessment_id}",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update assessment configuration",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def update_assessment(
    assessment_id: uuid.UUID,
    payload: AssessmentUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResponse:
    """Update assessment title, instructions, deadlines, or publication status."""
    assessment = await service.update_assessment(assessment_id, payload, current_user)
    return AssessmentResponse.model_validate(assessment)


@router.delete(
    "/{assessment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an assessment",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def delete_assessment(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> None:
    """Delete an assessment entity and attached configurations."""
    await service.delete_assessment(assessment_id, current_user)


# ==============================================================================
# ASSESSMENT QUESTION CONFIGURATION (SNAPSHOTS)
# ==============================================================================


@router.post(
    "/{assessment_id}/questions",
    response_model=AssessmentQuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Attach question snapshot to assessment",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def add_question_to_assessment(
    assessment_id: uuid.UUID,
    payload: AssessmentQuestionAdd,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentQuestionResponse:
    """Attach a question from Question Bank creating an immutable
    assessment snapshot.
    """
    aq = await service.add_question_to_assessment(assessment_id, payload, current_user)
    return AssessmentQuestionResponse.model_validate(aq)


@router.delete(
    "/{assessment_id}/questions/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove question from assessment",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def remove_question_from_assessment(
    assessment_id: uuid.UUID,
    question_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> None:
    """Remove a question link from an assessment."""
    await service.remove_question_from_assessment(
        assessment_id, question_id, current_user
    )


# ==============================================================================
# ATTEMPT & SUBMISSION ENDPOINTS
# ==============================================================================


@router.post(
    "/{assessment_id}/attempts",
    response_model=AttemptStartResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start an assessment attempt",
)
async def start_attempt(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptStartResponse:
    """Initiate a student attempt and deliver sanitized questions (answers redacted)."""
    attempt, questions = await service.start_attempt(assessment_id, current_user)
    return AttemptStartResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        student_id=attempt.student_id,
        attempt_number=attempt.attempt_number,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        questions=questions,
    )


@router.get(
    "/{assessment_id}/attempts",
    response_model=AttemptListResponse,
    status_code=status.HTTP_200_OK,
    summary="List attempts for an assessment",
)
async def list_assessment_attempts(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
    student_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AttemptListResponse:
    """List student attempts. Non-teachers only see their own attempts."""
    is_educator = any(
        r.name in (SystemRole.TEACHER.value, SystemRole.ADMIN.value)
        for r in current_user.roles
    )
    effective_student_id = student_id if is_educator else current_user.id

    items, total = await service._repo.list_attempts_by_assessment(
        assessment_id=assessment_id,
        student_id=effective_student_id,
        page=page,
        page_size=page_size,
    )
    pages = (total + page_size - 1) // page_size if total > 0 else 0
    from backend.app.schemas.course import PaginationMeta

    pagination = PaginationMeta(
        page=page, page_size=page_size, total=total, pages=pages
    )
    return AttemptListResponse(
        items=[AttemptResponse.model_validate(att) for att in items],
        pagination=pagination,
    )


# ==============================================================================
# ATTEMPT EXECUTION & RESULT ENDPOINTS
# ==============================================================================

attempts_router = APIRouter()


@attempts_router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptStartResponse,
    status_code=status.HTTP_200_OK,
    summary="Get active attempt questions",
)
async def get_attempt(
    attempt_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptStartResponse:
    """Retrieve active attempt and sanitized question list."""
    attempt, questions = await service.get_attempt(attempt_id, current_user)
    return AttemptStartResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        student_id=attempt.student_id,
        attempt_number=attempt.attempt_number,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        questions=questions,
    )


@attempts_router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AssessmentResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit attempt answers for grading",
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    payload: AttemptSubmitRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResultResponse:
    """Submit completed attempt answers and compute server-side evaluation."""
    _, result = await service.submit_attempt(attempt_id, payload, current_user)
    return AssessmentResultResponse.model_validate(result)


@attempts_router.get(
    "/attempts/{attempt_id}/result",
    response_model=AssessmentResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Get assessment result",
)
async def get_assessment_result(
    attempt_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResultResponse:
    """Retrieve final evaluation score and performance metrics."""
    result = await service.get_assessment_result(attempt_id, current_user)
    return AssessmentResultResponse.model_validate(result)
