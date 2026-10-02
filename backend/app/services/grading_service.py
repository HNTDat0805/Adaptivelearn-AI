"""Pure domain service for deterministic server-side assessment grading."""

import uuid
from dataclasses import dataclass

from backend.app.models.assessment import AssessmentQuestion, QuestionType


@dataclass(frozen=True)
class GradedQuestionResult:
    """Individual question grading result."""

    question_id: uuid.UUID
    selected_option_ids: list[str]
    is_correct: bool
    score_awarded: float
    max_points: float


@dataclass(frozen=True)
class GradedAssessmentSummary:
    """Consolidated assessment grading outcome."""

    total_score: float
    max_score: float
    percentage: float
    passed: bool
    correct_count: int
    incorrect_count: int
    question_results: list[GradedQuestionResult]


class GradingService:
    """Pure domain evaluator for calculating scores and evaluation summaries."""

    @staticmethod
    def grade_question(
        question_id: uuid.UUID,
        question_type: str,
        max_points: float,
        options_snapshot: list[dict[str, object]],
        selected_option_ids: list[str],
    ) -> GradedQuestionResult:
        """Evaluate a single question submission against its immutable
        option snapshot.
        """
        # Normalize IDs to lowercase strings for safe comparison
        submitted_set = {str(opt_id).strip().lower() for opt_id in selected_option_ids}

        correct_set = {
            str(opt["id"]).strip().lower()
            for opt in options_snapshot
            if bool(opt.get("is_correct"))
        }

        is_correct = False
        score_awarded = 0.0

        if question_type == QuestionType.SINGLE_CHOICE.value:
            # Single choice requires exactly 1 selected matching the correct option
            if len(submitted_set) == 1 and submitted_set == correct_set:
                is_correct = True
                score_awarded = max_points

        elif question_type == QuestionType.TRUE_FALSE.value:
            # True/False requires exactly 1 selected matching the correct boolean option
            if len(submitted_set) == 1 and submitted_set == correct_set:
                is_correct = True
                score_awarded = max_points

        elif question_type == QuestionType.MULTIPLE_CHOICE.value:
            # Multiple choice requires all correct options and no incorrect options
            if submitted_set and submitted_set == correct_set:
                is_correct = True
                score_awarded = max_points

        return GradedQuestionResult(
            question_id=question_id,
            selected_option_ids=list(submitted_set),
            is_correct=is_correct,
            score_awarded=score_awarded,
            max_points=max_points,
        )

    @classmethod
    def grade_assessment(
        cls,
        assessment_questions: list[AssessmentQuestion],
        submitted_answers: dict[uuid.UUID, list[str]],
        passing_score_percentage: float = 60.0,
    ) -> GradedAssessmentSummary:
        """Evaluate all assessment questions and compute final aggregates."""
        question_results: list[GradedQuestionResult] = []

        for aq in assessment_questions:
            selected_ids = submitted_answers.get(aq.question_id, [])
            res = cls.grade_question(
                question_id=aq.question_id,
                question_type=aq.question_type_snapshot,
                max_points=aq.points,
                options_snapshot=aq.options_snapshot,
                selected_option_ids=selected_ids,
            )
            question_results.append(res)

        total_score = round(sum(r.score_awarded for r in question_results), 2)
        max_score = round(sum(aq.points for aq in assessment_questions), 2)
        percentage = (
            round((total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0
        )
        passed = percentage >= passing_score_percentage
        correct_count = sum(1 for r in question_results if r.is_correct)
        incorrect_count = len(assessment_questions) - correct_count

        return GradedAssessmentSummary(
            total_score=total_score,
            max_score=max_score,
            percentage=percentage,
            passed=passed,
            correct_count=correct_count,
            incorrect_count=incorrect_count,
            question_results=question_results,
        )
