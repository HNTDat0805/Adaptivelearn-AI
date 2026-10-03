"""Adaptive Learning HTTP endpoints (Phase 8).

Controllers are intentionally thin: authorization scoping and all adaptive logic live
in :class:`AdaptiveService`. The authenticated user is the only source of identity
for ``/me`` routes; ``student_id`` path parameters are always re-authorized.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import get_adaptive_service, get_current_user
from backend.app.models.auth import User
from backend.app.schemas.adaptive import (
    AdaptiveDecision,
    AdaptiveEvaluateRequest,
    AdaptiveRecommendationsResponse,
    TopicAdaptiveStatus,
)
from backend.app.services.adaptive_service import AdaptiveService

router = APIRouter()

CourseFilter = Annotated[
    uuid.UUID | None,
    Query(description="Restrict the evaluation to a single course"),
]


@router.get(
    "/me/state",
    response_model=AdaptiveDecision,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated student's adaptive learning state",
)
async def get_my_adaptive_state(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
    course_id: CourseFilter = None,
) -> AdaptiveDecision:
    """Mastery, difficulty, remediation, pacing and recommendations for me."""
    return await service.get_state(current_user, current_user.id, course_id)


@router.get(
    "/me/recommendations",
    response_model=AdaptiveRecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated student's learning recommendations",
)
async def get_my_recommendations(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
    course_id: CourseFilter = None,
) -> AdaptiveRecommendationsResponse:
    """Explainable, prioritized next-step recommendations for me."""
    return await service.get_recommendations(current_user, current_user.id, course_id)


@router.get(
    "/me/topics/{topic_id}",
    response_model=TopicAdaptiveStatus,
    status_code=status.HTTP_200_OK,
    summary="Get adaptive status for one of my topics",
)
async def get_my_topic_status(
    topic_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
) -> TopicAdaptiveStatus:
    """Topic (lesson) mastery, remediation plan and guidance for me."""
    return await service.get_topic_status(current_user, current_user.id, topic_id)


@router.post(
    "/me/evaluate",
    response_model=AdaptiveDecision,
    status_code=status.HTTP_200_OK,
    summary="Trigger an adaptive re-evaluation from the latest learning data",
)
async def evaluate_my_adaptive_state(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
    payload: AdaptiveEvaluateRequest | None = None,
) -> AdaptiveDecision:
    """Recompute adaptive state after new learning events.

    The body may only scope the evaluation to a course; mastery and difficulty are
    never accepted from the client (unknown fields are rejected with 422).
    """
    course_id = payload.course_id if payload is not None else None
    return await service.evaluate_own(current_user, course_id)


@router.get(
    "/students/{student_id}/state",
    response_model=AdaptiveDecision,
    status_code=status.HTTP_200_OK,
    summary="Get a student's adaptive state (self, authorized teacher, or admin)",
)
async def get_student_adaptive_state(
    student_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
    course_id: CourseFilter = None,
) -> AdaptiveDecision:
    """Adaptive state for a student the requester is authorized to view."""
    return await service.get_state(current_user, student_id, course_id)


@router.get(
    "/students/{student_id}/recommendations",
    response_model=AdaptiveRecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a student's recommendations (self, authorized teacher, or admin)",
)
async def get_student_recommendations(
    student_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
    course_id: CourseFilter = None,
) -> AdaptiveRecommendationsResponse:
    """Recommendations for a student the requester is authorized to view."""
    return await service.get_recommendations(current_user, student_id, course_id)


@router.get(
    "/students/{student_id}/topics/{topic_id}",
    response_model=TopicAdaptiveStatus,
    status_code=status.HTTP_200_OK,
    summary="Get a student's topic adaptive status (self, teacher, or admin)",
)
async def get_student_topic_status(
    student_id: uuid.UUID,
    topic_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[AdaptiveService, Depends(get_adaptive_service)],
) -> TopicAdaptiveStatus:
    """Topic adaptive status for a student the requester may view."""
    return await service.get_topic_status(current_user, student_id, topic_id)
