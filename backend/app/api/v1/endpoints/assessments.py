"""API endpoints for Assessments, Attempts, Submissions, and Results."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import (
    get_assessment_service,
    get_current_user,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import SystemPermission, SystemRole
from backend.app.models.assessment import AssessmentType
from backend.app.models.auth import User
from backend.app.schemas.assessment import (
    AssessmentCreate,
    AssessmentListResponse,
    AssessmentQuestionAdd,
    AssessmentQuestionBulkAdd,
    AssessmentQuestionBulkAddResponse,
    AssessmentQuestionResponse,
    AssessmentResponse,
    AssessmentResultResponse,
    AssessmentSubmissionListResponse,
    AssessmentSubmissionSummaryItem,
    AssessmentUpdate,
    AttemptListResponse,
    AttemptResponse,
    AttemptReviewResponse,
    AttemptStartResponse,
    AttemptSubmitRequest,
    AttemptViolationCreate,
    AttemptViolationResponse,
    StudentAssessmentListResponse,
    StudentAssessmentResponse,
)
from backend.app.services.assessment_service import AssessmentService

router = APIRouter()

require_teacher_assessment_create = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_CREATE,)
)
require_teacher_assessment_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_UPDATE,)
)
require_teacher_assessment_grade = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_GRADE,)
)
require_student_assessment_submit = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_SUBMIT,)
)
require_assessment_read = require_permissions(SystemPermission.ASSESSMENT_READ)


# ==============================================================================
# ASSESSMENT CRUD ENDPOINTS
# ==============================================================================


@router.post(
    "",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an assessment",
    dependencies=[Depends(require_teacher_assessment_create)],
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
    dependencies=[Depends(require_assessment_read)],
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
    is_instructor = await service.is_scope_instructor(
        current_user, course_id=course_id, class_id=class_id
    )
    if is_instructor:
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
    dependencies=[Depends(require_assessment_read)],
)
async def get_assessment(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> Any:
    """Retrieve assessment details. Learners receive sanitized schema."""
    assessment = await service.get_assessment(assessment_id, current_user)
    if service.is_assessment_instructor(assessment, current_user):
        return AssessmentResponse.model_validate(assessment)
    return StudentAssessmentResponse.model_validate(assessment)


@router.patch(
    "/{assessment_id}",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update assessment configuration",
    dependencies=[Depends(require_teacher_assessment_update)],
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
    dependencies=[Depends(require_teacher_assessment_update)],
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
    dependencies=[Depends(require_teacher_assessment_update)],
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
    dependencies=[Depends(require_teacher_assessment_update)],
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
    "/{assessment_id}/questions/bulk",
    response_model=AssessmentQuestionBulkAddResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk attach questions to an assessment in one transaction",
    dependencies=[Depends(require_teacher_assessment_update)],
)
async def add_questions_to_assessment_bulk(
    assessment_id: uuid.UUID,
    payload: AssessmentQuestionBulkAdd,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentQuestionBulkAddResponse:
    """Attach multiple question snapshots atomically in one transaction."""
    created = await service.add_questions_to_assessment_bulk(
        assessment_id=assessment_id,
        items=payload.items,
        current_user=current_user,
    )
    return AssessmentQuestionBulkAddResponse(
        added_count=len(created),
        items=[AssessmentQuestionResponse.model_validate(aq) for aq in created],
    )


@router.get(
    "/{assessment_id}/submissions",
    response_model=AssessmentSubmissionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List finalized student submissions with scores for an assessment",
    dependencies=[Depends(require_teacher_assessment_grade)],
)
async def list_assessment_submissions(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentSubmissionListResponse:
    """Return every student's finalized submission summary for instructor review."""
    items = await service.list_assessment_submissions(assessment_id, current_user)
    return AssessmentSubmissionListResponse(
        items=[AssessmentSubmissionSummaryItem.model_validate(i) for i in items]
    )


