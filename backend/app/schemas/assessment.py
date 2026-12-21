"""Pydantic V2 schemas for Assessment System.

Defines schemas for Question Bank, Assessments, Attempts, Submissions,
and Results, with strict answer-key redaction for student endpoints.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.assessment import (
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
    QuestionDifficulty,
    QuestionStatus,
    QuestionType,
)
from backend.app.schemas.course import PaginationMeta

# ==============================================================================
# QUESTION BANK SCHEMAS (EDUCATOR & MANAGEMENT)
# ==============================================================================


class QuestionOptionCreate(BaseModel):
    """Payload to create an option choice within a question."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_text: str = Field(min_length=1, description="Option content text")
    position: int = Field(default=1, ge=1, description="Display order sequence")
    is_correct: bool = Field(
        default=False, description="Flag indicating correct answer"
    )


class QuestionOptionUpdate(BaseModel):
    """Payload to update an option choice."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_text: str | None = Field(default=None, min_length=1)
    position: int | None = Field(default=None, ge=1)
    is_correct: bool | None = Field(default=None)


class QuestionOptionResponse(BaseModel):
    """Educator view of a question option including correctness metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    option_text: str
    position: int
    is_correct: bool
    created_at: datetime
    updated_at: datetime


class QuestionCreate(BaseModel):
    """Payload to create a new question in the Question Bank."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    course_id: uuid.UUID = Field(description="Course curriculum scope")
    question_text: str = Field(min_length=1, description="Main question prompt")
    question_type: QuestionType = Field(
        default=QuestionType.SINGLE_CHOICE, description="Question type"
    )
    difficulty: QuestionDifficulty = Field(
        default=QuestionDifficulty.MEDIUM, description="Difficulty rating"
    )
    explanation: str | None = Field(default=None, description="Pedagogical explanation")
    points: float = Field(default=1.0, gt=0, description="Default points weight")
    options: list[QuestionOptionCreate] = Field(
        min_length=2, description="Option choices"
    )


class QuestionUpdate(BaseModel):
    """Payload to update question metadata."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question_text: str | None = Field(default=None, min_length=1)
    question_type: QuestionType | None = Field(default=None)
    difficulty: QuestionDifficulty | None = Field(default=None)
    explanation: str | None = Field(default=None)
    points: float | None = Field(default=None, gt=0)
    status: QuestionStatus | None = Field(default=None)


class QuestionResponse(BaseModel):
    """Educator view of a Question Bank item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    creator_id: uuid.UUID
    question_text: str
    question_type: QuestionType
    difficulty: QuestionDifficulty
    explanation: str | None
    points: float
    status: QuestionStatus
    options: list[QuestionOptionResponse]
    created_at: datetime
    updated_at: datetime


class QuestionListResponse(BaseModel):
    """Paginated list of Question Bank items."""

    model_config = ConfigDict(extra="forbid")

    items: list[QuestionResponse]
    pagination: PaginationMeta


class ScannedQuestionOptionPreview(BaseModel):
    """Preview option parsed from an uploaded PDF/Word question bank document."""

    model_config = ConfigDict(extra="forbid")

    option_text: str = Field(min_length=1)
    position: int = Field(ge=1)
    is_correct: bool = False


class ScannedQuestionItem(BaseModel):
    """Preview question item extracted deterministically from an uploaded file."""

    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=1)
    question_text: str = Field(min_length=1)
    question_type: QuestionType = QuestionType.SINGLE_CHOICE
    difficulty: QuestionDifficulty = QuestionDifficulty.MEDIUM
    explanation: str | None = None
    points: float = Field(default=1.0, gt=0)
    options: list[ScannedQuestionOptionPreview] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class QuestionScanResponse(BaseModel):
    """Preview response from scanning a PDF/Word question bank file."""

    model_config = ConfigDict(extra="forbid")

    filename: str
    extracted_chars: int = Field(ge=0)
    questions: list[ScannedQuestionItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class QuestionBulkItemCreate(BaseModel):
    """Single validated question item inside a course bulk-import request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question_text: str = Field(min_length=1)
    question_type: QuestionType = QuestionType.SINGLE_CHOICE
    difficulty: QuestionDifficulty = QuestionDifficulty.MEDIUM
    explanation: str | None = None
    points: float = Field(default=1.0, gt=0)
    options: list[QuestionOptionCreate] = Field(min_length=2)


class QuestionBulkCreateRequest(BaseModel):
    """Payload to bulk-create reviewed questions into a Course Question Bank."""

    model_config = ConfigDict(extra="forbid")

    questions: list[QuestionBulkItemCreate] = Field(min_length=1, max_length=200)


class QuestionBulkCreateResponse(BaseModel):
    """Result of bulk-importing questions into a Course Question Bank."""

    model_config = ConfigDict(extra="forbid")

    created_count: int = Field(ge=0)
    items: list[QuestionResponse]


# ==============================================================================
# STUDENT-SAFE REDACTED SCHEMAS (ANSWER KEY STRIPPED)
# ==============================================================================


