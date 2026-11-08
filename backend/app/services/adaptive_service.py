"""Adaptive Learning application service: authorization, evidence loading, decisions."""

import time
import uuid
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import DatabaseError, ForbiddenError, NotFoundError
from backend.app.core.logging import get_logger
from backend.app.models.auth import SystemRole, User
from backend.app.repositories.adaptive_repository import AdaptiveRepository
from backend.app.schemas.adaptive import (
    AdaptiveDecision,
    AdaptiveRecommendationsResponse,
    TopicAdaptiveStatus,
)
from backend.app.services.adaptive_engine import AdaptiveEngine
from backend.app.services.adaptive_policy import AdaptivePolicy

logger = get_logger(__name__)


class AdaptiveService:
    """Orchestrates authorization, learning-evidence loading and the adaptive engine.

    Adaptive state is *computed on demand* from authoritative graded data and never
    accepted from clients or stored, so concurrent learning events cannot cause lost
    updates: every evaluation reads the latest committed evidence and is a pure,
    deterministic function of it.
    """

    def __init__(
        self,
        session: AsyncSession,
        policy: AdaptivePolicy | None = None,
    ) -> None:
        self._repo = AdaptiveRepository(session)
        self._engine = AdaptiveEngine(policy)

    # ------------------------------------------------------------------
    # Authorization
    # ------------------------------------------------------------------
    @staticmethod
    def _has_role(user: User, role: SystemRole) -> bool:
        return any(r.name == role.value for r in user.roles)

    async def _resolve_course_scope(
        self,
        requester: User,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None,
    ) -> list[uuid.UUID]:
        """Return the course IDs the requester may see for the student, or raise.

        * Learner (self): only their own data, across their active enrollments.
        * Instructor (USER): only courses they teach/own where the student is enrolled.
        * Admin: any existing student, across the student's active enrollments.
        """
        if requester.id == student_id:
            visible = await self._repo.get_enrolled_course_ids(student_id)
        elif self._has_role(requester, SystemRole.ADMIN):
            if not await self._repo.student_exists(student_id):
                raise NotFoundError(message="Student not found")
            visible = await self._repo.get_enrolled_course_ids(student_id)
        elif self._has_role(requester, SystemRole.USER):
            visible = await self._repo.get_teacher_scoped_course_ids(
                requester.id, student_id
            )
            if not visible:
                raise ForbiddenError(
                    message="You are not authorized to view this student's data",
                    code="ADAPTIVE_ACCESS_DENIED",
                )
        else:
            raise ForbiddenError(
                message="You are not authorized to view this student's data",
                code="ADAPTIVE_ACCESS_DENIED",
            )

        if course_id is None:
            return visible
        if course_id not in visible:
            raise ForbiddenError(
                message="Course is not accessible for adaptive evaluation",
                code="ADAPTIVE_COURSE_ACCESS_DENIED",
            )
        return [course_id]

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------
    async def _evaluate(
        self,
        requester: User,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None,
    ) -> AdaptiveDecision:
        started = time.perf_counter()
        logger.info(
            "adaptive.evaluation.started student_id=%s requester_id=%s",
            student_id,
            requester.id,
        )
        course_ids = await self._resolve_course_scope(requester, student_id, course_id)
        try:
            topics = await self._repo.get_topics(student_id, course_ids)
            assessments = await self._repo.get_published_assessments(course_ids)
            answers = await self._repo.get_graded_answers(student_id, course_ids)
            attempts = await self._repo.get_graded_attempts(student_id, course_ids)
        except SQLAlchemyError as exc:
            logger.error(
                "adaptive.evaluation.failed student_id=%s error_type=%s",
                student_id,
                type(exc).__name__,
            )
            raise DatabaseError(message="Adaptive evaluation data unavailable") from exc

        try:
            decision = self._engine.decide(
                student_id=student_id,
                topics=topics,
                assessments=assessments,
                answers=answers,
                attempts=attempts,
            )
        except Exception as exc:
            logger.warning(
                "adaptive.evaluation.engine_failure student_id=%s error=%s. "
                "Activating graceful fallback.",
                student_id,
                str(exc),
            )
            decision = self._build_fallback_decision(student_id, topics)

        logger.info(
            "adaptive.evaluation.completed student_id=%s topics=%d "
            "recommendations=%d remediation_plans=%d latency_ms=%.1f",
            student_id,
            len(decision.topics),
            len(decision.recommendations),
            len(decision.remediation_plans),
            (time.perf_counter() - started) * 1000,
        )
        return decision

    def _build_fallback_decision(
        self,
        student_id: uuid.UUID,
        topics: list[Any],
    ) -> AdaptiveDecision:
        """Construct safe fallback decision during evaluation failure."""
        from datetime import UTC, datetime

        from backend.app.schemas.adaptive import (
            AdaptiveDecision,
            AdaptiveLearningStatus,
            LearningRecommendation,
            MasterySummary,
            PacingLevel,
            PacingRecommendation,
            ReasonCode,
            RecommendationType,
            TargetType,
        )

        now = datetime.now(UTC)
        recommendations: list[LearningRecommendation] = []
        if topics:
            first_topic = topics[0]
            recommendations.append(
                LearningRecommendation(
                    recommendation_type=RecommendationType.LESSON,
                    target_type=TargetType.LESSON,
                    target_id=first_topic.id,
                    course_id=first_topic.course_id,
                    topic_id=first_topic.id,
                    title=first_topic.title,
                    reason=(
                        "Standard sequential lesson recommendation active "
                        "while adaptive engine recovers."
                    ),
                    reason_codes=[ReasonCode.NEXT_IN_SEQUENCE],
                    priority=1,
                    confidence=0.5,
                    suggested_difficulty=None,
                    generated_at=now,
                    context={},
                )
            )

        status = (
            AdaptiveLearningStatus.IN_PROGRESS
            if topics
            else AdaptiveLearningStatus.NO_DATA
        )

        return AdaptiveDecision(
            student_id=student_id,
            generated_at=now,
            engine_version="adaptive-fallback-v1",
            status=status,
            has_data=bool(topics),
            mastery_summary=MasterySummary(
                average_mastery=None,
                assessed_topics=0,
                total_topics=len(topics),
                weak_topic_ids=[],
                strong_topic_ids=[],
            ),
            topics=[],
            weak_topics=[],
            pacing=PacingRecommendation(
                level=PacingLevel.NORMAL,
                has_sufficient_data=False,
                confidence=0.5,
                reason="Standard curriculum pacing maintained (fallback mode).",
                reason_codes=[],
                average_time_ratio=None,
            ),
            remediation_plans=[],
            recommendations=recommendations,
            content_gaps=[],
        )

    async def get_state(
        self,
        requester: User,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> AdaptiveDecision:
        """Return the complete adaptive decision for a student."""
        return await self._evaluate(requester, student_id, course_id)

    async def evaluate_own(
        self, requester: User, course_id: uuid.UUID | None = None
    ) -> AdaptiveDecision:
        """Re-evaluate the authenticated student's adaptive state from fresh data."""
        return await self._evaluate(requester, requester.id, course_id)

    async def get_recommendations(
        self,
        requester: User,
        student_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> AdaptiveRecommendationsResponse:
        """Return recommendation-focused adaptive output for a student."""
        decision = await self._evaluate(requester, student_id, course_id)
        return AdaptiveRecommendationsResponse(
            student_id=decision.student_id,
            generated_at=decision.generated_at,
            engine_version=decision.engine_version,
            status=decision.status,
            pacing=decision.pacing,
            recommendations=decision.recommendations,
            remediation_plans=decision.remediation_plans,
        )

    async def get_topic_status(
        self,
        requester: User,
        student_id: uuid.UUID,
        topic_id: uuid.UUID,
    ) -> TopicAdaptiveStatus:
        """Return adaptive status for one topic (lesson) the requester may see."""
        decision = await self._evaluate(requester, student_id, None)
        topic = next((t for t in decision.topics if t.topic_id == topic_id), None)
        if topic is None:
            raise NotFoundError(message="Topic not found for this student")
        plan = next(
            (p for p in decision.remediation_plans if p.topic_id == topic_id), None
        )
        return TopicAdaptiveStatus(
            student_id=decision.student_id,
            generated_at=decision.generated_at,
            topic=topic,
            remediation_plan=plan,
            recommendations=[
                r for r in decision.recommendations if r.topic_id == topic_id
            ],
        )
