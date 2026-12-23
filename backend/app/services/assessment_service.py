"""Application service orchestrating Question Bank and Assessment workflows."""

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.authorization import (
    assert_class_ownership,
    assert_course_ownership,
    can_manage_assessment,
    can_manage_class,
    can_manage_course,
    is_admin,
    is_student,
    is_teacher,
)
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.core.logging import get_logger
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
    QuestionOption,
    QuestionStatus,
    QuestionType,
)
from backend.app.models.auth import User
from backend.app.models.course import Class, Course, Enrollment, EnrollmentStatus
from backend.app.models.monitoring import MonitoringSession, MonitoringSessionStatus
from backend.app.models.teacher import AlertSeverity, AlertType
from backend.app.repositories.assessment_repository import AssessmentRepository
from backend.app.repositories.course_repository import CourseRepository
from backend.app.repositories.teacher_repository import TeacherRepository
from backend.app.schemas.assessment import (
    AssessmentCreate,
    AssessmentQuestionAdd,
    AssessmentResultResponse,
    AssessmentUpdate,
    AttemptSubmitRequest,
    AttemptViolationCreate,
    AttemptViolationResponse,
    QuestionBulkItemCreate,
    QuestionCreate,
    QuestionOptionCreate,
    QuestionUpdate,
    StudentQuestionOptionResponse,
    StudentQuestionResponse,
)
from backend.app.schemas.course import PaginationMeta
from backend.app.services.exam_proctor_relay import exam_proctor_relay
from backend.app.services.grading_service import GradingService
from backend.app.services.teacher_realtime import teacher_realtime_manager

logger = get_logger(__name__)