class StudentQuestionOptionResponse(BaseModel):
    """Student view of an option choice (is_correct strictly omitted)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    option_text: str
    position: int


class StudentQuestionResponse(BaseModel):
    """Student view of a question (is_correct and explanations strictly omitted)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_text: str
    question_type: QuestionType
    points: float
    options: list[StudentQuestionOptionResponse]


# ==============================================================================
# ASSESSMENT SCHEMAS
# ==============================================================================


class AssessmentCreate(BaseModel):
    """Payload to create an Assessment (Assignment, Quiz, or Exam)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    course_id: uuid.UUID = Field(description="Parent course curriculum")
    lesson_id: uuid.UUID | None = Field(default=None, description="Optional lesson tie")
    class_id: uuid.UUID | None = Field(
        default=None, description="Optional cohort class restriction"
    )
    title: str = Field(min_length=1, max_length=255, description="Assessment title")
    description: str | None = Field(
        default=None, description="Instructions or syllabus"
    )
    assessment_type: AssessmentType = Field(
        default=AssessmentType.QUIZ, description="Assessment type"
    )
    time_limit_minutes: int | None = Field(
        default=None, ge=1, description="Time duration in minutes"
    )
    max_attempts: int = Field(
        default=1, ge=1, le=10, description="Allowed attempt limit"
    )
    passing_score_percentage: float = Field(
        default=60.0, ge=0.0, le=100.0, description="Passing threshold percentage"
    )
    start_time: datetime | None = Field(
        default=None, description="Availability window start (UTC)"
    )
    end_time: datetime | None = Field(
        default=None, description="Availability window deadline (UTC)"
    )
    require_camera: bool | None = Field(
        default=None,
        description="Require live camera during attempt (defaults True for EXAM)",
    )
    prevent_tab_switch: bool | None = Field(
        default=None,
        description="Enforce anti-tab-switch warnings (defaults True for EXAM)",
    )
    max_violations: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Maximum warnings before automatic submission",
    )


class AssessmentUpdate(BaseModel):
    """Payload to update an Assessment configuration."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None)
    status: AssessmentStatus | None = Field(default=None)
    time_limit_minutes: int | None = Field(default=None, ge=1)
    max_attempts: int | None = Field(default=None, ge=1, le=10)
    passing_score_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    start_time: datetime | None = Field(default=None)
    end_time: datetime | None = Field(default=None)
    require_camera: bool | None = Field(default=None)
    prevent_tab_switch: bool | None = Field(default=None)
    max_violations: int | None = Field(default=None, ge=1, le=10)


class AssessmentQuestionAdd(BaseModel):
    """Payload to attach a question from Question Bank to an Assessment."""

    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID = Field(description="Question Bank item ID")
    position: int | None = Field(
        default=None, ge=1, description="Ordering in assessment"
    )
    points: float | None = Field(
        default=None, gt=0, description="Override points for this assessment"
    )


