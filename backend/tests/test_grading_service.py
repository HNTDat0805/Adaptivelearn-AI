"""Unit test suite for GradingService domain logic."""

import uuid

from backend.app.models.assessment import AssessmentQuestion, QuestionType
from backend.app.services.grading_service import GradingService


def test_grade_single_choice_question() -> None:
    """Verify single choice question grading rules."""
    q_id = uuid.uuid4()
    opt_a = str(uuid.uuid4())
    opt_b = str(uuid.uuid4())
    opt_c = str(uuid.uuid4())

    snapshot = [
        {"id": opt_a, "option_text": "A", "is_correct": False},
        {"id": opt_b, "option_text": "B", "is_correct": True},
        {"id": opt_c, "option_text": "C", "is_correct": False},
    ]

    # Correct single choice
    res_correct = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.SINGLE_CHOICE.value,
        max_points=2.5,
        options_snapshot=snapshot,
        selected_option_ids=[opt_b],
    )
    assert res_correct.is_correct is True
    assert res_correct.score_awarded == 2.5

    # Incorrect single choice
    res_wrong = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.SINGLE_CHOICE.value,
        max_points=2.5,
        options_snapshot=snapshot,
        selected_option_ids=[opt_a],
    )
    assert res_wrong.is_correct is False
    assert res_wrong.score_awarded == 0.0

    # Multiple choices selected on single choice question -> wrong
    res_multi = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.SINGLE_CHOICE.value,
        max_points=2.5,
        options_snapshot=snapshot,
        selected_option_ids=[opt_a, opt_b],
    )
    assert res_multi.is_correct is False
    assert res_multi.score_awarded == 0.0

    # Empty answer -> wrong
    res_empty = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.SINGLE_CHOICE.value,
        max_points=2.5,
        options_snapshot=snapshot,
        selected_option_ids=[],
    )
    assert res_empty.is_correct is False
    assert res_empty.score_awarded == 0.0


def test_grade_true_false_question() -> None:
    """Verify true/false question evaluation."""
    q_id = uuid.uuid4()
    opt_true = str(uuid.uuid4())
    opt_false = str(uuid.uuid4())

    snapshot = [
        {"id": opt_true, "option_text": "True", "is_correct": True},
        {"id": opt_false, "option_text": "False", "is_correct": False},
    ]

    res = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.TRUE_FALSE.value,
        max_points=1.0,
        options_snapshot=snapshot,
        selected_option_ids=[opt_true],
    )
    assert res.is_correct is True
    assert res.score_awarded == 1.0

    res_wrong = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.TRUE_FALSE.value,
        max_points=1.0,
        options_snapshot=snapshot,
        selected_option_ids=[opt_false],
    )
    assert res_wrong.is_correct is False
    assert res_wrong.score_awarded == 0.0


def test_grade_multiple_choice_question() -> None:
    """Verify multiple choice question strict evaluation."""
    q_id = uuid.uuid4()
    opt_1 = str(uuid.uuid4())
    opt_2 = str(uuid.uuid4())
    opt_3 = str(uuid.uuid4())
    opt_4 = str(uuid.uuid4())

    # Correct options: 1 and 3
    snapshot = [
        {"id": opt_1, "option_text": "1", "is_correct": True},
        {"id": opt_2, "option_text": "2", "is_correct": False},
        {"id": opt_3, "option_text": "3", "is_correct": True},
        {"id": opt_4, "option_text": "4", "is_correct": False},
    ]

    # Full correct
    res_full = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.MULTIPLE_CHOICE.value,
        max_points=5.0,
        options_snapshot=snapshot,
        selected_option_ids=[opt_1, opt_3],
    )
    assert res_full.is_correct is True
    assert res_full.score_awarded == 5.0

    # Missing one correct option
    res_partial = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.MULTIPLE_CHOICE.value,
        max_points=5.0,
        options_snapshot=snapshot,
        selected_option_ids=[opt_1],
    )
    assert res_partial.is_correct is False
    assert res_partial.score_awarded == 0.0

    # Including an incorrect option
    res_extra = GradingService.grade_question(
        question_id=q_id,
        question_type=QuestionType.MULTIPLE_CHOICE.value,
        max_points=5.0,
        options_snapshot=snapshot,
        selected_option_ids=[opt_1, opt_2, opt_3],
    )
    assert res_extra.is_correct is False
    assert res_extra.score_awarded == 0.0


