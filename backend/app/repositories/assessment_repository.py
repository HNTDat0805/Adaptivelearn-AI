"""Async SQLAlchemy 2.0 repository for Assessment System domain entities."""

import uuid
from datetime import datetime
from typing import cast

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentResult,
    AssessmentStatus,
    AssessmentType,
    AttemptAnswer,
    AttemptStatus,
    Question,
    QuestionDifficulty,
    QuestionStatus,
    QuestionType,
)


class AssessmentRepository:
    """Encapsulates async persistence queries and mutations for Assessments."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ==========================================================================
    # QUESTION BANK OPERATIONS
    # ==========================================================================

    async def create_question(self, question: Question) -> Question:
        """Persist a new question and attached options in the Question Bank."""
        self._session.add(question)
        await self._session.commit()
        await self._session.refresh(question)
        return question

    async def bulk_create_questions(self, questions: list[Question]) -> list[Question]:
        """Persist multiple questions and options atomically in one commit."""
        if not questions:
            return []
        self._session.add_all(questions)
        await self._session.commit()
        ordered_ids = [q.id for q in questions]
        stmt = (
            select(Question)
            .where(Question.id.in_(ordered_ids))
            .options(selectinload(Question.options))
        )
        loaded_map = {q.id: q for q in (await self._session.scalars(stmt)).all()}
        return [loaded_map[qid] for qid in ordered_ids if qid in loaded_map]

    async def get_questions_by_ids(
        self, question_ids: list[uuid.UUID]
    ) -> list[Question]:
        """Fetch multiple questions with options in a single query."""
        if not question_ids:
            return []
        stmt = (
            select(Question)
            .where(Question.id.in_(question_ids))
            .options(selectinload(Question.options))
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_question_by_id(self, question_id: uuid.UUID) -> Question | None:
        """Retrieve question with eagerly loaded options and course context."""
        stmt = (
            select(Question)
            .where(Question.id == question_id)
            .options(
                selectinload(Question.options),
                selectinload(Question.course),
                selectinload(Question.creator),
            )
        )
        return cast(Question | None, await self._session.scalar(stmt))

    async def list_questions_by_course(
        self,
        course_id: uuid.UUID,
        *,
        difficulty: QuestionDifficulty | str | None = None,
        question_type: QuestionType | str | None = None,
        status: QuestionStatus | str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Question], int]:
        """List paginated questions for a course with optional taxonomy filters."""
        query = select(Question).where(Question.course_id == course_id)
        count_query = select(func.count(Question.id)).where(
            Question.course_id == course_id
        )

        if difficulty is not None:
            diff_val = (
                difficulty.value
                if isinstance(difficulty, QuestionDifficulty)
                else str(difficulty)
            )
            query = query.where(Question.difficulty == diff_val)
            count_query = count_query.where(Question.difficulty == diff_val)

        if question_type is not None:
            type_val = (
                question_type.value
                if isinstance(question_type, QuestionType)
                else str(question_type)
            )
            query = query.where(Question.question_type == type_val)
            count_query = count_query.where(Question.question_type == type_val)

        if status is not None:
            stat_val = (
                status.value if isinstance(status, QuestionStatus) else str(status)
            )
            query = query.where(Question.status == stat_val)
            count_query = count_query.where(Question.status == stat_val)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Question.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Question.options))
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def update_question(self, question: Question) -> Question:
        """Flush updates to a Question entity."""
        await self._session.commit()
        await self._session.refresh(question)
        return question

    async def delete_question(self, question: Question) -> None:
        """Delete a Question entity and cascade options."""
        await self._session.delete(question)
        await self._session.commit()

    # ==========================================================================
    # ASSESSMENT OPERATIONS
    # ==========================================================================

    async def create_assessment(self, assessment: Assessment) -> Assessment:
        """Persist a new Assessment configuration."""
        self._session.add(assessment)
        await self._session.commit()
        await self._session.refresh(assessment)
        return assessment

    async def get_assessment_by_id(
        self,
        assessment_id: uuid.UUID,
        *,
        include_relations: bool = True,
    ) -> Assessment | None:
        """Retrieve Assessment by ID with optional relationship loading."""
        stmt = select(Assessment).where(Assessment.id == assessment_id)
        if include_relations:
            stmt = stmt.options(
                selectinload(Assessment.assessment_questions),
                selectinload(Assessment.course),
                selectinload(Assessment.lesson),
                selectinload(Assessment.class_),
                selectinload(Assessment.creator),
            )
        return cast(Assessment | None, await self._session.scalar(stmt))

    async def list_assessments(
        self,
        *,
        course_id: uuid.UUID | None = None,
        class_id: uuid.UUID | None = None,
        status: AssessmentStatus | str | None = None,
        assessment_type: AssessmentType | str | None = None,
        managed_course_ids: set[uuid.UUID] | None = None,
        managed_class_ids: set[uuid.UUID] | None = None,
        enrolled_course_ids: set[uuid.UUID] | None = None,
        enrolled_class_ids: set[uuid.UUID] | None = None,
        apply_scope_filter: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Assessment], int]:
        """List paginated assessments with strict tenant/enrollment scoping filters."""
        query = select(Assessment)
        count_query = select(func.count(Assessment.id))

        if course_id is not None:
            query = query.where(Assessment.course_id == course_id)
            count_query = count_query.where(Assessment.course_id == course_id)

        if class_id is not None:
            # Matches specific cohort or general course assessments (class_id is null)
            clause = (Assessment.class_id == class_id) | (Assessment.class_id.is_(None))
            query = query.where(clause)
            count_query = count_query.where(clause)

        if status is not None:
            stat_val = (
                status.value if isinstance(status, AssessmentStatus) else str(status)
            )
            query = query.where(Assessment.status == stat_val)
            count_query = count_query.where(Assessment.status == stat_val)

        if assessment_type is not None:
            type_val = (
                assessment_type.value
                if isinstance(assessment_type, AssessmentType)
                else str(assessment_type)
            )
            query = query.where(Assessment.assessment_type == type_val)
            count_query = count_query.where(Assessment.assessment_type == type_val)

        if apply_scope_filter:
            scope_clauses: list[ColumnElement[bool]] = []
            if managed_course_ids:
                scope_clauses.append(Assessment.course_id.in_(managed_course_ids))
            if managed_class_ids:
                scope_clauses.append(Assessment.class_id.in_(managed_class_ids))
            student_clauses: list[ColumnElement[bool]] = []
            if enrolled_class_ids:
                student_clauses.append(Assessment.class_id.in_(enrolled_class_ids))
            if enrolled_course_ids:
                student_clauses.append(
                    and_(
                        Assessment.class_id.is_(None),
                        Assessment.course_id.in_(enrolled_course_ids),
                    )
                )
            if student_clauses:
                scope_clauses.append(
                    and_(
                        Assessment.status == AssessmentStatus.PUBLISHED.value,
                        or_(*student_clauses),
                    )
                )
            if not scope_clauses:
                return [], 0
            combined_scope = or_(*scope_clauses)
            query = query.where(combined_scope)
            count_query = count_query.where(combined_scope)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(Assessment.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(
                selectinload(Assessment.assessment_questions),
                selectinload(Assessment.course),
            )
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def update_assessment(self, assessment: Assessment) -> Assessment:
        """Flush changes to an Assessment entity."""
        await self._session.commit()
        await self._session.refresh(assessment)
        return assessment

    async def delete_assessment(self, assessment: Assessment) -> None:
        """Delete an Assessment entity."""
        await self._session.delete(assessment)
        await self._session.commit()

    # ==========================================================================
    # ASSESSMENT QUESTION (SNAPSHOT) OPERATIONS
    # ==========================================================================

    async def add_assessment_question(
        self, aq: AssessmentQuestion
    ) -> AssessmentQuestion:
        """Attach a question snapshot to an assessment."""
        self._session.add(aq)
        await self._session.commit()
        await self._session.refresh(aq)
        return aq

    async def add_questions_to_assessment_bulk(
        self, links: list[AssessmentQuestion]
    ) -> list[AssessmentQuestion]:
        """Attach multiple question snapshots to an assessment in one commit."""
        if not links:
            return []
        self._session.add_all(links)
        await self._session.commit()
        ordered_ids = [link.id for link in links]
        stmt = (
            select(AssessmentQuestion)
            .where(AssessmentQuestion.id.in_(ordered_ids))
            .order_by(AssessmentQuestion.position.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_existing_assessment_question_ids(
        self, assessment_id: uuid.UUID
    ) -> set[uuid.UUID]:
        """Return set of question IDs already attached to an assessment."""
        stmt = select(AssessmentQuestion.question_id).where(
            AssessmentQuestion.assessment_id == assessment_id
        )
        return set((await self._session.scalars(stmt)).all())

    async def get_assessment_question(
        self, assessment_id: uuid.UUID, question_id: uuid.UUID
    ) -> AssessmentQuestion | None:
        """Lookup link between assessment and question."""
        stmt = select(AssessmentQuestion).where(
            AssessmentQuestion.assessment_id == assessment_id,
            AssessmentQuestion.question_id == question_id,
        )
        return cast(AssessmentQuestion | None, await self._session.scalar(stmt))

    async def get_next_assessment_question_position(
        self, assessment_id: uuid.UUID
    ) -> int:
        """Get the next integer position for a question in an assessment."""
        stmt = select(func.max(AssessmentQuestion.position)).where(
            AssessmentQuestion.assessment_id == assessment_id
        )
        max_pos = await self._session.scalar(stmt)
        return (max_pos or 0) + 1

    async def remove_assessment_question(self, aq: AssessmentQuestion) -> None:
        """Remove a question from an assessment."""
        await self._session.delete(aq)
        await self._session.commit()

    # ==========================================================================
    # ATTEMPT & SUBMISSION OPERATIONS
    # ==========================================================================

    async def create_attempt(self, attempt: AssessmentAttempt) -> AssessmentAttempt:
        """Persist a new student assessment attempt."""
        self._session.add(attempt)
        await self._session.commit()
        await self._session.refresh(attempt)
        return attempt

    async def get_attempt_by_id(
        self,
        attempt_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> AssessmentAttempt | None:
        """Retrieve attempt with eagerly loaded assessment and result."""
        stmt = (
            select(AssessmentAttempt)
            .where(AssessmentAttempt.id == attempt_id)
            .options(
                selectinload(AssessmentAttempt.assessment).selectinload(
                    Assessment.assessment_questions
                ),
                selectinload(AssessmentAttempt.assessment).selectinload(
                    Assessment.course
                ),
                selectinload(AssessmentAttempt.assessment).selectinload(
                    Assessment.class_
                ),
                selectinload(AssessmentAttempt.student),
                selectinload(AssessmentAttempt.answers),
                selectinload(AssessmentAttempt.result),
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        return cast(AssessmentAttempt | None, await self._session.scalar(stmt))

    async def get_active_attempt(
        self,
        student_id: uuid.UUID,
        assessment_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> AssessmentAttempt | None:
        """Find an in-progress attempt for a student."""
        stmt = (
            select(AssessmentAttempt)
            .where(
                AssessmentAttempt.student_id == student_id,
                AssessmentAttempt.assessment_id == assessment_id,
                AssessmentAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
            .options(
                selectinload(AssessmentAttempt.assessment).selectinload(
                    Assessment.assessment_questions
                ),
                selectinload(AssessmentAttempt.student),
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        return cast(AssessmentAttempt | None, await self._session.scalar(stmt))

    async def count_student_attempts(
        self, student_id: uuid.UUID, assessment_id: uuid.UUID
    ) -> int:
        """Count total historical attempts for a student on an assessment."""
        stmt = select(func.count(AssessmentAttempt.id)).where(
            AssessmentAttempt.student_id == student_id,
            AssessmentAttempt.assessment_id == assessment_id,
        )
        return await self._session.scalar(stmt) or 0

    async def list_attempts_by_assessment(
        self,
        assessment_id: uuid.UUID,
        *,
        student_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AssessmentAttempt], int]:
        """List paginated attempts for an assessment, optionally filtered by student."""
        query = select(AssessmentAttempt).where(
            AssessmentAttempt.assessment_id == assessment_id
        )
        count_query = select(func.count(AssessmentAttempt.id)).where(
            AssessmentAttempt.assessment_id == assessment_id
        )

        if student_id is not None:
            query = query.where(AssessmentAttempt.student_id == student_id)
            count_query = count_query.where(AssessmentAttempt.student_id == student_id)

        total = await self._session.scalar(count_query) or 0
        query = (
            query.order_by(AssessmentAttempt.started_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(
                selectinload(AssessmentAttempt.student),
                selectinload(AssessmentAttempt.result),
            )
        )
        result = await self._session.scalars(query)
        return list(result.all()), total

    async def record_submission(
        self,
        attempt: AssessmentAttempt,
        submitted_at: datetime,
        answers: list[AttemptAnswer],
        result: AssessmentResult,
    ) -> tuple[AssessmentAttempt, AssessmentResult]:
        """Atomically persist submitted answers, evaluation result,
        and finalized attempt using a conditional status transition guard.
        """
        from backend.app.core.errors import ConflictError

        claim_stmt = (
            update(AssessmentAttempt)
            .where(
                AssessmentAttempt.id == attempt.id,
                AssessmentAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
            .values(
                status=AttemptStatus.GRADED.value,
                submitted_at=submitted_at,
            )
        )
        claim_res = await self._session.execute(claim_stmt)
        if int(claim_res.rowcount or 0) == 0:  # type: ignore[attr-defined]
            await self._session.rollback()
            raise ConflictError(
                "Attempt cannot be submitted because it has already been finalized",
                code="ATTEMPT_ALREADY_FINALIZED",
            )

        attempt.status = AttemptStatus.GRADED.value
        attempt.submitted_at = submitted_at
        self._session.add_all(answers)
        self._session.add(result)

        # Atomically finalize any active/paused monitoring session for this attempt
        from backend.app.models.monitoring import (
            MonitoringSession,
            MonitoringSessionStatus,
        )

        stop_mon_stmt = (
            update(MonitoringSession)
            .where(
                MonitoringSession.attempt_id == attempt.id,
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                ),
            )
            .values(
                status=MonitoringSessionStatus.STOPPED.value,
                stopped_at=submitted_at,
            )
        )
        await self._session.execute(stop_mon_stmt)

        await self._session.commit()
        await self._session.refresh(attempt)
        await self._session.refresh(result)
        return attempt, result

    async def list_assessment_submissions(
        self, assessment_id: uuid.UUID
    ) -> list[AssessmentAttempt]:
        """List submitted/graded attempts for an assessment with student & result."""
        stmt = (
            select(AssessmentAttempt)
            .where(
                AssessmentAttempt.assessment_id == assessment_id,
                AssessmentAttempt.status.in_(
                    [AttemptStatus.SUBMITTED.value, AttemptStatus.GRADED.value]
                ),
            )
            .options(
                selectinload(AssessmentAttempt.student),
                selectinload(AssessmentAttempt.result),
                selectinload(AssessmentAttempt.assessment),
            )
            .order_by(AssessmentAttempt.submitted_at.desc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def update_attempt(self, attempt: AssessmentAttempt) -> AssessmentAttempt:
        """Flush changes to an AssessmentAttempt entity."""
        await self._session.commit()
        await self._session.refresh(attempt)
        return attempt

    async def get_result_by_attempt_id(
        self, attempt_id: uuid.UUID
    ) -> AssessmentResult | None:
        """Retrieve evaluation result by attempt ID."""
        stmt = (
            select(AssessmentResult)
            .where(AssessmentResult.attempt_id == attempt_id)
            .options(
                selectinload(AssessmentResult.attempt),
                selectinload(AssessmentResult.student),
                selectinload(AssessmentResult.assessment).selectinload(
                    Assessment.course
                ),
                selectinload(AssessmentResult.assessment).selectinload(
                    Assessment.class_
                ),
            )
        )
        return cast(AssessmentResult | None, await self._session.scalar(stmt))

    async def list_student_attempts(
        self,
        student_id: uuid.UUID,
        limit: int = 50,
    ) -> list[AssessmentAttempt]:
        """List historical assessment attempts with results for a student."""
        stmt = (
            select(AssessmentAttempt)
            .where(AssessmentAttempt.student_id == student_id)
            .order_by(AssessmentAttempt.started_at.desc())
            .limit(limit)
            .options(
                selectinload(AssessmentAttempt.assessment).selectinload(
                    Assessment.course
                ),
                selectinload(AssessmentAttempt.result),
            )
        )
        result = await self._session.scalars(stmt)
        return list(result.all())

    async def count_student_completed_assessments(
        self,
        student_id: uuid.UUID,
    ) -> int:
        """Count all graded assessment attempts for a student across full history."""
        stmt = select(func.count(AssessmentAttempt.id)).where(
            AssessmentAttempt.student_id == student_id,
            AssessmentAttempt.status == AttemptStatus.GRADED.value,
        )
        return int(await self._session.scalar(stmt) or 0)
