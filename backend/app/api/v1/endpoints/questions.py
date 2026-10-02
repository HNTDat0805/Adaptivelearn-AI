"""API endpoints for Question Bank management."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import (
    get_assessment_service,
    get_current_user,
    require_roles,
)
from backend.app.models.assessment import (
    QuestionDifficulty,
    QuestionStatus,
    QuestionType,
)
from backend.app.models.auth import SystemRole, User
from backend.app.schemas.assessment import (
    QuestionCreate,
    QuestionListResponse,
    QuestionResponse,
    QuestionUpdate,
)
from backend.app.services.assessment_service import AssessmentService

router = APIRouter()


@router.post(
    "",
    response_model=QuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create question in Question Bank",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
@router.get(
    "/course/{course_id}",
    response_model=QuestionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List questions in Course Question Bank by path",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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


@router.get(
    "/{question_id}",
    response_model=QuestionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Question Bank item details",
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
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
    dependencies=[Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN))],
)
async def delete_question(
    question_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> None:
    """Delete a question from the question bank."""
    await service.delete_question(question_id, current_user)