def test_grade_full_assessment_summary() -> None:
    """Verify aggregate assessment score, percentage, and passing evaluation."""
    assessment_id = uuid.uuid4()

    # Question 1: Single Choice (2.0 pts)
    q1_id = uuid.uuid4()
    q1_opt_correct = str(uuid.uuid4())
    q1_opt_wrong = str(uuid.uuid4())
    aq1 = AssessmentQuestion(
        id=uuid.uuid4(),
        assessment_id=assessment_id,
        question_id=q1_id,
        position=1,
        points=2.0,
        question_type_snapshot=QuestionType.SINGLE_CHOICE.value,
        question_text_snapshot="What is 2+2?",
        options_snapshot=[
            {"id": q1_opt_correct, "option_text": "4", "is_correct": True},
            {"id": q1_opt_wrong, "option_text": "5", "is_correct": False},
        ],
    )

    # Question 2: True/False (1.0 pt)
    q2_id = uuid.uuid4()
    q2_opt_true = str(uuid.uuid4())
    q2_opt_false = str(uuid.uuid4())
    aq2 = AssessmentQuestion(
        id=uuid.uuid4(),
        assessment_id=assessment_id,
        question_id=q2_id,
        position=2,
        points=1.0,
        question_type_snapshot=QuestionType.TRUE_FALSE.value,
        question_text_snapshot="Python is interpreted.",
        options_snapshot=[
            {"id": q2_opt_true, "option_text": "True", "is_correct": True},
            {"id": q2_opt_false, "option_text": "False", "is_correct": False},
        ],
    )

    # Question 3: Multiple Choice (3.0 pts)
    q3_id = uuid.uuid4()
    q3_opt_a = str(uuid.uuid4())
    q3_opt_b = str(uuid.uuid4())
    aq3 = AssessmentQuestion(
        id=uuid.uuid4(),
        assessment_id=assessment_id,
        question_id=q3_id,
        position=3,
        points=3.0,
        question_type_snapshot=QuestionType.MULTIPLE_CHOICE.value,
        question_text_snapshot="Select vowels.",
        options_snapshot=[
            {"id": q3_opt_a, "option_text": "A", "is_correct": True},
            {"id": q3_opt_b, "option_text": "E", "is_correct": True},
        ],
    )

    questions = [aq1, aq2, aq3]

    # Scenario 1: Perfect score (2.0 + 1.0 + 3.0 = 6.0 / 6.0 = 100%)
    perfect_submission = {
        q1_id: [q1_opt_correct],
        q2_id: [q2_opt_true],
        q3_id: [q3_opt_a, q3_opt_b],
    }
    summary_perfect = GradingService.grade_assessment(
        questions, perfect_submission, passing_score_percentage=70.0
    )
    assert summary_perfect.total_score == 6.0
    assert summary_perfect.max_score == 6.0
    assert summary_perfect.percentage == 100.0
    assert summary_perfect.passed is True
    assert summary_perfect.correct_count == 3
    assert summary_perfect.incorrect_count == 0

    # Scenario 2: Partial score (q1 correct, q2 correct, q3 wrong) -> 3.0 / 6.0 = 50.0%
    partial_submission = {
        q1_id: [q1_opt_correct],
        q2_id: [q2_opt_true],
        q3_id: [q3_opt_a],  # missing opt_b
    }
    summary_partial = GradingService.grade_assessment(
        questions, partial_submission, passing_score_percentage=60.0
    )
    assert summary_partial.total_score == 3.0
    assert summary_partial.max_score == 6.0
    assert summary_partial.percentage == 50.0
    assert summary_partial.passed is False
    assert summary_partial.correct_count == 2
    assert summary_partial.incorrect_count == 1