class AssessmentQuestionResponse(BaseModel):
    """Assessment question snapshot configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    question_id: uuid.UUID
    position: int
    points: float
    question_type_snapshot: str
    question_text_snapshot: str
    options_snapshot: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class AssessmentResponse(BaseModel):
    """Educator view of an Assessment configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    lesson_id: uuid.UUID | None
    class_id: uuid.UUID | None
    creator_id: uuid.UUID
    title: str
    description: str | None
    assessment_type: AssessmentType
    status: AssessmentStatus
    time_limit_minutes: int | None
    max_attempts: int
    passing_score_percentage: float
    start_time: datetime | None
    end_time: datetime | None
    require_camera: bool = False
    prevent_tab_switch: bool = False
    max_violations: int = 3
    assessment_questions: list[AssessmentQuestionResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AssessmentListResponse(BaseModel):
    """Paginated list of assessments for educators."""

    model_config = ConfigDict(extra="forbid")

    items: list[AssessmentResponse]
    pagination: PaginationMeta


class StudentAssessmentResponse(BaseModel):
    """Public catalog and student view of an available assessment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    lesson_id: uuid.UUID | None
    class_id: uuid.UUID | None
    title: str
    description: str | None
    assessment_type: AssessmentType
    status: AssessmentStatus
    time_limit_minutes: int | None
    max_attempts: int
    passing_score_percentage: float
    start_time: datetime | None
    end_time: datetime | None
    require_camera: bool = False
    prevent_tab_switch: bool = False
    max_violations: int = 3


class StudentAssessmentListResponse(BaseModel):
    """Paginated list of available assessments for students."""

    model_config = ConfigDict(extra="forbid")

    items: list[StudentAssessmentResponse]
    pagination: PaginationMeta


# ==============================================================================
# ATTEMPT & SUBMISSION SCHEMAS
# ==============================================================================


class AttemptStartResponse(BaseModel):
    """Active assessment attempt for a student with sanitized questions."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    student_id: uuid.UUID
    attempt_number: int
    status: AttemptStatus
    started_at: datetime
    expires_at: datetime | None
    server_now: datetime = Field(default_factory=lambda: datetime.now(UTC))
    assessment_type: AssessmentType = AssessmentType.QUIZ
    assessment_title: str | None = None
    require_camera: bool = False
    prevent_tab_switch: bool = False
    max_violations: int = 3
    violation_count: int = 0
    violation_events: list[dict[str, Any]] = Field(default_factory=list)
    auto_submitted_reason: str | None = None
    questions: list[StudentQuestionResponse]


class SubmitAnswerItem(BaseModel):
    """Submitted answer choices for an individual question."""

    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID = Field(description="Target question ID")
    selected_option_ids: list[uuid.UUID] = Field(
        description="One or more selected option choice IDs"
    )


class AttemptSubmitRequest(BaseModel):
    """Payload to submit completed attempt answers."""

    model_config = ConfigDict(extra="forbid")

    answers: list[SubmitAnswerItem] = Field(
        default_factory=list, description="Array of question responses"
    )
    auto_submitted_reason: str | None = Field(
        default=None,
        max_length=255,
        description="Optional automatic submission reason",
    )


class AssessmentResultResponse(BaseModel):
    """Evaluated assessment result and performance summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    student_id: uuid.UUID
    total_score: float
    max_score: float
    percentage: float
    passed: bool
    correct_count: int
    incorrect_count: int
    graded_at: datetime
    violation_count: int = 0
    auto_submitted_reason: str | None = None


class AttemptResponse(BaseModel):
    """Summary of an attempt record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    student_id: uuid.UUID
    attempt_number: int
    status: AttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    expires_at: datetime | None
    violation_count: int = 0
    auto_submitted_reason: str | None = None
    result: AssessmentResultResponse | None = None


AttemptViolationType = Literal[
    "TAB_SWITCH",
    "WINDOW_BLUR",
    "CAMERA_OFF",
    "CAMERA_INTERRUPTED",
    "CAMERA_PERMISSION_DENIED",
    "CAMERA_OCCLUDED",
]


class AttemptViolationCreate(BaseModel):
    """Payload to record an exam proctoring violation during an active attempt."""

    model_config = ConfigDict(extra="forbid")

    violation_type: AttemptViolationType
    detail: str | None = Field(default=None, max_length=500)
    answers: list[SubmitAnswerItem] = Field(
        default_factory=list,
        description="Current answers to grade immediately if max violations reached",
    )


class AttemptViolationResponse(BaseModel):
    """Server-authoritative violation counter and auto-submit outcome."""

    attempt_id: uuid.UUID
    violation_count: int
    max_violations: int
    remaining_warnings: int
    limit_reached: bool
    auto_submitted: bool
    attempt_status: AttemptStatus
    auto_submitted_reason: str | None = None
    violation_events: list[dict[str, Any]] = Field(default_factory=list)
    result: AssessmentResultResponse | None = None


class AssessmentQuestionBulkAdd(BaseModel):
    """Payload to attach multiple questions to an assessment in one transaction."""

    model_config = ConfigDict(extra="forbid")

    items: list[AssessmentQuestionAdd] = Field(
        min_length=1,
        max_length=500,
        description="Ordered list of questions to attach",
    )


class AssessmentQuestionBulkAddResponse(BaseModel):
    """Result of bulk-attaching questions to an assessment."""

    model_config = ConfigDict(extra="forbid")

    added_count: int = Field(ge=0)
    items: list[AssessmentQuestionResponse]


class AttemptReviewOptionItem(BaseModel):
    """Option choice projection for graded attempt review."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    option_text: str
    position: int
    is_correct: bool
    is_selected: bool


class AttemptReviewQuestionItem(BaseModel):
    """Per-question graded breakdown showing student choices and correct answers."""

    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID
    position: int
    question_text: str
    question_type: QuestionType
    points: float
    score_awarded: float
    is_correct: bool
    options: list[AttemptReviewOptionItem]


class AttemptReviewResponse(BaseModel):
    """Complete graded attempt review for instructor or owning student."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    assessment_title: str
    assessment_type: AssessmentType
    student_id: uuid.UUID
    student_name: str
    student_email: str
    status: AttemptStatus
    attempt_number: int
    started_at: datetime
    submitted_at: datetime | None
    total_score: float
    max_score: float
    percentage: float
    passed: bool
    correct_count: int
    incorrect_count: int
    violation_count: int = 0
    max_violations: int = 3
    auto_submitted_reason: str | None = None
    questions: list[AttemptReviewQuestionItem]


class AssessmentSubmissionSummaryItem(BaseModel):
    """Summary row for a student's finalized submission on an assessment."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    student_email: str
    attempt_number: int
    status: AttemptStatus
    submitted_at: datetime | None
    total_score: float | None = None
    max_score: float | None = None
    percentage: float | None = None
    passed: bool | None = None
    correct_count: int | None = None
    incorrect_count: int | None = None
    violation_count: int = 0
    max_violations: int = 3
    auto_submitted_reason: str | None = None


class AssessmentSubmissionListResponse(BaseModel):
    """List of finalized student submissions for an assessment."""

    model_config = ConfigDict(extra="forbid")

    items: list[AssessmentSubmissionSummaryItem]


class AttemptListResponse(BaseModel):
    """Paginated list of attempt summaries."""

    model_config = ConfigDict(extra="forbid")

    items: list[AttemptResponse]
    pagination: PaginationMeta