@router.post(
    "/{assessment_id}/attempts",
    response_model=AttemptStartResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start an assessment attempt",
    dependencies=[Depends(require_student_assessment_submit)],
)
async def start_attempt(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptStartResponse:
    """Initiate a student attempt and deliver sanitized questions (answers redacted)."""
    attempt, questions = await service.start_attempt(assessment_id, current_user)
    assessment = attempt.assessment
    return AttemptStartResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        student_id=attempt.student_id,
        attempt_number=attempt.attempt_number,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        server_now=datetime.now(UTC),
        assessment_type=(
            AssessmentType(assessment.assessment_type)
            if assessment
            else AssessmentType.QUIZ
        ),
        assessment_title=assessment.title if assessment else None,
        require_camera=bool(assessment.require_camera) if assessment else False,
        prevent_tab_switch=(
            bool(assessment.prevent_tab_switch) if assessment else False
        ),
        max_violations=int(assessment.max_violations) if assessment else 3,
        violation_count=int(attempt.violation_count or 0),
        violation_events=list(attempt.violation_events or []),
        auto_submitted_reason=attempt.auto_submitted_reason,
        questions=questions,
    )


@router.get(
    "/{assessment_id}/attempts",
    response_model=AttemptListResponse,
    status_code=status.HTTP_200_OK,
    summary="List attempts for an assessment",
    dependencies=[Depends(require_assessment_read)],
)
async def list_assessment_attempts(
    assessment_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
    student_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AttemptListResponse:
    """List student attempts. Non-instructors only see their own attempts."""
    items, pagination = await service.list_assessment_attempts(
        assessment_id=assessment_id,
        current_user=current_user,
        student_id=student_id,
        page=page,
        page_size=page_size,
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
    dependencies=[Depends(require_assessment_read)],
)
async def get_attempt(
    attempt_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptStartResponse:
    """Retrieve active attempt and sanitized question list."""
    attempt, questions = await service.get_attempt(attempt_id, current_user)
    assessment = attempt.assessment
    return AttemptStartResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        student_id=attempt.student_id,
        attempt_number=attempt.attempt_number,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        server_now=datetime.now(UTC),
        assessment_type=(
            AssessmentType(assessment.assessment_type)
            if assessment
            else AssessmentType.QUIZ
        ),
        assessment_title=assessment.title if assessment else None,
        require_camera=bool(assessment.require_camera) if assessment else False,
        prevent_tab_switch=(
            bool(assessment.prevent_tab_switch) if assessment else False
        ),
        max_violations=int(assessment.max_violations) if assessment else 3,
        violation_count=int(attempt.violation_count or 0),
        violation_events=list(attempt.violation_events or []),
        auto_submitted_reason=attempt.auto_submitted_reason,
        questions=questions,
    )


@attempts_router.post(
    "/attempts/{attempt_id}/violations",
    response_model=AttemptViolationResponse,
    status_code=status.HTTP_200_OK,
    summary="Record exam proctoring violation and auto-submit at limit",
    dependencies=[Depends(require_student_assessment_submit)],
)
async def record_attempt_violation(
    attempt_id: uuid.UUID,
    payload: AttemptViolationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptViolationResponse:
    """Record a violation (tab switch / camera off) and auto-submit on max strikes."""
    return await service.record_attempt_violation(attempt_id, payload, current_user)


@attempts_router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AssessmentResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit attempt answers for grading",
    dependencies=[Depends(require_student_assessment_submit)],
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    payload: AttemptSubmitRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResultResponse:
    """Submit completed attempt answers and compute server-side evaluation."""
    attempt, result = await service.submit_attempt(attempt_id, payload, current_user)
    resp = AssessmentResultResponse.model_validate(result)
    resp.violation_count = int(attempt.violation_count or 0)
    resp.auto_submitted_reason = attempt.auto_submitted_reason
    return resp


@attempts_router.get(
    "/attempts/{attempt_id}/review",
    response_model=AttemptReviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Review graded attempt answers and score breakdown",
    dependencies=[Depends(require_assessment_read)],
)
async def get_attempt_review(
    attempt_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AttemptReviewResponse:
    """Retrieve every question, student's selected option(s), and correct answers."""
    review = await service.get_attempt_review(attempt_id, current_user)
    return AttemptReviewResponse.model_validate(review)


@attempts_router.get(
    "/attempts/{attempt_id}/result",
    response_model=AssessmentResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Get assessment result",
    dependencies=[Depends(require_assessment_read)],
)
async def get_assessment_result(
    attempt_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> AssessmentResultResponse:
    """Retrieve final evaluation score and performance metrics."""
    result = await service.get_assessment_result(attempt_id, current_user)
    resp = AssessmentResultResponse.model_validate(result)
    if result.attempt is not None:
        resp.violation_count = int(result.attempt.violation_count or 0)
        resp.auto_submitted_reason = result.attempt.auto_submitted_reason
    return resp