class AssessmentService:
    """Service orchestrating assessment creation, question bank,
    attempts, and grading.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = AssessmentRepository(session)
        self._course_repo = CourseRepository(session)

    @staticmethod
    def _to_utc(dt: datetime | None) -> datetime | None:
        """Ensure datetime object is timezone-aware in UTC."""
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    # ==========================================================================
    # AUTHORIZATION HELPERS
    # ==========================================================================

    def _is_admin(self, user: User) -> bool:
        """Check if user has system administrator privileges."""
        return is_admin(user)

    def is_assessment_instructor(self, assessment: Assessment, user: User) -> bool:
        """Check if user is admin, creator, course creator, or class teacher."""
        return can_manage_assessment(user, assessment)

    async def is_scope_instructor(
        self,
        user: User,
        *,
        course_id: uuid.UUID | None = None,
        class_id: uuid.UUID | None = None,
    ) -> bool:
        """Check if user is admin or owns/teaches the target course or class scope."""
        if is_admin(user):
            return True
        if class_id is not None:
            class_ = await self._course_repo.get_class_by_id(class_id)
            if can_manage_class(user, class_):
                return True
        if course_id is not None:
            course = await self._course_repo.get_course_by_id(course_id)
            if can_manage_course(user, course):
                return True
        return False

    def _check_course_ownership(self, course: Course, user: User) -> None:
        """Assert that user is course owner or system admin."""
        assert_course_ownership(
            course,
            user,
            message="You do not have permission to manage course assessments",
        )

    def _check_class_ownership(self, class_: Class, user: User) -> None:
        """Assert that user is assigned teacher of class, course creator, or admin."""
        assert_class_ownership(
            class_,
            user,
            message="You do not have permission to manage this class assessment",
        )

    # ==========================================================================
    # QUESTION BANK USE-CASES
    # ==========================================================================

    def _validate_question_options(
        self, question_type: QuestionType, options: list[QuestionOptionCreate]
    ) -> None:
        """Verify logical correctness requirements per question type."""
        if len(options) < 2:
            raise ValidationError("A question must have at least 2 option choices.")

        correct_count = sum(1 for opt in options if opt.is_correct)

        if question_type == QuestionType.SINGLE_CHOICE:
            if correct_count != 1:
                raise ValidationError(
                    "Single choice questions must have exactly 1 correct answer option."
                )

        elif question_type == QuestionType.TRUE_FALSE:
            if len(options) != 2:
                raise ValidationError(
                    "True/False questions must contain exactly 2 options."
                )
            if correct_count != 1:
                raise ValidationError(
                    "True/False questions must have exactly 1 correct answer option."
                )

        elif question_type == QuestionType.MULTIPLE_CHOICE:
            if correct_count < 1:
                raise ValidationError(
                    "Multiple choice questions must have at least 1 correct option."
                )

    async def create_question(self, payload: QuestionCreate, creator: User) -> Question:
        """Create a new Question Bank item with answer options."""
        course = await self._course_repo.get_course_by_id(payload.course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {payload.course_id} not found")

        self._check_course_ownership(course, creator)
        self._validate_question_options(payload.question_type, payload.options)

        question = Question(
            course_id=payload.course_id,
            creator_id=creator.id,
            question_text=payload.question_text,
            question_type=payload.question_type.value,
            difficulty=payload.difficulty.value,
            explanation=payload.explanation,
            points=payload.points,
            status=QuestionStatus.ACTIVE.value,
        )

        for opt in payload.options:
            question.options.append(
                QuestionOption(
                    option_text=opt.option_text,
                    position=opt.position,
                    is_correct=opt.is_correct,
                )
            )

        created = await self._repo.create_question(question)
        logger.info(
            "Question created: id=%s course_id=%s type=%s by user=%s",
            created.id,
            created.course_id,
            created.question_type,
            creator.id,
        )
        return created

    async def verify_course_question_ownership(
        self, course_id: uuid.UUID, current_user: User
    ) -> Course:
        """Verify course exists and caller is course owner or system admin."""
        course = await self._course_repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")
        self._check_course_ownership(course, current_user)
        return course

    async def bulk_create_questions(
        self,
        course_id: uuid.UUID,
        items: list[QuestionBulkItemCreate],
        creator: User,
    ) -> list[Question]:
        """Bulk-create reviewed Question Bank items in a single DB transaction."""
        await self.verify_course_question_ownership(course_id, creator)
        questions_to_create: list[Question] = []
        for item in items:
            self._validate_question_options(item.question_type, item.options)
            question = Question(
                course_id=course_id,
                creator_id=creator.id,
                question_text=item.question_text,
                question_type=item.question_type.value,
                difficulty=item.difficulty.value,
                explanation=item.explanation,
                points=item.points,
                status=QuestionStatus.ACTIVE.value,
            )
            for opt in item.options:
                question.options.append(
                    QuestionOption(
                        option_text=opt.option_text,
                        position=opt.position,
                        is_correct=opt.is_correct,
                    )
                )
            questions_to_create.append(question)
        created_items = await self._repo.bulk_create_questions(questions_to_create)
        logger.info(
            "Bulk imported %d questions into course=%s by user=%s",
            len(created_items),
            course_id,
            creator.id,
        )
        return created_items

    async def get_question(
        self, question_id: uuid.UUID, current_user: User
    ) -> Question:
        """Retrieve question bank item verifying teacher/admin ownership."""
        question = await self._repo.get_question_by_id(question_id)
        if question is None:
            raise NotFoundError(f"Question with ID {question_id} not found")

        self._check_course_ownership(question.course, current_user)
        return question

    async def list_questions(
        self,
        course_id: uuid.UUID,
        current_user: User,
        *,
        difficulty: QuestionDifficulty | None = None,
        question_type: QuestionType | None = None,
        status: QuestionStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Question], PaginationMeta]:
        """List questions in a course Question Bank."""
        course = await self._course_repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        self._check_course_ownership(course, current_user)

        items, total = await self._repo.list_questions_by_course(
            course_id=course_id,
            difficulty=difficulty,
            question_type=question_type,
            status=status,
            page=page,
            page_size=page_size,
        )
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def update_question(
        self,
        question_id: uuid.UUID,
        payload: QuestionUpdate,
        current_user: User,
    ) -> Question:
        """Update question metadata attributes."""
        question = await self._repo.get_question_by_id(question_id)
        if question is None:
            raise NotFoundError(f"Question with ID {question_id} not found")

        self._check_course_ownership(question.course, current_user)

        if payload.question_text is not None:
            question.question_text = payload.question_text
        if payload.question_type is not None:
            question.question_type = payload.question_type.value
        if payload.difficulty is not None:
            question.difficulty = payload.difficulty.value
        if payload.explanation is not None:
            question.explanation = payload.explanation
        if payload.points is not None:
            question.points = payload.points
        if payload.status is not None:
            question.status = payload.status.value

        return await self._repo.update_question(question)

    async def delete_question(self, question_id: uuid.UUID, current_user: User) -> None:
        """Delete question from bank."""
        question = await self._repo.get_question_by_id(question_id)
        if question is None:
            raise NotFoundError(f"Question with ID {question_id} not found")

        self._check_course_ownership(question.course, current_user)
        await self._repo.delete_question(question)
        logger.info("Question deleted: id=%s by user=%s", question_id, current_user.id)

    # ==========================================================================
    # ASSESSMENT DOMAIN USE-CASES
    # ==========================================================================

    async def create_assessment(
        self, payload: AssessmentCreate, creator: User
    ) -> Assessment:
        """Create a new Assessment (Assignment, Quiz, or Exam) in DRAFT state."""
        course = await self._course_repo.get_course_by_id(payload.course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {payload.course_id} not found")

        self._check_course_ownership(course, creator)

        if payload.lesson_id is not None:
            lesson = await self._course_repo.get_lesson_by_id(payload.lesson_id)
            if lesson is None or lesson.course_id != payload.course_id:
                raise ValidationError(
                    "Specified lesson does not belong to this course."
                )

        if payload.class_id is not None:
            class_ = await self._course_repo.get_class_by_id(payload.class_id)
            if class_ is None or class_.course_id != payload.course_id:
                raise ValidationError("Specified class does not belong to this course.")

        st = self._to_utc(payload.start_time)
        et = self._to_utc(payload.end_time)
        if st and et and st >= et:
            raise ValidationError(
                "Assessment start_time must be strictly before end_time."
            )

        is_exam_default = payload.assessment_type == AssessmentType.EXAM
        require_camera = (
            payload.require_camera
            if payload.require_camera is not None
            else is_exam_default
        )
        prevent_tab_switch = (
            payload.prevent_tab_switch
            if payload.prevent_tab_switch is not None
            else is_exam_default
        )

        assessment = Assessment(
            course_id=payload.course_id,
            lesson_id=payload.lesson_id,
            class_id=payload.class_id,
            creator_id=creator.id,
            title=payload.title,
            description=payload.description,
            assessment_type=payload.assessment_type.value,
            status=AssessmentStatus.DRAFT.value,
            time_limit_minutes=payload.time_limit_minutes,
            max_attempts=payload.max_attempts,
            passing_score_percentage=payload.passing_score_percentage,
            start_time=payload.start_time,
            end_time=payload.end_time,
            require_camera=require_camera,
            prevent_tab_switch=prevent_tab_switch,
            max_violations=payload.max_violations,
        )
        created = await self._repo.create_assessment(assessment)
        logger.info(
            "Assessment created: id=%s course_id=%s type=%s by user=%s",
            created.id,
            created.course_id,
            created.assessment_type,
            creator.id,
        )
        return created

    async def get_assessment(
        self, assessment_id: uuid.UUID, current_user: User
    ) -> Assessment:
        """Retrieve assessment applying publication and enrollment visibility rules."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        is_instructor = self.is_assessment_instructor(assessment, current_user)

        if not is_instructor:
            # Student access checks:
            if assessment.status != AssessmentStatus.PUBLISHED.value:
                raise NotFoundError(f"Assessment with ID {assessment_id} not found")

            # Check student enrollment
            if assessment.class_id:
                enrollment = await self._course_repo.get_enrollment(
                    student_id=current_user.id, class_id=assessment.class_id
                )
                if not enrollment or enrollment.status != EnrollmentStatus.ACTIVE.value:
                    raise ForbiddenError(
                        "You must be enrolled in this class to access this assessment",
                        code="NOT_ENROLLED",
                    )
            else:
                enrolled = await self._course_repo.is_student_enrolled_in_course(
                    student_id=current_user.id, course_id=assessment.course_id
                )
                if not enrolled:
                    raise ForbiddenError(
                        "You must be enrolled in this course to access this assessment",
                        code="NOT_ENROLLED",
                    )

        return assessment

    async def list_assessments(
        self,
        current_user: User,
        *,
        course_id: uuid.UUID | None = None,
        class_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Assessment], PaginationMeta]:
        """List assessments with strict resource-ownership & enrollment visibility."""
        effective_course_id = course_id
        if class_id is not None:
            target_class = await self._course_repo.get_class_by_id(
                class_id, include_relations=True
            )
            if target_class is None:
                raise NotFoundError(f"Class with ID {class_id} not found")
            if course_id is not None and target_class.course_id != course_id:
                empty_meta = PaginationMeta(
                    page=page, page_size=page_size, total=0, pages=0
                )
                return [], empty_meta
            # CRITICAL: constrain class_id IS NULL lookup to the class's own course
            effective_course_id = target_class.course_id

        is_admin_user = is_admin(current_user)
        is_instructor = await self.is_scope_instructor(
            current_user, course_id=effective_course_id, class_id=class_id
        )

        # Specific course/class scope requested by a non-admin, non-instructor caller:
        # require active enrollment (matching get_assessment IDOR rules).
        status_filter = None
        if not is_admin_user and not is_instructor:
            if class_id is not None:
                enrollment = await self._course_repo.get_enrollment(
                    student_id=current_user.id, class_id=class_id
                )
                if not enrollment or enrollment.status != EnrollmentStatus.ACTIVE.value:
                    raise ForbiddenError(
                        "You must be enrolled in this class to list its assessments",
                        code="NOT_ENROLLED",
                    )
                status_filter = AssessmentStatus.PUBLISHED.value
            elif effective_course_id is not None:
                enrolled = await self._course_repo.is_student_enrolled_in_course(
                    student_id=current_user.id, course_id=effective_course_id
                )
                if not enrolled:
                    raise ForbiddenError(
                        "You must be enrolled in this course to list its assessments",
                        code="NOT_ENROLLED",
                    )
                status_filter = AssessmentStatus.PUBLISHED.value

        # Unscoped list (course_id=None, class_id=None): restrict non-admins to
        # strictly their managed courses/classes and/or actively enrolled cohorts.
        apply_scope_filter = False
        managed_course_ids: set[uuid.UUID] | None = None
        managed_class_ids: set[uuid.UUID] | None = None
        enrolled_course_ids: set[uuid.UUID] | None = None
        enrolled_class_ids: set[uuid.UUID] | None = None

        if not is_admin_user and effective_course_id is None and class_id is None:
            apply_scope_filter = True
            managed_course_ids = set()
            managed_class_ids = set()
            enrolled_course_ids = set()
            enrolled_class_ids = set()

            if is_teacher(current_user):
                owned_courses = await self._session.scalars(
                    select(Course.id).where(Course.creator_id == current_user.id)
                )
                managed_course_ids.update(owned_courses.all())
                taught_classes = await self._session.scalars(
                    select(Class.id).where(Class.teacher_id == current_user.id)
                )
                managed_class_ids.update(taught_classes.all())

            if is_student(current_user) or is_teacher(current_user):
                if is_student(current_user):
                    enroll_rows = await self._session.execute(
                        select(Enrollment.class_id, Class.course_id)
                        .join(Class, Class.id == Enrollment.class_id)
                        .where(
                            Enrollment.student_id == current_user.id,
                            Enrollment.status == EnrollmentStatus.ACTIVE.value,
                        )
                    )
                    for e_class_id, e_course_id in enroll_rows.all():
                        enrolled_class_ids.add(e_class_id)
                        enrolled_course_ids.add(e_course_id)

        items, total = await self._repo.list_assessments(
            course_id=effective_course_id,
            class_id=class_id,
            status=status_filter,
            managed_course_ids=managed_course_ids,
            managed_class_ids=managed_class_ids,
            enrolled_course_ids=enrolled_course_ids,
            enrolled_class_ids=enrolled_class_ids,
            apply_scope_filter=apply_scope_filter,
            page=page,
            page_size=page_size,
        )
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def update_assessment(
        self,
        assessment_id: uuid.UUID,
        payload: AssessmentUpdate,
        current_user: User,
    ) -> Assessment:
        """Update assessment attributes and manage state machine transitions."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        self._check_course_ownership(assessment.course, current_user)

        # Transition validation
        if payload.status is not None:
            target_status = payload.status
            if (
                target_status == AssessmentStatus.PUBLISHED
                and not assessment.assessment_questions
            ):
                raise ValidationError(
                    "Cannot publish an assessment with zero configured questions."
                )
            assessment.status = target_status.value

        if payload.title is not None:
            assessment.title = payload.title
        if payload.description is not None:
            assessment.description = payload.description
        if payload.time_limit_minutes is not None:
            assessment.time_limit_minutes = payload.time_limit_minutes
        if payload.max_attempts is not None:
            assessment.max_attempts = payload.max_attempts
        if payload.passing_score_percentage is not None:
            assessment.passing_score_percentage = payload.passing_score_percentage
        if payload.start_time is not None:
            assessment.start_time = payload.start_time
        if payload.end_time is not None:
            assessment.end_time = payload.end_time
        if payload.require_camera is not None:
            assessment.require_camera = payload.require_camera
        if payload.prevent_tab_switch is not None:
            assessment.prevent_tab_switch = payload.prevent_tab_switch
        if payload.max_violations is not None:
            assessment.max_violations = payload.max_violations

        return await self._repo.update_assessment(assessment)

    async def delete_assessment(
        self, assessment_id: uuid.UUID, current_user: User
    ) -> None:
        """Delete an assessment entity and attached configurations."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        self._check_course_ownership(assessment.course, current_user)
        await self._repo.delete_assessment(assessment)
        logger.info(
            "Assessment deleted: id=%s by user=%s", assessment_id, current_user.id
        )

    # ==========================================================================
    # ASSESSMENT QUESTION CONFIGURATION & SNAPSHOT USE-CASES
    # ==========================================================================

    async def add_question_to_assessment(
        self,
        assessment_id: uuid.UUID,
        payload: AssessmentQuestionAdd,
        current_user: User,
    ) -> AssessmentQuestion:
        """Attach a question snapshot to an assessment."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        self._check_course_ownership(assessment.course, current_user)

        if assessment.status in (
            AssessmentStatus.CLOSED.value,
            AssessmentStatus.ARCHIVED.value,
        ):
            raise ValidationError(
                "Cannot modify questions on closed or archived assessments."
            )

        # Ensure question exists and belongs to the same course
        question = await self._repo.get_question_by_id(payload.question_id)
        if question is None:
            raise NotFoundError(f"Question with ID {payload.question_id} not found")

        if question.course_id != assessment.course_id:
            raise ValidationError("Question does not belong to the same course.")

        # Check for duplicates
        existing = await self._repo.get_assessment_question(
            assessment_id, payload.question_id
        )
        if existing:
            raise ConflictError(
                "Question is already attached to this assessment",
                code="DUPLICATE_ASSESSMENT_QUESTION",
            )

        # Snapshot question options and text
        options_snapshot: list[dict[str, Any]] = [
            {
                "id": str(opt.id),
                "option_text": opt.option_text,
                "position": opt.position,
                "is_correct": opt.is_correct,
            }
            for opt in question.options
        ]

        position = (
            payload.position
            if payload.position is not None
            else await self._repo.get_next_assessment_question_position(assessment_id)
        )
        points = payload.points if payload.points is not None else question.points

        aq = AssessmentQuestion(
            assessment_id=assessment_id,
            question_id=payload.question_id,
            position=position,
            points=points,
            question_type_snapshot=question.question_type,
            question_text_snapshot=question.question_text,
            options_snapshot=options_snapshot,
        )
        created = await self._repo.add_assessment_question(aq)
        logger.info(
            "Question attached: assessment_id=%s question_id=%s position=%d",
            assessment_id,
            payload.question_id,
            position,
        )
        return created

    async def add_questions_to_assessment_bulk(
        self,
        assessment_id: uuid.UUID,
        items: list[AssessmentQuestionAdd],
        current_user: User,
    ) -> list[AssessmentQuestion]:
        """Attach multiple questions to an assessment atomically in one transaction."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        self._check_course_ownership(assessment.course, current_user)
        if not items:
            return []

        requested_ids = [item.question_id for item in items]
        if len(requested_ids) != len(set(requested_ids)):
            raise ConflictError(
                "Duplicate question IDs in bulk attachment payload",
                code="QUESTION_ALREADY_IN_ASSESSMENT",
            )

        existing_ids = await self._repo.get_existing_assessment_question_ids(
            assessment_id
        )
        overlap = existing_ids.intersection(requested_ids)
        if overlap:
            raise ConflictError(
                "One or more questions are already attached to this assessment",
                code="QUESTION_ALREADY_IN_ASSESSMENT",
            )

        fetched_questions = await self._repo.get_questions_by_ids(requested_ids)
        question_map = {q.id: q for q in fetched_questions}
        next_position = await self._repo.get_next_assessment_question_position(
            assessment_id
        )

        links: list[AssessmentQuestion] = []
        for idx, item in enumerate(items):
            question = question_map.get(item.question_id)
            if question is None:
                raise NotFoundError(f"Question with ID {item.question_id} not found")
            if question.course_id != assessment.course_id:
                raise ValidationError(
                    "Question must belong to the same course as the assessment."
                )
            options_snapshot = [
                {
                    "id": str(opt.id),
                    "option_text": opt.option_text,
                    "position": opt.position,
                    "is_correct": opt.is_correct,
                }
                for opt in question.options
            ]
            pos = item.position if item.position is not None else next_position + idx
            pts = item.points if item.points is not None else question.points
            links.append(
                AssessmentQuestion(
                    assessment_id=assessment_id,
                    question_id=item.question_id,
                    position=pos,
                    points=pts,
                    question_type_snapshot=question.question_type,
                    question_text_snapshot=question.question_text,
                    options_snapshot=options_snapshot,
                )
            )

        created = await self._repo.add_questions_to_assessment_bulk(links)
        logger.info(
            "Bulk attached %d questions to assessment_id=%s",
            len(created),
            assessment_id,
        )
        return created

    async def remove_question_from_assessment(
        self,
        assessment_id: uuid.UUID,
        question_id: uuid.UUID,
        current_user: User,
    ) -> None:
        """Remove a question from an assessment."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        self._check_course_ownership(assessment.course, current_user)

        aq = await self._repo.get_assessment_question(assessment_id, question_id)
        if aq is None:
            raise NotFoundError("Question is not linked to this assessment")

        await self._repo.remove_assessment_question(aq)

    # ==========================================================================
    # ATTEMPT & SUBMISSION USE-CASES
    # ==========================================================================

    def _sanitize_questions_for_student(
        self, assessment_questions: list[AssessmentQuestion]
    ) -> list[StudentQuestionResponse]:
        """Strip correct answers and teacher explanations for student delivery."""
        student_questions: list[StudentQuestionResponse] = []
        for aq in assessment_questions:
            student_options: list[StudentQuestionOptionResponse] = []
            for opt in aq.options_snapshot:
                student_options.append(
                    StudentQuestionOptionResponse(
                        id=uuid.UUID(str(opt["id"])),
                        option_text=str(opt["option_text"]),
                        position=int(str(opt["position"])),
                    )
                )

            student_questions.append(
                StudentQuestionResponse(
                    id=aq.question_id,
                    question_text=aq.question_text_snapshot,
                    question_type=QuestionType(aq.question_type_snapshot),
                    points=aq.points,
                    options=student_options,
                )
            )
        return student_questions

    async def start_attempt(
        self, assessment_id: uuid.UUID, student: User
    ) -> tuple[AssessmentAttempt, list[StudentQuestionResponse]]:
        """Start a new student attempt with strict availability validation."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")

        # 1. State check
        if assessment.status != AssessmentStatus.PUBLISHED.value:
            raise ForbiddenError(
                "Assessment is not published",
                code="ASSESSMENT_NOT_PUBLISHED",
            )

        # 2. Enrollment check
        if assessment.class_id:
            enrollment = await self._course_repo.get_enrollment(
                student_id=student.id, class_id=assessment.class_id
            )
            if not enrollment or enrollment.status != EnrollmentStatus.ACTIVE.value:
                raise ForbiddenError(
                    "You must be enrolled in this class to attempt this assessment",
                    code="NOT_ENROLLED",
                )
        else:
            enrolled = await self._course_repo.is_student_enrolled_in_course(
                student_id=student.id, course_id=assessment.course_id
            )
            if not enrolled:
                raise ForbiddenError(
                    "You must be enrolled in this course to attempt this assessment",
                    code="NOT_ENROLLED",
                )

        now = datetime.now(UTC)

        # 3. Availability window check
        st = self._to_utc(assessment.start_time)
        et = self._to_utc(assessment.end_time)
        if st and now < st:
            raise ForbiddenError(
                "Assessment is not yet available.",
                code="ASSESSMENT_NOT_STARTED",
            )
        if et and now > et:
            raise ForbiddenError(
                "Assessment deadline has already passed.",
                code="ASSESSMENT_CLOSED",
            )

        # 4. Check active in-progress attempt (locked row when supported by dialect)
        active = await self._repo.get_active_attempt(
            student.id, assessment_id, for_update=True
        )
        if active:
            act_exp = self._to_utc(active.expires_at)
            if act_exp and now > act_exp:
                active.status = AttemptStatus.EXPIRED.value
                await self._repo.update_attempt(active)
            else:
                raise ConflictError(
                    "An active attempt is already in progress for this assessment",
                    code="ACTIVE_ATTEMPT_EXISTS",
                )

        # 5. Check attempt limit
        attempts_count = await self._repo.count_student_attempts(
            student.id, assessment_id
        )
        if attempts_count >= assessment.max_attempts:
            raise ConflictError(
                f"Maximum attempts ({assessment.max_attempts}) reached",
                code="MAX_ATTEMPTS_EXCEEDED",
            )

        attempt_number = attempts_count + 1

        # 6. Calculate expiration
        expires_at = None
        assessment_end_utc = self._to_utc(assessment.end_time)
        if assessment.time_limit_minutes:
            duration_limit = now + timedelta(minutes=assessment.time_limit_minutes)
            expires_at = (
                min(duration_limit, assessment_end_utc)
                if assessment_end_utc
                else duration_limit
            )
        elif assessment_end_utc:
            expires_at = assessment_end_utc

        attempt = AssessmentAttempt(
            assessment_id=assessment_id,
            student_id=student.id,
            attempt_number=attempt_number,
            status=AttemptStatus.IN_PROGRESS.value,
            started_at=now,
            expires_at=expires_at,
        )
        created = await self._repo.create_attempt(attempt)
        loaded = await self._repo.get_attempt_by_id(created.id)
        if loaded is not None:
            created = loaded
        sanitized_questions = self._sanitize_questions_for_student(
            assessment.assessment_questions
        )
        logger.info(
            "Attempt started: id=%s assessment_id=%s student_id=%s attempt_number=%d",
            created.id,
            assessment_id,
            student.id,
            attempt_number,
        )
        return created, sanitized_questions

    async def get_attempt(
        self, attempt_id: uuid.UUID, current_user: User
    ) -> tuple[AssessmentAttempt, list[StudentQuestionResponse]]:
        """Retrieve attempt details verifying student ownership or teacher role."""
        attempt = await self._repo.get_attempt_by_id(attempt_id)
        if attempt is None:
            raise NotFoundError(f"Attempt with ID {attempt_id} not found")

        is_student_owner = attempt.student_id == current_user.id
        is_instructor = (
            attempt.assessment is not None
            and self.is_assessment_instructor(attempt.assessment, current_user)
        )

        if (
            not is_student_owner
            and not is_instructor
            and not self._is_admin(current_user)
        ):
            raise ForbiddenError(
                "You do not have permission to access this assessment attempt",
                code="ATTEMPT_ACCESS_DENIED",
            )

        # Check expiry
        now = datetime.now(UTC)
        att_exp = self._to_utc(attempt.expires_at)
        if (
            attempt.status == AttemptStatus.IN_PROGRESS.value
            and att_exp
            and now > att_exp
        ):
            attempt.status = AttemptStatus.EXPIRED.value
            await self._repo.update_attempt(attempt)

        sanitized_questions = self._sanitize_questions_for_student(
            attempt.assessment.assessment_questions
        )
        return attempt, sanitized_questions

    async def submit_attempt(
        self,
        attempt_id: uuid.UUID,
        payload: AttemptSubmitRequest,
        student: User,
    ) -> tuple[AssessmentAttempt, AssessmentResult]:
        """Evaluate and finalize submitted assessment answers in one transaction."""
        attempt = await self._repo.get_attempt_by_id(attempt_id, for_update=True)
        if attempt is None:
            raise NotFoundError(f"Attempt with ID {attempt_id} not found")

        if attempt.student_id != student.id:
            raise ForbiddenError(
                "You do not have permission to submit this attempt",
                code="ATTEMPT_ACCESS_DENIED",
            )

        if attempt.status != AttemptStatus.IN_PROGRESS.value:
            raise ConflictError(
                f"Attempt cannot be submitted because it is currently {attempt.status}",
                code="ATTEMPT_ALREADY_FINALIZED",
            )

        now = datetime.now(UTC)

        # Validate time expiration
        att_exp = self._to_utc(attempt.expires_at)
        if att_exp and now > att_exp:
            attempt.status = AttemptStatus.EXPIRED.value
            await self._repo.update_attempt(attempt)
            raise ValidationError(
                "Attempt time limit or deadline has expired and cannot be submitted."
            )

        assessment = attempt.assessment
        assessment_questions = assessment.assessment_questions
        aq_map = {aq.question_id: aq for aq in assessment_questions}

        # Validate that all submitted question IDs belong to this assessment
        for ans in payload.answers:
            if ans.question_id not in aq_map:
                raise ValidationError(
                    f"Question ID {ans.question_id} does not belong to this assessment."
                )

        # Format submitted options for grading
        submitted_answers_map: dict[uuid.UUID, list[str]] = {
            ans.question_id: [str(opt_id) for opt_id in ans.selected_option_ids]
            for ans in payload.answers
        }

        # Run pure grading domain service
        summary = GradingService.grade_assessment(
            assessment_questions=assessment_questions,
            submitted_answers=submitted_answers_map,
            passing_score_percentage=assessment.passing_score_percentage,
        )

        # Assemble AttemptAnswer records
        answer_entities: list[AttemptAnswer] = []
        for q_res in summary.question_results:
            answer_entities.append(
                AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=q_res.question_id,
                    selected_option_ids=q_res.selected_option_ids,
                    is_correct=q_res.is_correct,
                    score_awarded=q_res.score_awarded,
                )
            )

        # Assemble AssessmentResult record
        result_entity = AssessmentResult(
            attempt_id=attempt.id,
            assessment_id=assessment.id,
            student_id=student.id,
            total_score=summary.total_score,
            max_score=summary.max_score,
            percentage=summary.percentage,
            passed=summary.passed,
            correct_count=summary.correct_count,
            incorrect_count=summary.incorrect_count,
            graded_at=now,
        )

        if payload.auto_submitted_reason:
            attempt.auto_submitted_reason = payload.auto_submitted_reason

        finalized_attempt, saved_result = await self._repo.record_submission(
            attempt=attempt,
            submitted_at=now,
            answers=answer_entities,
            result=result_entity,
        )
        logger.info(
            "Attempt evaluated: id=%s score=%.2f/%.2f (%.1f%%) passed=%s",
            attempt.id,
            saved_result.total_score,
            saved_result.max_score,
            saved_result.percentage,
            saved_result.passed,
        )
        return finalized_attempt, saved_result

    async def _resolve_assessment_class_ids(
        self,
        assessment: Assessment,
        student_id: uuid.UUID,
    ) -> list[uuid.UUID]:
        if assessment.class_id is not None:
            return [assessment.class_id]
        enrolled_stmt = (
            select(Enrollment.class_id)
            .join(Class, Enrollment.class_id == Class.id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
                Class.course_id == assessment.course_id,
            )
        )
        return list((await self._repo._session.scalars(enrolled_stmt)).all())

    async def record_attempt_violation(
        self,
        attempt_id: uuid.UUID,
        payload: AttemptViolationCreate,
        student: User,
    ) -> AttemptViolationResponse:
        """Record an exam proctoring violation and auto-submit on max strikes."""
        attempt = await self._repo.get_attempt_by_id(attempt_id, for_update=True)
        if attempt is None:
            raise NotFoundError(f"Attempt with ID {attempt_id} not found")

        if attempt.student_id != student.id:
            raise ForbiddenError(
                "You do not have permission to modify this attempt",
                code="ATTEMPT_ACCESS_DENIED",
            )

        if attempt.status != AttemptStatus.IN_PROGRESS.value:
            raise ConflictError(
                f"Attempt cannot record violations in status {attempt.status}",
                code="ATTEMPT_ALREADY_FINALIZED",
            )

        now = datetime.now(UTC)
        assessment = attempt.assessment
        max_violations = max(1, int(assessment.max_violations or 3))
        new_count = int(attempt.violation_count or 0) + 1
        events = list(attempt.violation_events or [])
        event_entry: dict[str, Any] = {
            "violation_number": new_count,
            "violation_type": payload.violation_type,
            "detail": payload.detail or payload.violation_type,
            "occurred_at": now.isoformat(),
        }
        events.append(event_entry)

        attempt.violation_count = new_count
        attempt.violation_events = events
        limit_reached = new_count >= max_violations
        auto_submitted = False
        result_response: AssessmentResultResponse | None = None

        target_class_ids = await self._resolve_assessment_class_ids(
            assessment, student.id
        )
        student_name = student.full_name or student.email or "Sinh viên"
        teacher_repo = TeacherRepository(self._repo._session)

        active_mon_sessions = list(
            (
                await self._repo._session.scalars(
                    select(MonitoringSession).where(
                        MonitoringSession.attempt_id == attempt.id,
                        MonitoringSession.status.in_(
                            [
                                MonitoringSessionStatus.ACTIVE.value,
                                MonitoringSessionStatus.PAUSED.value,
                            ]
                        ),
                    )
                )
            ).all()
        )
        primary_session_id = (
            str(active_mon_sessions[0].id) if active_mon_sessions else None
        )

        if limit_reached:
            auto_reason = f"MAX_VIOLATIONS_EXCEEDED:{payload.violation_type}"
            attempt.auto_submitted_reason = auto_reason

            assessment_questions = assessment.assessment_questions
            aq_map = {aq.question_id: aq for aq in assessment_questions}
            submitted_answers_map: dict[uuid.UUID, list[str]] = {
                ans.question_id: [str(opt_id) for opt_id in ans.selected_option_ids]
                for ans in payload.answers
                if ans.question_id in aq_map
            }
            summary = GradingService.grade_assessment(
                assessment_questions=assessment_questions,
                submitted_answers=submitted_answers_map,
                passing_score_percentage=assessment.passing_score_percentage,
            )
            answer_entities: list[AttemptAnswer] = [
                AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=q_res.question_id,
                    selected_option_ids=q_res.selected_option_ids,
                    is_correct=q_res.is_correct,
                    score_awarded=q_res.score_awarded,
                )
                for q_res in summary.question_results
            ]
            result_entity = AssessmentResult(
                attempt_id=attempt.id,
                assessment_id=assessment.id,
                student_id=student.id,
                total_score=summary.total_score,
                max_score=summary.max_score,
                percentage=summary.percentage,
                passed=summary.passed,
                correct_count=summary.correct_count,
                incorrect_count=summary.incorrect_count,
                graded_at=now,
            )

            for mon_sess in active_mon_sessions:
                mon_sess.status = MonitoringSessionStatus.STOPPED.value
                mon_sess.stopped_at = now
                meta = dict(mon_sess.client_metadata or {})
                meta["stop_reason"] = auto_reason
                mon_sess.client_metadata = meta

            attempt, saved_result = await self._repo.record_submission(
                attempt=attempt,
                submitted_at=now,
                answers=answer_entities,
                result=result_entity,
            )
            auto_submitted = True
            result_response = AssessmentResultResponse.model_validate(saved_result)
            result_response.violation_count = new_count
            result_response.auto_submitted_reason = auto_reason
        else:
            attempt = await self._repo.update_attempt(attempt)

        # Create/coalesce TeacherAlert and broadcast real-time notification
        alert_title = (
            f"{student_name}: tự động nộp bài ({new_count}/{max_violations} cảnh báo)"
            if auto_submitted
            else f"{student_name}: cảnh báo giám sát thi ({new_count}/{max_violations})"
        )
        alert_message = (
            f"[{assessment.title}] Hệ thống đã tự động nộp bài của {student_name} "
            f"sau {new_count}/{max_violations} lần cảnh báo ({payload.violation_type})."
            if auto_submitted
            else f"[{assessment.title}] {student_name} nhận cảnh báo lần "
            f"{new_count}/{max_violations}: {payload.detail or payload.violation_type}."
        )
        signal_data: dict[str, Any] = {
            "attempt_id": str(attempt.id),
            "assessment_id": str(assessment.id),
            "assessment_title": assessment.title,
            "student_name": student_name,
            "violation_type": payload.violation_type,
            "violation_count": new_count,
            "max_violations": max_violations,
            "auto_submitted": auto_submitted,
            "auto_submitted_reason": attempt.auto_submitted_reason,
            "notice_category": (
                "exam_auto_submit" if auto_submitted else "exam_violation"
            ),
        }
        if primary_session_id:
            signal_data["session_id"] = primary_session_id
            signal_data["monitoring_session_id"] = primary_session_id

        severity = (
            AlertSeverity.CRITICAL.value if auto_submitted else AlertSeverity.HIGH.value
        )

        for cid in target_class_ids:
            try:
                alert_obj, _ = await teacher_repo.create_or_coalesce_alert(
                    class_id=cid,
                    student_id=student.id,
                    alert_type=AlertType.MONITORING_ANOMALY.value,
                    title=alert_title,
                    message=alert_message,
                    severity=severity,
                    signal_data=signal_data,
                    anomaly_event_id=(f"exam-viol-{attempt.id}-{new_count}"),
                )
                ws_event_name = (
                    "exam_auto_submitted" if auto_submitted else "exam_violation"
                )
                alert_created_utc = self._to_utc(alert_obj.created_at)
                await teacher_realtime_manager.broadcast_to_class(
                    cid,
                    {
                        "event": ws_event_name,
                        "class_id": str(cid),
                        "session_id": primary_session_id,
                        "attempt_id": str(attempt.id),
                        "student_id": str(student.id),
                        "student_name": student_name,
                        "violation_count": new_count,
                        "max_violations": max_violations,
                        "violation": event_entry,
                        "auto_submitted": auto_submitted,
                        "alert": {
                            "id": str(alert_obj.id),
                            "class_id": str(cid),
                            "student_id": str(student.id),
                            "student_name": student_name,
                            "alert_type": alert_obj.alert_type,
                            "severity": alert_obj.severity,
                            "status": alert_obj.status,
                            "title": alert_obj.title,
                            "message": alert_obj.message,
                            "signal_data": alert_obj.signal_data,
                            "created_at": (
                                alert_created_utc.isoformat()
                                if alert_created_utc is not None
                                else now.isoformat()
                            ),
                            "updated_at": now.isoformat(),
                        },
                    },
                )
            except Exception as exc:
                logger.warning(
                    "exam_violation_alert_broadcast_failed attempt_id=%s error=%s",
                    attempt.id,
                    exc,
                )

        if primary_session_id:
            try:
                await exam_proctor_relay.notify_watchers(
                    uuid.UUID(primary_session_id),
                    {
                        "type": (
                            "exam_auto_submitted"
                            if auto_submitted
                            else "exam_violation"
                        ),
                        "attempt_id": str(attempt.id),
                        "violation_count": new_count,
                        "max_violations": max_violations,
                        "violation": event_entry,
                        "auto_submitted": auto_submitted,
                        "auto_submitted_reason": attempt.auto_submitted_reason,
                    },
                )
            except Exception:
                pass

        return AttemptViolationResponse(
            attempt_id=attempt.id,
            violation_count=new_count,
            max_violations=max_violations,
            remaining_warnings=max(0, max_violations - new_count),
            limit_reached=limit_reached,
            auto_submitted=auto_submitted,
            attempt_status=AttemptStatus(attempt.status),
            auto_submitted_reason=attempt.auto_submitted_reason,
            violation_events=events,
            result=result_response,
        )

    async def list_assessment_submissions(
        self,
        assessment_id: uuid.UUID,
        current_user: User,
    ) -> list[dict[str, Any]]:
        """List all submitted student attempts with scores for an instructor."""
        assessment = await self._repo.get_assessment_by_id(
            assessment_id, include_relations=True
        )
        if assessment is None:
            raise NotFoundError(f"Assessment with ID {assessment_id} not found")
        if not self.is_assessment_instructor(assessment, current_user) and (
            not self._is_admin(current_user)
        ):
            raise ForbiddenError(
                "Only the course instructor or admin can view assessment submissions",
                code="SUBMISSIONS_ACCESS_DENIED",
            )

        attempts = await self._repo.list_assessment_submissions(assessment_id)
        max_violations = max(1, int(assessment.max_violations or 3))
        items: list[dict[str, Any]] = []
        for att in attempts:
            res = att.result
            student = att.student
            items.append(
                {
                    "attempt_id": att.id,
                    "student_id": att.student_id,
                    "student_name": (
                        (student.full_name or student.email) if student else "Sinh viên"
                    ),
                    "student_email": student.email if student else "",
                    "attempt_number": att.attempt_number,
                    "status": AttemptStatus(att.status),
                    "submitted_at": att.submitted_at,
                    "total_score": res.total_score if res else None,
                    "max_score": res.max_score if res else None,
                    "percentage": res.percentage if res else None,
                    "passed": res.passed if res else None,
                    "correct_count": res.correct_count if res else None,
                    "incorrect_count": res.incorrect_count if res else None,
                    "violation_count": int(att.violation_count or 0),
                    "max_violations": max_violations,
                    "auto_submitted_reason": att.auto_submitted_reason,
                }
            )
        return items

    async def get_attempt_review(
        self, attempt_id: uuid.UUID, current_user: User
    ) -> dict[str, Any]:
        """Retrieve complete graded breakdown of an attempt for teacher or owner."""
        attempt = await self._repo.get_attempt_by_id(attempt_id)
        if attempt is None:
            raise NotFoundError(f"Attempt with ID {attempt_id} not found")

        is_student_owner = attempt.student_id == current_user.id
        is_instructor = (
            attempt.assessment is not None
            and self.is_assessment_instructor(attempt.assessment, current_user)
        )
        if (
            not is_student_owner
            and not is_instructor
            and not self._is_admin(current_user)
        ):
            raise ForbiddenError(
                "You do not have permission to review this attempt",
                code="ATTEMPT_REVIEW_ACCESS_DENIED",
            )

        if attempt.status not in (
            AttemptStatus.SUBMITTED.value,
            AttemptStatus.GRADED.value,
        ):
            raise ConflictError(
                "Attempt has not been submitted yet",
                code="ATTEMPT_NOT_SUBMITTED",
            )

        res = attempt.result
        assessment = attempt.assessment
        student = attempt.student
        answer_map = {ans.question_id: ans for ans in (attempt.answers or [])}

        sorted_aqs = sorted(
            assessment.assessment_questions,
            key=lambda aq: aq.position,
        )
        questions_review: list[dict[str, Any]] = []
        for aq in sorted_aqs:
            ans = answer_map.get(aq.question_id)
            selected_set = (
                {str(oid) for oid in (ans.selected_option_ids or [])}
                if ans is not None
                else set()
            )
            opts_sorted = sorted(
                aq.options_snapshot or [],
                key=lambda o: int(str(o.get("position", 0))),
            )
            review_options = [
                {
                    "id": uuid.UUID(str(o["id"])),
                    "option_text": str(o["option_text"]),
                    "position": int(str(o.get("position", 0))),
                    "is_correct": bool(o.get("is_correct", False)),
                    "is_selected": str(o["id"]) in selected_set,
                }
                for o in opts_sorted
            ]
            questions_review.append(
                {
                    "question_id": aq.question_id,
                    "position": aq.position,
                    "question_text": aq.question_text_snapshot,
                    "question_type": QuestionType(aq.question_type_snapshot),
                    "points": aq.points,
                    "score_awarded": float(ans.score_awarded) if ans else 0.0,
                    "is_correct": bool(ans.is_correct) if ans else False,
                    "options": review_options,
                }
            )

        return {
            "attempt_id": attempt.id,
            "assessment_id": attempt.assessment_id,
            "assessment_title": assessment.title if assessment else "Bài kiểm tra",
            "assessment_type": (
                AssessmentType(assessment.assessment_type)
                if assessment
                else AssessmentType.QUIZ
            ),
            "student_id": attempt.student_id,
            "student_name": (
                (student.full_name or student.email) if student else "Sinh viên"
            ),
            "student_email": student.email if student else "",
            "status": AttemptStatus(attempt.status),
            "attempt_number": attempt.attempt_number,
            "started_at": attempt.started_at,
            "submitted_at": attempt.submitted_at,
            "total_score": res.total_score if res else 0.0,
            "max_score": res.max_score if res else 0.0,
            "percentage": res.percentage if res else 0.0,
            "passed": bool(res.passed) if res else False,
            "correct_count": res.correct_count if res else 0,
            "incorrect_count": res.incorrect_count if res else 0,
            "violation_count": int(attempt.violation_count or 0),
            "max_violations": max(1, int(assessment.max_violations or 3))
            if assessment
            else 3,
            "auto_submitted_reason": attempt.auto_submitted_reason,
            "questions": questions_review,
        }

    async def get_assessment_result(
        self, attempt_id: uuid.UUID, current_user: User
    ) -> AssessmentResult:
        """Retrieve evaluation result verifying student or teacher authorization."""
        result = await self._repo.get_result_by_attempt_id(attempt_id)
        if result is None:
            raise NotFoundError(f"Result for attempt ID {attempt_id} not found")

        is_student_owner = result.student_id == current_user.id
        is_instructor = result.assessment is not None and self.is_assessment_instructor(
            result.assessment, current_user
        )

        if (
            not is_student_owner
            and not is_instructor
            and not self._is_admin(current_user)
        ):
            raise ForbiddenError(
                "You do not have permission to view this assessment result",
                code="RESULT_ACCESS_DENIED",
            )

        return result

    async def list_assessment_attempts(
        self,
        assessment_id: uuid.UUID,
        current_user: User,
        *,
        student_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AssessmentAttempt], PaginationMeta]:
        """List attempts scoped by instructor vs student permissions."""
        assessment = await self.get_assessment(assessment_id, current_user)
        is_instructor = self.is_assessment_instructor(assessment, current_user)
        effective_student_id = student_id if is_instructor else current_user.id

        items, total = await self._repo.list_attempts_by_assessment(
            assessment_id=assessment_id,
            student_id=effective_student_id,
            page=page,
            page_size=page_size,
        )
        pages = math.ceil(total / page_size) if total > 0 else 0
        pagination = PaginationMeta(
            page=page, page_size=page_size, total=total, pages=pages
        )
        return items, pagination

    async def get_student_assessment_history(
        self,
        current_user: User,
        limit: int = 50,
    ) -> list[Any]:
        """Fetch historical assessment submissions and evaluated results."""
        attempts = await self._repo.list_student_attempts(current_user.id, limit=limit)
        from backend.app.schemas.student import StudentAssessmentHistoryItem

        items: list[StudentAssessmentHistoryItem] = []
        for att in attempts:
            assessment = att.assessment
            course_title = (
                assessment.course.title
                if assessment and assessment.course
                else "Course"
            )
            course_id = assessment.course_id if assessment else uuid.UUID(int=0)
            res = att.result
            att_type = assessment.assessment_type if assessment else "QUIZ"
            items.append(
                StudentAssessmentHistoryItem(
                    attempt_id=att.id,
                    assessment_id=att.assessment_id,
                    assessment_title=assessment.title if assessment else "Assessment",
                    assessment_type=att_type,
                    course_id=course_id,
                    course_title=course_title,
                    attempt_number=att.attempt_number,
                    status=att.status,
                    started_at=att.started_at,
                    submitted_at=att.submitted_at,
                    total_score=res.total_score if res else None,
                    max_score=res.max_score if res else None,
                    percentage=res.percentage if res else None,
                    passed=res.passed if res else None,
                )
            )
        return items

    async def count_student_completed_assessments(
        self,
        current_user: User,
    ) -> int:
        """Count total graded assessments completed by the authenticated student."""
        return await self._repo.count_student_completed_assessments(current_user.id)
