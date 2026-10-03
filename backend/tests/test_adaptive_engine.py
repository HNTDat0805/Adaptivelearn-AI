"""Unit tests for the pure Phase 8 Adaptive Learning Engine (no database)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from backend.app.models.assessment import AssessmentType, QuestionDifficulty
from backend.app.repositories.adaptive_repository import (
    AnswerEvidence,
    AssessmentInfo,
    AttemptEvidence,
    TopicInfo,
)
from backend.app.schemas.adaptive import (
    AdaptiveDecision,
    AdaptiveLearningStatus,
    ContentGapType,
    MasteryLevel,
    PacingLevel,
    PerformanceTrend,
    ReasonCode,
    RecommendationType,
    RemediationAction,
    TopicMastery,
)
from backend.app.services.adaptive_engine import AdaptiveEngine
from backend.app.services.adaptive_policy import AdaptivePolicy

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
EASY = QuestionDifficulty.EASY.value
MEDIUM = QuestionDifficulty.MEDIUM.value
HARD = QuestionDifficulty.HARD.value
STUDENT = uuid.uuid4()
COURSE = uuid.uuid4()


def topic(
    position: int,
    *,
    title: str | None = None,
    completed: bool = False,
    accessed: bool | None = None,
    course: uuid.UUID = COURSE,
) -> TopicInfo:
    return TopicInfo(
        id=uuid.uuid4(),
        course_id=course,
        title=title or f"Lesson {position}",
        position=position,
        is_accessed=completed if accessed is None else accessed,
        is_completed=completed,
    )


def answers_for(
    t: TopicInfo | None,
    pattern: str,
    *,
    difficulty: str = MEDIUM,
    days_ago: float = 1.0,
    course: uuid.UUID = COURSE,
) -> list[AnswerEvidence]:
    """Build answers from a pattern: 'C' correct, 'W' wrong (oldest first)."""
    base = NOW - timedelta(days=days_ago)
    return [
        AnswerEvidence(
            attempt_id=uuid.uuid4(),
            question_id=uuid.uuid4(),
            is_correct=ch == "C",
            difficulty=difficulty,
            answered_at=base + timedelta(minutes=i),
            topic_id=t.id if t else None,
            course_id=t.course_id if t else course,
        )
        for i, ch in enumerate(pattern)
    ]


def failed_attempt(t: TopicInfo, *, passed: bool = False) -> AttemptEvidence:
    return AttemptEvidence(
        attempt_id=uuid.uuid4(),
        assessment_id=uuid.uuid4(),
        topic_id=t.id,
        course_id=t.course_id,
        passed=passed,
        percentage=30.0 if not passed else 90.0,
        started_at=NOW - timedelta(hours=2),
        submitted_at=NOW - timedelta(hours=1),
        time_limit_minutes=None,
    )


def timed_attempt(
    t: TopicInfo | None, *, limit: int, minutes: float
) -> AttemptEvidence:
    started = NOW - timedelta(hours=3)
    return AttemptEvidence(
        attempt_id=uuid.uuid4(),
        assessment_id=uuid.uuid4(),
        topic_id=t.id if t else None,
        course_id=t.course_id if t else COURSE,
        passed=True,
        percentage=80.0,
        started_at=started,
        submitted_at=started + timedelta(minutes=minutes),
        time_limit_minutes=limit,
    )


def assessment_for(
    t: TopicInfo, kind: str = AssessmentType.QUIZ.value, title: str | None = None
) -> AssessmentInfo:
    return AssessmentInfo(
        id=uuid.uuid4(),
        course_id=t.course_id,
        lesson_id=t.id,
        title=title or f"{t.title} Quiz",
        assessment_type=kind,
    )


engine = AdaptiveEngine()


def decide(
    topics: list[TopicInfo],
    answers: list[AnswerEvidence] | None = None,
    attempts: list[AttemptEvidence] | None = None,
    assessments: list[AssessmentInfo] | None = None,
    eng: AdaptiveEngine | None = None,
) -> AdaptiveDecision:
    return (eng or engine).decide(
        STUDENT, topics, assessments or [], answers or [], attempts or [], now=NOW
    )


def state_of(decision: AdaptiveDecision, t: TopicInfo) -> TopicMastery:
    return next(s for s in decision.topics if s.topic_id == t.id)


# ======================================================================
# A. Mastery estimation
# ======================================================================
def test_mastery_high_accuracy_is_mastered() -> None:
    t = topic(1, completed=True)
    s = state_of(decide([t], answers_for(t, "C" * 10)), t)
    assert s.mastery_level is MasteryLevel.MASTERED
    assert s.mastery_score is not None and s.mastery_score >= 0.85
    assert s.evidence_count == 10 and s.correct_count == 10


def test_mastery_low_accuracy_is_struggling() -> None:
    t = topic(1)
    s = state_of(decide([t], answers_for(t, "CWWWWWWWWW")), t)
    assert s.mastery_level is MasteryLevel.STRUGGLING
    assert s.mastery_score is not None and s.mastery_score < 0.40


def test_mastery_mixed_attempts_is_developing() -> None:
    t = topic(1)
    s = state_of(decide([t], answers_for(t, "CWCWCCWCWC")), t)
    assert s.mastery_level is MasteryLevel.DEVELOPING


def test_mastery_insufficient_data_is_shrunk_not_extreme() -> None:
    t = topic(1)
    s = state_of(decide([t], answers_for(t, "CC")), t)
    assert s.mastery_level is MasteryLevel.INSUFFICIENT_DATA
    assert s.raw_accuracy == 1.0
    assert s.mastery_score is not None and s.mastery_score < 1.0
    assert s.confidence < 0.5


def test_mastery_no_evidence_is_not_assessed() -> None:
    t = topic(1)
    s = state_of(decide([t]), t)
    assert s.mastery_level is MasteryLevel.NOT_ASSESSED
    assert s.mastery_score is None and s.confidence == 0.0
    assert s.raw_accuracy is None and s.last_assessed_at is None


def test_accuracy_is_not_mastery_for_small_samples() -> None:
    t = topic(1)
    s = state_of(decide([t], answers_for(t, "CCC")), t)
    assert s.raw_accuracy == 1.0
    assert s.mastery_score is not None and s.mastery_score < s.raw_accuracy
    assert s.mastery_level is not MasteryLevel.MASTERED


def test_mastery_confidence_grows_with_sample_size() -> None:
    t1, t2 = topic(1), topic(2)
    d = decide([t1, t2], answers_for(t1, "C" * 3) + answers_for(t2, "C" * 20))
    assert state_of(d, t2).confidence > state_of(d, t1).confidence


def test_mastery_accounts_for_question_difficulty() -> None:
    t1, t2 = topic(1), topic(2)
    answers = (
        answers_for(t1, "C" * 5, difficulty=EASY)
        + answers_for(t1, "W" * 5, difficulty=HARD)
        + answers_for(t2, "C" * 5, difficulty=HARD)
        + answers_for(t2, "W" * 5, difficulty=EASY)
    )
    d = decide([t1, t2], answers)
    assert state_of(d, t1).raw_accuracy == state_of(d, t2).raw_accuracy == 0.5
    assert (state_of(d, t2).mastery_score or 0) > (state_of(d, t1).mastery_score or 0)


def test_mastery_accounts_for_recency() -> None:
    t1, t2 = topic(1), topic(2)
    old_wrong_recent_right = answers_for(t1, "W" * 5, days_ago=200) + answers_for(
        t1, "C" * 5, days_ago=1
    )
    old_right_recent_wrong = answers_for(t2, "C" * 5, days_ago=200) + answers_for(
        t2, "W" * 5, days_ago=1
    )
    d = decide([t1, t2], old_wrong_recent_right + old_right_recent_wrong)
    assert (state_of(d, t1).mastery_score or 0) > (state_of(d, t2).mastery_score or 0)


def test_trend_detection() -> None:
    t1, t2, t3 = topic(1), topic(2), topic(3)
    d = decide(
        [t1, t2, t3],
        answers_for(t1, "WWWCCC")
        + answers_for(t2, "CCCWWW")
        + answers_for(t3, "CWCCWC")
        + [],
    )
    assert state_of(d, t1).trend is PerformanceTrend.IMPROVING
    assert state_of(d, t2).trend is PerformanceTrend.DECLINING
    assert state_of(d, t3).trend is PerformanceTrend.STABLE
    short = topic(4)
    assert (
        state_of(decide([short], answers_for(short, "CW")), short).trend
        is PerformanceTrend.UNKNOWN
    )


# ======================================================================
# B. Difficulty adaptation
# ======================================================================
def test_difficulty_follows_mastery_bands() -> None:
    low, mid, high = topic(1), topic(2), topic(3)
    d = decide(
        [low, mid, high],
        answers_for(low, "CWWWWWWWWW")
        + answers_for(mid, "CWCWCCWCWC")
        + answers_for(high, "C" * 10),
    )
    assert state_of(d, low).recommended_difficulty == EASY
    assert state_of(d, mid).recommended_difficulty == MEDIUM
    assert state_of(d, high).recommended_difficulty == HARD


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.4499, EASY),
        (0.45, MEDIUM),
        (0.7499, MEDIUM),
        (0.75, HARD),
        (1.0, HARD),
    ],
)
def test_difficulty_band_boundaries(score: float, expected: str) -> None:
    difficulty, _ = engine._adapt_difficulty(
        score, MasteryLevel.DEVELOPING, PerformanceTrend.STABLE, 0, 0.5
    )
    assert difficulty == expected


def test_difficulty_declining_trend_steps_down() -> None:
    difficulty, reasons = engine._adapt_difficulty(
        0.80, MasteryLevel.PROFICIENT, PerformanceTrend.DECLINING, 0, 0.4
    )
    assert difficulty == MEDIUM
    assert ReasonCode.RECENT_DECLINE in reasons


def test_difficulty_repeated_incorrect_steps_down() -> None:
    difficulty, reasons = engine._adapt_difficulty(
        0.60, MasteryLevel.DEVELOPING, PerformanceTrend.STABLE, 3, 0.2
    )
    assert difficulty == EASY
    assert ReasonCode.REPEATED_INCORRECT in reasons


def test_difficulty_promotion_is_controlled_single_step() -> None:
    promoted, reasons = engine._adapt_difficulty(
        0.60, MasteryLevel.DEVELOPING, PerformanceTrend.IMPROVING, 0, 0.9
    )
    assert promoted == HARD and ReasonCode.RECENT_IMPROVEMENT in reasons
    from_easy, _ = engine._adapt_difficulty(
        0.30, MasteryLevel.STRUGGLING, PerformanceTrend.IMPROVING, 0, 0.9
    )
    assert from_easy == MEDIUM  # never jumps two levels
    not_promoted, _ = engine._adapt_difficulty(
        0.60, MasteryLevel.DEVELOPING, PerformanceTrend.IMPROVING, 0, 0.5
    )
    assert not_promoted == MEDIUM  # recent accuracy below promotion threshold


def test_difficulty_cold_start_uses_policy() -> None:
    t = topic(1)
    assert state_of(decide([t]), t).recommended_difficulty == MEDIUM
    easy_engine = AdaptiveEngine(AdaptivePolicy(cold_start_difficulty=EASY))
    s = state_of(decide([t], eng=easy_engine), t)
    assert s.recommended_difficulty == EASY
    assert ReasonCode.INSUFFICIENT_EVIDENCE in s.difficulty_reasons


def test_policy_changes_behaviour_not_hardcoded() -> None:
    t = topic(1)
    answers = answers_for(t, "CWCWCCWCWC")  # mastery ~0.58
    default_level = state_of(decide([t], answers), t).mastery_level
    strict = AdaptiveEngine(
        AdaptivePolicy(
            struggling_below=0.6, developing_below=0.8, proficient_below=0.95
        )
    )
    strict_level = state_of(decide([t], answers, eng=strict), t).mastery_level
    assert default_level is MasteryLevel.DEVELOPING
    assert strict_level is MasteryLevel.STRUGGLING


def test_policy_validation_rejects_inconsistent_values() -> None:
    with pytest.raises(ValueError):
        AdaptivePolicy(struggling_below=0.9, developing_below=0.5)
    with pytest.raises(ValueError):
        AdaptivePolicy(easy_band_below=0.8, hard_band_at_or_above=0.5)
    with pytest.raises(ValueError):
        AdaptivePolicy(prior_weight=0)
    with pytest.raises(ValueError):
        AdaptivePolicy(cold_start_difficulty="IMPOSSIBLE")
    with pytest.raises(ValueError):
        AdaptivePolicy(difficulty_weights={EASY: 1.0})
    with pytest.raises(ValueError):
        AdaptivePolicy(max_recommendations=0)


# ======================================================================
# C. Recommendations & D. Remediation
# ======================================================================
def test_weak_topic_triggers_remediation_recommendation() -> None:
    t = topic(1, completed=True)
    quiz = assessment_for(t)
    d = decide([t], answers_for(t, "CWWWWWWW"), assessments=[quiz])

    assert d.status is AdaptiveLearningStatus.NEEDS_SUPPORT
    assert [p.topic_id for p in d.remediation_plans] == [t.id]
    plan = d.remediation_plans[0]
    assert ReasonCode.LOW_MASTERY in plan.triggers
    assert ReasonCode.REPEATED_INCORRECT in plan.triggers
    actions = [s.action for s in plan.steps]
    assert actions == [
        RemediationAction.REVIEW_LESSON,
        RemediationAction.TARGETED_PRACTICE,
    ]
    practice = plan.steps[-1]
    assert practice.target_id == quiz.id and practice.suggested_difficulty == EASY

    first = d.recommendations[0]
    assert first.recommendation_type is RecommendationType.REMEDIATION
    assert first.priority == 1 and first.target_id == t.id
    assert "mastery is" in first.reason and "in a row" in first.reason
    assert any(
        r.recommendation_type is RecommendationType.PRACTICE and r.target_id == quiz.id
        for r in d.recommendations
    )
    assert state_of(d, t) in d.weak_topics and d.mastery_summary.weak_topic_ids == [
        t.id
    ]


def test_strong_topic_recommends_next_lesson_without_remediation() -> None:
    t1 = topic(1, completed=True)
    t2 = topic(2)
    d = decide([t1, t2], answers_for(t1, "C" * 10))
    assert d.remediation_plans == []
    rec = d.recommendations[0]
    assert rec.recommendation_type is RecommendationType.LESSON
    assert rec.target_id == t2.id
    assert ReasonCode.HIGH_MASTERY in rec.reason_codes
    assert ReasonCode.NOT_STARTED in rec.reason_codes
    assert rec.suggested_difficulty == HARD
    assert d.mastery_summary.strong_topic_ids == [t1.id]


def test_prerequisite_weakness_is_first_remediation_step() -> None:
    t1 = topic(1, completed=True)
    t2 = topic(2, completed=True)
    d = decide([t1, t2], answers_for(t1, "CWCWCCWCWC") + answers_for(t2, "WWWWWWW"))
    plan = next(p for p in d.remediation_plans if p.topic_id == t2.id)
    assert plan.steps[0].action is RemediationAction.REVIEW_PREREQUISITE
    assert plan.steps[0].target_id == t1.id
    assert ReasonCode.PREREQUISITE_WEAKNESS in plan.triggers
    assert state_of(d, t2).prerequisite_topic_id == t1.id
    assert state_of(d, t1).prerequisite_topic_id is None


def test_incomplete_prerequisite_is_flagged() -> None:
    t1 = topic(1, completed=False, accessed=True)
    t2 = topic(2, completed=True)
    d = decide([t1, t2], answers_for(t2, "WWWWWW"))
    plan = next(p for p in d.remediation_plans if p.topic_id == t2.id)
    assert plan.steps[0].action is RemediationAction.REVIEW_PREREQUISITE
    assert ReasonCode.PREREQUISITE_INCOMPLETE in plan.triggers


def test_repeated_failure_triggers_remediation_despite_decent_accuracy() -> None:
    t = topic(1, completed=True)
    d = decide(
        [t],
        answers_for(t, "CCWCCWCW"),
        attempts=[failed_attempt(t), failed_attempt(t)],
    )
    plan = d.remediation_plans[0]
    assert ReasonCode.REPEATED_FAILURE in plan.triggers
    assert "2 failed assessment attempts" in plan.summary


def test_passed_attempts_do_not_trigger_remediation() -> None:
    t = topic(1, completed=True)
    d = decide(
        [t],
        answers_for(t, "CCCCCCCC"),
        attempts=[failed_attempt(t, passed=True), failed_attempt(t, passed=True)],
    )
    assert d.remediation_plans == []


def test_developing_topic_gets_practice_recommendation() -> None:
    t = topic(1, completed=True)
    quiz = assessment_for(t)
    d = decide([t], answers_for(t, "CWCWCCWCWC"), assessments=[quiz])
    rec = next(
        r
        for r in d.recommendations
        if r.recommendation_type is RecommendationType.PRACTICE
    )
    assert rec.target_id == quiz.id
    assert ReasonCode.DEVELOPING_MASTERY in rec.reason_codes
    assert d.remediation_plans == []


def test_completed_lesson_without_evidence_recommends_assessment() -> None:
    t = topic(1, completed=True)
    quiz = assessment_for(t)
    d = decide([t], assessments=[quiz])
    rec = d.recommendations[0]
    assert rec.recommendation_type is RecommendationType.ASSESSMENT
    assert rec.target_id == quiz.id
    assert ReasonCode.LESSON_COMPLETED_UNASSESSED in rec.reason_codes


def test_missing_practice_assessment_is_reported_as_content_gap() -> None:
    t = topic(1, completed=True)
    d = decide([t], answers_for(t, "WWWWWWW"))
    assert [g.gap_type for g in d.content_gaps] == [
        ContentGapType.NO_PRACTICE_ASSESSMENT
    ]
    assert d.content_gaps[0].topic_id == t.id
    assert all(
        r.recommendation_type is not RecommendationType.PRACTICE
        for r in d.recommendations
    )
    assert d.recommendations[0].recommendation_type is RecommendationType.REMEDIATION


def test_practice_prefers_assignment_over_quiz_over_exam() -> None:
    t = topic(1, completed=True)
    exam = assessment_for(t, AssessmentType.EXAM.value, "Final")
    quiz = assessment_for(t, AssessmentType.QUIZ.value, "Quick quiz")
    assignment = assessment_for(t, AssessmentType.ASSIGNMENT.value, "Homework")
    d = decide([t], answers_for(t, "WWWWWWW"), assessments=[exam, quiz, assignment])
    assert d.remediation_plans[0].steps[-1].target_id == assignment.id


def test_no_recommendation_when_everything_mastered() -> None:
    t1, t2 = topic(1, completed=True), topic(2, completed=True)
    d = decide([t1, t2], answers_for(t1, "C" * 10) + answers_for(t2, "C" * 10))
    assert d.recommendations == []
    assert d.remediation_plans == []
    assert d.status is AdaptiveLearningStatus.ADVANCING


def test_recommendations_are_ranked_densely_and_capped() -> None:
    topics = [topic(1, completed=True, course=uuid.uuid4()) for _ in range(5)]
    answers = [a for t in topics for a in answers_for(t, "WWWWWWW")]
    quizzes = [assessment_for(t) for t in topics]
    d = decide(topics, answers, assessments=quizzes)
    assert [r.priority for r in d.recommendations] == list(
        range(1, len(d.recommendations) + 1)
    )
    assert len(d.recommendations) == 10
    capped = AdaptiveEngine(AdaptivePolicy(max_recommendations=3))
    assert (
        len(decide(topics, answers, assessments=quizzes, eng=capped).recommendations)
        == 3
    )
    keys = [(r.recommendation_type, r.target_id) for r in d.recommendations]
    assert len(keys) == len(set(keys))


def test_decision_is_deterministic_for_identical_inputs() -> None:
    t1, t2 = topic(1, completed=True), topic(2)
    answers = answers_for(t1, "CWCWCCWCWC")
    quiz = assessment_for(t1)
    a = decide([t1, t2], answers, assessments=[quiz])
    b = decide([t2, t1], list(reversed(answers)), assessments=[quiz])
    assert a.model_dump() == b.model_dump()


# ======================================================================
# E. Pacing
# ======================================================================
def test_pacing_insufficient_data_defaults_to_normal() -> None:
    t = topic(1)
    p = decide([t], answers_for(t, "CCW")).pacing
    assert p.level is PacingLevel.NORMAL
    assert p.has_sufficient_data is False
    assert ReasonCode.INSUFFICIENT_EVIDENCE in p.reason_codes


def test_pacing_slower_for_struggling_learner() -> None:
    t = topic(1, completed=True)
    p = decide([t], answers_for(t, "CWWWWWWWWW")).pacing
    assert p.level is PacingLevel.SLOWER
    assert ReasonCode.LOW_MASTERY in p.reason_codes
    assert p.has_sufficient_data is True


def test_pacing_slower_for_slow_and_inaccurate_responses() -> None:
    t = topic(1, completed=True)
    d = decide(
        [t],
        answers_for(t, "CCCCCCCWWW"),
        attempts=[timed_attempt(t, limit=30, minutes=29)],
    )
    assert d.pacing.level is PacingLevel.SLOWER
    assert ReasonCode.SLOW_RESPONSE in d.pacing.reason_codes
    assert d.pacing.average_time_ratio is not None and d.pacing.average_time_ratio > 0.9


def test_pacing_faster_for_strong_and_quick_learner() -> None:
    t = topic(1, completed=True)
    d = decide(
        [t],
        answers_for(t, "C" * 10),
        attempts=[timed_attempt(t, limit=60, minutes=10)],
    )
    assert d.pacing.level is PacingLevel.FASTER
    assert ReasonCode.FAST_RESPONSE in d.pacing.reason_codes
    assert d.pacing.completion_rate == 1.0


def test_pacing_not_faster_when_lessons_are_left_incomplete() -> None:
    done = topic(1, completed=True)
    started = [topic(i, completed=False, accessed=True) for i in range(2, 5)]
    d = decide([done, *started], answers_for(done, "C" * 10))
    assert d.pacing.completion_rate == 0.25
    assert d.pacing.level is PacingLevel.NORMAL


def test_pacing_normal_for_average_performance() -> None:
    t = topic(1, completed=True)
    p = decide([t], answers_for(t, "CWCWCCWCWC")).pacing
    assert p.level is PacingLevel.NORMAL and p.has_sufficient_data is True


# ======================================================================
# F. Error handling / inconsistent data
# ======================================================================
def test_empty_learning_data_returns_no_data_state() -> None:
    d = decide([])
    assert d.status is AdaptiveLearningStatus.NO_DATA
    assert d.has_data is False
    assert d.topics == [] and d.recommendations == []
    assert d.mastery_summary.average_mastery is None
    assert d.pacing.has_sufficient_data is False


def test_unattributable_evidence_never_creates_topic_mastery() -> None:
    t = topic(1)
    orphan_topic = topic(9)  # archived/unpublished lesson, not in topic list
    unassigned = answers_for(None, "C" * 6)
    orphan = answers_for(orphan_topic, "W" * 6)
    d = decide([t], unassigned + orphan)
    assert [s.topic_id for s in d.topics] == [t.id]
    assert state_of(d, t).mastery_level is MasteryLevel.NOT_ASSESSED
    # course-level answers still feed pacing signals
    assert d.pacing.has_sufficient_data is True


def test_inconsistent_timing_data_is_ignored() -> None:
    t = topic(1, completed=True)
    bad = timed_attempt(t, limit=30, minutes=-10)
    d = decide([t], answers_for(t, "C" * 6), attempts=[bad])
    assert d.pacing.average_time_ratio is None
    no_limit = timed_attempt(t, limit=0, minutes=5)
    d2 = decide([t], answers_for(t, "C" * 6), attempts=[no_limit])
    assert d2.pacing.average_time_ratio is None


def test_unknown_difficulty_value_falls_back_to_medium_weight() -> None:
    t = topic(1)
    d = decide([t], answers_for(t, "C" * 5, difficulty="LEGACY"))
    assert state_of(d, t).mastery_score is not None


def test_naive_datetimes_are_handled_as_utc() -> None:
    t = topic(1)
    naive = [
        AnswerEvidence(
            attempt_id=uuid.uuid4(),
            question_id=uuid.uuid4(),
            is_correct=True,
            difficulty=MEDIUM,
            answered_at=datetime(2026, 5, 31, 10, 0),
            topic_id=t.id,
            course_id=t.course_id,
        )
        for _ in range(4)
    ]
    s = state_of(decide([t], naive), t)
    assert s.last_assessed_at is not None and s.last_assessed_at.tzinfo is not None
