"""Deterministic, explainable Adaptive Learning Engine (pure domain logic).

The engine performs no I/O. It receives learning evidence (loaded by
:class:`AdaptiveRepository`) and returns a structured :class:`AdaptiveDecision`.
Every threshold comes from :class:`AdaptivePolicy`, and every decision carries
machine-readable reason codes plus a human-readable explanation, so the
rule-based core can later be swapped for an ML estimator without changing the
API/domain contract.

Domain mapping (the Course domain has no explicit topic/skill/prerequisite model):

* **Topic** = a published lesson.
* **Prerequisite** = the preceding published lesson (lower ``position``) in the
  same course.
* **Evidence** = graded attempt answers of assessments linked to a lesson
  (``Assessment.lesson_id``). Answers from course-level assessments (no lesson)
  cannot be attributed to a topic; they only feed pacing signals.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from backend.app.models.assessment import AssessmentType, QuestionDifficulty
from backend.app.repositories.adaptive_repository import (
    AnswerEvidence,
    AssessmentInfo,
    AttemptEvidence,
    TopicInfo,
)
from backend.app.schemas.adaptive import (
    ENGINE_VERSION,
    AdaptiveDecision,
    AdaptiveLearningStatus,
    ContentGap,
    ContentGapType,
    LearningRecommendation,
    MasteryLevel,
    MasterySummary,
    PacingLevel,
    PacingRecommendation,
    PerformanceTrend,
    ReasonCode,
    RecommendationType,
    RemediationAction,
    RemediationPlan,
    RemediationStep,
    TargetType,
    TopicMastery,
)
from backend.app.services.adaptive_policy import AdaptivePolicy

_DIFFICULTY_ORDER: tuple[str, ...] = (
    QuestionDifficulty.EASY.value,
    QuestionDifficulty.MEDIUM.value,
    QuestionDifficulty.HARD.value,
)
_PRACTICE_TYPE_PREFERENCE: dict[str, int] = {
    AssessmentType.ASSIGNMENT.value: 0,
    AssessmentType.QUIZ.value: 1,
    AssessmentType.EXAM.value: 2,
}
_ASSESSED_LEVELS = frozenset(
    {
        MasteryLevel.STRUGGLING,
        MasteryLevel.DEVELOPING,
        MasteryLevel.PROFICIENT,
        MasteryLevel.MASTERED,
    }
)
_WEAK_LEVELS = frozenset({MasteryLevel.STRUGGLING, MasteryLevel.DEVELOPING})
_STRONG_LEVELS = frozenset({MasteryLevel.PROFICIENT, MasteryLevel.MASTERED})

# Recommendation priority tiers (lower number is more urgent).
_TIER_REMEDIATION = 1
_TIER_PREREQUISITE_REVIEW = 2
_TIER_REMEDIATION_PRACTICE = 2
_TIER_ASSESSMENT = 3
_TIER_DEVELOPING_PRACTICE = 3
_TIER_NEXT_LESSON = 4


def _to_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime (SQLite returns naive values)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{round(value * 100)}%"


def _ratio(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else numerator / denominator


@dataclass(frozen=True, slots=True)
class _Candidate:
    """Recommendation candidate with its priority tier prior to ranking."""

    tier: int
    recommendation: LearningRecommendation


class AdaptiveEngine:
    """Rule-based adaptive engine producing explainable learning decisions."""

    def __init__(self, policy: AdaptivePolicy | None = None) -> None:
        self._policy = policy or AdaptivePolicy()

    @property
    def policy(self) -> AdaptivePolicy:
        """Return the active adaptive policy."""
        return self._policy

    # ------------------------------------------------------------------
    # Mastery estimation
    # ------------------------------------------------------------------
    def _level_for(self, score: float | None, evidence_count: int) -> MasteryLevel:
        p = self._policy
        if evidence_count == 0 or score is None:
            return MasteryLevel.NOT_ASSESSED
        if evidence_count < p.min_evidence_answers:
            return MasteryLevel.INSUFFICIENT_DATA
        if score < p.struggling_below:
            return MasteryLevel.STRUGGLING
        if score < p.developing_below:
            return MasteryLevel.DEVELOPING
        if score < p.proficient_below:
            return MasteryLevel.PROFICIENT
        return MasteryLevel.MASTERED

    def _weighted_mastery(
        self, answers: Sequence[AnswerEvidence], now: datetime
    ) -> tuple[float | None, float]:
        """Return (mastery score, confidence) using difficulty and recency weights.

        Mastery is a Bayesian-shrunk weighted accuracy: observations are weighted by
        question difficulty and exponential recency decay, then blended with a prior
        so that small samples cannot produce extreme estimates.
        """
        p = self._policy
        if not answers:
            return None, 0.0
        weighted_correct = 0.0
        weight_sum = 0.0
        recency_sum = 0.0
        for answer in answers:
            age_days = max(0.0, (now - _to_utc(answer.answered_at)).total_seconds())
            age_days /= 86400.0
            recency = 0.5 ** (age_days / p.recency_half_life_days)
            weight = p.difficulty_weights.get(
                answer.difficulty, p.difficulty_weights[QuestionDifficulty.MEDIUM.value]
            )
            weight *= recency
            weighted_correct += weight if answer.is_correct else 0.0
            weight_sum += weight
            recency_sum += recency
        score = (weighted_correct + p.prior_mastery * p.prior_weight) / (
            weight_sum + p.prior_weight
        )
        confidence = recency_sum / (recency_sum + p.prior_weight)
        return round(min(1.0, max(0.0, score)), 4), round(confidence, 4)

    def _trend(self, answers: Sequence[AnswerEvidence]) -> PerformanceTrend:
        p = self._policy
        if len(answers) < p.trend_min_answers:
            return PerformanceTrend.UNKNOWN
        half = len(answers) // 2
        older, newer = answers[:half], answers[half:]
        older_acc = sum(a.is_correct for a in older) / len(older)
        newer_acc = sum(a.is_correct for a in newer) / len(newer)
        delta = newer_acc - older_acc
        if delta > p.trend_delta:
            return PerformanceTrend.IMPROVING
        if delta < -p.trend_delta:
            return PerformanceTrend.DECLINING
        return PerformanceTrend.STABLE

    @staticmethod
    def _consecutive_incorrect(answers: Sequence[AnswerEvidence]) -> int:
        streak = 0
        for answer in reversed(answers):
            if answer.is_correct:
                break
            streak += 1
        return streak

    # ------------------------------------------------------------------
    # Difficulty adaptation
    # ------------------------------------------------------------------
    def _adapt_difficulty(
        self,
        score: float | None,
        level: MasteryLevel,
        trend: PerformanceTrend,
        streak: int,
        recent_accuracy: float | None,
    ) -> tuple[str, list[ReasonCode]]:
        p = self._policy
        if level is MasteryLevel.NOT_ASSESSED or score is None:
            return p.cold_start_difficulty, [ReasonCode.INSUFFICIENT_EVIDENCE]

        reasons: list[ReasonCode] = []
        if score < p.easy_band_below:
            index = 0
            reasons.append(ReasonCode.LOW_MASTERY)
        elif score >= p.hard_band_at_or_above:
            index = 2
            reasons.append(ReasonCode.HIGH_MASTERY)
        else:
            index = 1
            reasons.append(ReasonCode.DEVELOPING_MASTERY)

        sufficient = level in _ASSESSED_LEVELS
        if not sufficient:
            reasons.append(ReasonCode.INSUFFICIENT_EVIDENCE)

        if (
            sufficient and streak >= p.repeated_incorrect_streak
        ) or trend is PerformanceTrend.DECLINING:
            index -= 1
            if streak >= p.repeated_incorrect_streak:
                reasons.append(ReasonCode.REPEATED_INCORRECT)
            if trend is PerformanceTrend.DECLINING:
                reasons.append(ReasonCode.RECENT_DECLINE)
        elif (
            sufficient
            and trend is PerformanceTrend.IMPROVING
            and recent_accuracy is not None
            and recent_accuracy >= p.promotion_recent_accuracy
        ):
            index += 1
            reasons.append(ReasonCode.RECENT_IMPROVEMENT)

        index = max(0, min(len(_DIFFICULTY_ORDER) - 1, index))
        return _DIFFICULTY_ORDER[index], reasons

    # ------------------------------------------------------------------
    # Per-topic state
    # ------------------------------------------------------------------
    def _topic_state(
        self,
        topic: TopicInfo,
        prerequisite: TopicInfo | None,
        answers: Sequence[AnswerEvidence],
        attempts: Sequence[AttemptEvidence],
        now: datetime,
    ) -> TopicMastery:
        p = self._policy
        ordered = sorted(answers, key=lambda a: _to_utc(a.answered_at))
        n = len(ordered)
        correct = sum(1 for a in ordered if a.is_correct)
        score, confidence = self._weighted_mastery(ordered, now)
        level = self._level_for(score, n)
        trend = self._trend(ordered)
        streak = self._consecutive_incorrect(ordered)
        window = ordered[-p.recent_window_answers :]
        recent_accuracy = _ratio(sum(1 for a in window if a.is_correct), len(window))
        failed_attempts = sum(1 for a in attempts if not a.passed)
        difficulty, reasons = self._adapt_difficulty(
            score, level, trend, streak, recent_accuracy
        )
        return TopicMastery(
            topic_id=topic.id,
            course_id=topic.course_id,
            topic_title=topic.title,
            position=topic.position,
            prerequisite_topic_id=prerequisite.id if prerequisite else None,
            mastery_score=score,
            mastery_level=level,
            confidence=confidence,
            evidence_count=n,
            correct_count=correct,
            raw_accuracy=_ratio(correct, n),
            recent_accuracy=recent_accuracy,
            trend=trend,
            consecutive_incorrect=streak,
            failed_attempts=failed_attempts,
            is_lesson_completed=topic.is_completed,
            recommended_difficulty=difficulty,
            difficulty_reasons=reasons,
            last_assessed_at=_to_utc(ordered[-1].answered_at) if ordered else None,
        )

    # ------------------------------------------------------------------
    # Remediation
    # ------------------------------------------------------------------
    @staticmethod
    def _practice_assessment(
        assessments: Sequence[AssessmentInfo],
    ) -> AssessmentInfo | None:
        if not assessments:
            return None
        return min(
            assessments,
            key=lambda a: (
                _PRACTICE_TYPE_PREFERENCE.get(a.assessment_type, 99),
                a.title,
                str(a.id),
            ),
        )

    def _remediation_triggers(self, state: TopicMastery) -> list[ReasonCode]:
        p = self._policy
        triggers: list[ReasonCode] = []
        if state.mastery_level is MasteryLevel.STRUGGLING:
            triggers.append(ReasonCode.LOW_MASTERY)
        if (
            state.mastery_level in _ASSESSED_LEVELS
            and state.consecutive_incorrect >= p.repeated_incorrect_streak
        ):
            triggers.append(ReasonCode.REPEATED_INCORRECT)
        if state.failed_attempts >= p.repeated_failure_attempts:
            triggers.append(ReasonCode.REPEATED_FAILURE)
        return triggers

    def _plan_remediation(
        self,
        state: TopicMastery,
        prerequisite: TopicInfo | None,
        prerequisite_state: TopicMastery | None,
        practice: AssessmentInfo | None,
    ) -> RemediationPlan | None:
        triggers = self._remediation_triggers(state)
        if not triggers:
            return None

        steps: list[RemediationStep] = []
        if prerequisite is not None and prerequisite_state is not None:
            weak_mastery = prerequisite_state.mastery_level in _WEAK_LEVELS
            incomplete = not prerequisite.is_completed
            if weak_mastery or incomplete:
                triggers.append(
                    ReasonCode.PREREQUISITE_WEAKNESS
                    if weak_mastery
                    else ReasonCode.PREREQUISITE_INCOMPLETE
                )
                detail = (
                    f"mastery is {_pct(prerequisite_state.mastery_score)}"
                    if weak_mastery
                    else "it has not been completed yet"
                )
                steps.append(
                    RemediationStep(
                        action=RemediationAction.REVIEW_PREREQUISITE,
                        target_type=TargetType.LESSON,
                        target_id=prerequisite.id,
                        title=prerequisite.title,
                        description=(
                            f"Revisit prerequisite lesson '{prerequisite.title}' "
                            f"first: {detail}."
                        ),
                    )
                )
        steps.append(
            RemediationStep(
                action=RemediationAction.REVIEW_LESSON,
                target_type=TargetType.LESSON,
                target_id=state.topic_id,
                title=state.topic_title,
                description=f"Review lesson '{state.topic_title}' before retrying.",
            )
        )
        if practice is not None:
            steps.append(
                RemediationStep(
                    action=RemediationAction.TARGETED_PRACTICE,
                    target_type=TargetType.ASSESSMENT,
                    target_id=practice.id,
                    title=practice.title,
                    description=(
                        f"Practice '{practice.title}' at "
                        f"{state.recommended_difficulty} difficulty."
                    ),
                    suggested_difficulty=state.recommended_difficulty,
                )
            )

        parts: list[str] = []
        if ReasonCode.LOW_MASTERY in triggers:
            parts.append(
                f"mastery is {_pct(state.mastery_score)} "
                f"over {state.evidence_count} graded answers"
            )
        if ReasonCode.REPEATED_INCORRECT in triggers:
            parts.append(f"{state.consecutive_incorrect} incorrect answers in a row")
        if ReasonCode.REPEATED_FAILURE in triggers:
            parts.append(f"{state.failed_attempts} failed assessment attempts")
        if ReasonCode.PREREQUISITE_WEAKNESS in triggers:
            parts.append("the prerequisite lesson is weak")
        if ReasonCode.PREREQUISITE_INCOMPLETE in triggers:
            parts.append("the prerequisite lesson is incomplete")
        summary = f"Remediation for '{state.topic_title}': " + "; ".join(parts) + "."
        return RemediationPlan(
            topic_id=state.topic_id,
            course_id=state.course_id,
            topic_title=state.topic_title,
            triggers=triggers,
            summary=summary,
            steps=steps,
        )

    # ------------------------------------------------------------------
    # Pacing
    # ------------------------------------------------------------------
    def _evaluate_pacing(
        self,
        states: Sequence[TopicMastery],
        topics: Sequence[TopicInfo],
        answers: Sequence[AnswerEvidence],
        attempts: Sequence[AttemptEvidence],
    ) -> PacingRecommendation:
        p = self._policy
        ordered = sorted(answers, key=lambda a: _to_utc(a.answered_at))
        n = len(ordered)
        window = ordered[-p.recent_window_answers :]
        recent_accuracy = _ratio(sum(1 for a in window if a.is_correct), len(window))

        assessed = [
            s.mastery_score
            for s in states
            if s.mastery_level in _ASSESSED_LEVELS and s.mastery_score is not None
        ]
        mean_mastery = round(sum(assessed) / len(assessed), 4) if assessed else None

        accessed = sum(1 for t in topics if t.is_accessed)
        completed = sum(1 for t in topics if t.is_completed)
        completion_rate = _ratio(completed, accessed)

        ratios: list[float] = []
        for att in attempts:
            if not att.time_limit_minutes or att.submitted_at is None:
                continue
            started = _to_utc(att.started_at)
            submitted = _to_utc(att.submitted_at)
            if submitted < started:
                continue  # inconsistent timing data is ignored, never guessed
            ratios.append(
                (submitted - started).total_seconds() / (att.time_limit_minutes * 60.0)
            )
        time_ratio = round(sum(ratios) / len(ratios), 4) if ratios else None
        confidence = round(n / (n + p.prior_weight), 4)

        common = {
            "mean_mastery": mean_mastery,
            "recent_accuracy": recent_accuracy,
            "completion_rate": (
                None if completion_rate is None else round(completion_rate, 4)
            ),
            "average_time_ratio": time_ratio,
        }
        if n < p.pacing_min_answers:
            return PacingRecommendation(
                level=PacingLevel.NORMAL,
                has_sufficient_data=False,
                confidence=confidence,
                reason=(
                    f"Only {n} graded answers so far; at least "
                    f"{p.pacing_min_answers} are needed to adjust pacing."
                ),
                reason_codes=[ReasonCode.INSUFFICIENT_EVIDENCE],
                **common,
            )

        slow_codes: list[ReasonCode] = []
        if mean_mastery is not None and mean_mastery < p.pacing_slow_mastery:
            slow_codes.append(ReasonCode.LOW_MASTERY)
        if (
            time_ratio is not None
            and time_ratio >= p.slow_time_ratio
            and recent_accuracy is not None
            and recent_accuracy < p.pacing_accuracy_floor
        ):
            slow_codes.append(ReasonCode.SLOW_RESPONSE)
        if slow_codes:
            return PacingRecommendation(
                level=PacingLevel.SLOWER,
                has_sufficient_data=True,
                confidence=confidence,
                reason=(
                    f"Mean mastery {_pct(mean_mastery)} and recent accuracy "
                    f"{_pct(recent_accuracy)} suggest slowing down to consolidate."
                ),
                reason_codes=slow_codes,
                **common,
            )

        fast_ready = (
            mean_mastery is not None
            and mean_mastery >= p.pacing_fast_mastery
            and recent_accuracy is not None
            and recent_accuracy >= p.promotion_recent_accuracy
            and (time_ratio is None or time_ratio <= p.fast_time_ratio)
            and (completion_rate is None or completion_rate >= 0.5)
        )
        if fast_ready:
            fast_codes = [ReasonCode.HIGH_MASTERY]
            if time_ratio is not None:
                fast_codes.append(ReasonCode.FAST_RESPONSE)
            return PacingRecommendation(
                level=PacingLevel.FASTER,
                has_sufficient_data=True,
                confidence=confidence,
                reason=(
                    f"Mean mastery {_pct(mean_mastery)} with recent accuracy "
                    f"{_pct(recent_accuracy)} supports a faster pace."
                ),
                reason_codes=fast_codes,
                **common,
            )

        return PacingRecommendation(
            level=PacingLevel.NORMAL,
            has_sufficient_data=True,
            confidence=confidence,
            reason=(
                f"Performance (mean mastery {_pct(mean_mastery)}, recent accuracy "
                f"{_pct(recent_accuracy)}) is consistent with the current pace."
            ),
            reason_codes=[],
            **common,
        )

    # ------------------------------------------------------------------
    # Recommendations
    # ------------------------------------------------------------------
    def _context(self, state: TopicMastery) -> dict[str, float | int | str | None]:
        return {
            "mastery_score": state.mastery_score,
            "mastery_level": state.mastery_level.value,
            "evidence_count": state.evidence_count,
            "consecutive_incorrect": state.consecutive_incorrect,
            "failed_attempts": state.failed_attempts,
            "trend": state.trend.value,
        }

    def _build_recommendations(
        self,
        states_by_course: dict[uuid.UUID, list[tuple[TopicInfo, TopicMastery]]],
        plans: dict[uuid.UUID, RemediationPlan],
        practice_by_topic: dict[uuid.UUID, AssessmentInfo],
        now: datetime,
    ) -> tuple[list[LearningRecommendation], list[ContentGap]]:
        p = self._policy
        candidates: list[_Candidate] = []
        gaps: dict[tuple[uuid.UUID, ContentGapType], ContentGap] = {}

        def add_gap(state: TopicMastery) -> None:
            gaps[(state.topic_id, ContentGapType.NO_PRACTICE_ASSESSMENT)] = ContentGap(
                topic_id=state.topic_id,
                topic_title=state.topic_title,
                gap_type=ContentGapType.NO_PRACTICE_ASSESSMENT,
                message=(
                    f"No published assessment is linked to '{state.topic_title}', "
                    "so targeted practice cannot be recommended."
                ),
            )

        # 1. Remediation (highest urgency)
        for ordered in states_by_course.values():
            for _info, state in ordered:
                plan = plans.get(state.topic_id)
                if plan is None:
                    continue
                first = plan.steps[0]
                candidates.append(
                    _Candidate(
                        _TIER_REMEDIATION,
                        LearningRecommendation(
                            recommendation_type=RecommendationType.REMEDIATION,
                            target_type=first.target_type,
                            target_id=first.target_id,
                            course_id=plan.course_id,
                            topic_id=plan.topic_id,
                            title=first.title,
                            reason=f"{plan.summary} {first.description}",
                            reason_codes=list(plan.triggers),
                            priority=1,
                            confidence=state.confidence,
                            suggested_difficulty=state.recommended_difficulty,
                            generated_at=now,
                            context=self._context(state),
                        ),
                    )
                )
                practice_step = next(
                    (
                        s
                        for s in plan.steps
                        if s.action is RemediationAction.TARGETED_PRACTICE
                    ),
                    None,
                )
                if practice_step is not None:
                    candidates.append(
                        _Candidate(
                            _TIER_REMEDIATION_PRACTICE,
                            LearningRecommendation(
                                recommendation_type=RecommendationType.PRACTICE,
                                target_type=TargetType.ASSESSMENT,
                                target_id=practice_step.target_id,
                                course_id=plan.course_id,
                                topic_id=plan.topic_id,
                                title=practice_step.title,
                                reason=practice_step.description,
                                reason_codes=list(plan.triggers),
                                priority=1,
                                confidence=state.confidence,
                                suggested_difficulty=practice_step.suggested_difficulty,
                                generated_at=now,
                                context=self._context(state),
                            ),
                        )
                    )
                else:
                    add_gap(state)

        # 2. Per-course sequencing, review of weak prerequisites, assessment and
        #    consolidation practice.
        for ordered in states_by_course.values():
            next_index = next(
                (i for i, (info, _s) in enumerate(ordered) if not info.is_completed),
                None,
            )
            if next_index is not None:
                info, state = ordered[next_index]
                prior = ordered[next_index - 1] if next_index > 0 else None
                if state.topic_id not in plans:
                    codes = [
                        ReasonCode.NEXT_IN_SEQUENCE
                        if info.is_accessed
                        else ReasonCode.NOT_STARTED
                    ]
                    suggested = state.recommended_difficulty
                    reason = (
                        f"Continue lesson '{info.title}'."
                        if info.is_accessed
                        else f"Start the next lesson in sequence: '{info.title}'."
                    )
                    if prior is not None and prior[1].mastery_level in _STRONG_LEVELS:
                        codes.append(ReasonCode.HIGH_MASTERY)
                        suggested = prior[1].recommended_difficulty
                        reason += (
                            f" Mastery of '{prior[0].title}' is "
                            f"{_pct(prior[1].mastery_score)}, so you are ready."
                        )
                    candidates.append(
                        _Candidate(
                            _TIER_NEXT_LESSON,
                            LearningRecommendation(
                                recommendation_type=RecommendationType.LESSON,
                                target_type=TargetType.LESSON,
                                target_id=info.id,
                                course_id=info.course_id,
                                topic_id=info.id,
                                title=info.title,
                                reason=reason,
                                reason_codes=codes,
                                priority=1,
                                confidence=p.sequence_recommendation_confidence,
                                suggested_difficulty=suggested,
                                generated_at=now,
                                context=self._context(state),
                            ),
                        )
                    )
                if (
                    prior is not None
                    and prior[1].mastery_level is MasteryLevel.DEVELOPING
                    and prior[1].topic_id not in plans
                ):
                    p_info, p_state = prior
                    candidates.append(
                        _Candidate(
                            _TIER_PREREQUISITE_REVIEW,
                            LearningRecommendation(
                                recommendation_type=RecommendationType.REVIEW,
                                target_type=TargetType.LESSON,
                                target_id=p_info.id,
                                course_id=p_info.course_id,
                                topic_id=p_info.id,
                                title=p_info.title,
                                reason=(
                                    f"Before '{info.title}', consolidate prerequisite "
                                    f"'{p_info.title}' (mastery "
                                    f"{_pct(p_state.mastery_score)})."
                                ),
                                reason_codes=[ReasonCode.PREREQUISITE_WEAKNESS],
                                priority=1,
                                confidence=p_state.confidence,
                                suggested_difficulty=p_state.recommended_difficulty,
                                generated_at=now,
                                context=self._context(p_state),
                            ),
                        )
                    )

            for info, state in ordered:
                if state.topic_id in plans:
                    continue
                practice = practice_by_topic.get(state.topic_id)
                if info.is_completed and state.evidence_count == 0 and practice:
                    candidates.append(
                        _Candidate(
                            _TIER_ASSESSMENT,
                            LearningRecommendation(
                                recommendation_type=RecommendationType.ASSESSMENT,
                                target_type=TargetType.ASSESSMENT,
                                target_id=practice.id,
                                course_id=info.course_id,
                                topic_id=info.id,
                                title=practice.title,
                                reason=(
                                    f"Lesson '{info.title}' is completed but has no "
                                    "graded evidence yet; take the assessment to "
                                    "measure mastery."
                                ),
                                reason_codes=[ReasonCode.LESSON_COMPLETED_UNASSESSED],
                                priority=1,
                                confidence=p.sequence_recommendation_confidence,
                                suggested_difficulty=state.recommended_difficulty,
                                generated_at=now,
                                context=self._context(state),
                            ),
                        )
                    )
                elif state.mastery_level is MasteryLevel.DEVELOPING:
                    if practice is None:
                        add_gap(state)
                        continue
                    candidates.append(
                        _Candidate(
                            _TIER_DEVELOPING_PRACTICE,
                            LearningRecommendation(
                                recommendation_type=RecommendationType.PRACTICE,
                                target_type=TargetType.ASSESSMENT,
                                target_id=practice.id,
                                course_id=info.course_id,
                                topic_id=info.id,
                                title=practice.title,
                                reason=(
                                    f"Mastery of '{info.title}' is "
                                    f"{_pct(state.mastery_score)} "
                                    f"({state.evidence_count} answers); practice at "
                                    f"{state.recommended_difficulty} difficulty to "
                                    "consolidate."
                                ),
                                reason_codes=[ReasonCode.DEVELOPING_MASTERY],
                                priority=1,
                                confidence=state.confidence,
                                suggested_difficulty=state.recommended_difficulty,
                                generated_at=now,
                                context=self._context(state),
                            ),
                        )
                    )

        # 3. Deduplicate, rank deterministically, assign dense priorities.
        best: dict[tuple[RecommendationType, uuid.UUID], _Candidate] = {}
        for cand in candidates:
            key = (
                cand.recommendation.recommendation_type,
                cand.recommendation.target_id,
            )
            current = best.get(key)
            if current is None or cand.tier < current.tier:
                best[key] = cand
        ranked = sorted(
            best.values(),
            key=lambda c: (
                c.tier,
                -c.recommendation.confidence,
                c.recommendation.title,
                str(c.recommendation.target_id),
            ),
        )[: p.max_recommendations]
        recommendations = [
            cand.recommendation.model_copy(update={"priority": rank})
            for rank, cand in enumerate(ranked, start=1)
        ]
        ordered_gaps = sorted(
            gaps.values(), key=lambda g: (g.topic_title, str(g.topic_id))
        )
        return recommendations, ordered_gaps

    # ------------------------------------------------------------------
    # Orchestration
    # ------------------------------------------------------------------
    def decide(
        self,
        student_id: uuid.UUID,
        topics: Sequence[TopicInfo],
        assessments: Sequence[AssessmentInfo],
        answers: Sequence[AnswerEvidence],
        attempts: Sequence[AttemptEvidence],
        now: datetime | None = None,
    ) -> AdaptiveDecision:
        """Evaluate mastery, difficulty, remediation, pacing and recommendations."""
        now_utc = _to_utc(now) if now is not None else datetime.now(UTC)
        p = self._policy

        topics_sorted = sorted(
            topics, key=lambda t: (str(t.course_id), t.position, str(t.id))
        )
        by_course: dict[uuid.UUID, list[TopicInfo]] = defaultdict(list)
        for topic in topics_sorted:
            by_course[topic.course_id].append(topic)

        answers_by_topic: dict[uuid.UUID, list[AnswerEvidence]] = defaultdict(list)
        for answer in answers:
            if answer.topic_id is not None:
                answers_by_topic[answer.topic_id].append(answer)
        attempts_by_topic: dict[uuid.UUID, list[AttemptEvidence]] = defaultdict(list)
        for attempt in attempts:
            if attempt.topic_id is not None:
                attempts_by_topic[attempt.topic_id].append(attempt)
        assessments_by_topic: dict[uuid.UUID, list[AssessmentInfo]] = defaultdict(list)
        for assessment in assessments:
            if assessment.lesson_id is not None:
                assessments_by_topic[assessment.lesson_id].append(assessment)
        practice_by_topic: dict[uuid.UUID, AssessmentInfo] = {}
        for topic_id, items in assessments_by_topic.items():
            chosen = self._practice_assessment(items)
            if chosen is not None:
                practice_by_topic[topic_id] = chosen

        # Per-topic mastery (prerequisite = previous lesson in the same course).
        states_by_course: dict[uuid.UUID, list[tuple[TopicInfo, TopicMastery]]] = {}
        states: list[TopicMastery] = []
        for course_id, course_topics in by_course.items():
            ordered_states: list[tuple[TopicInfo, TopicMastery]] = []
            prerequisite: TopicInfo | None = None
            for topic in course_topics:
                state = self._topic_state(
                    topic,
                    prerequisite,
                    answers_by_topic.get(topic.id, []),
                    attempts_by_topic.get(topic.id, []),
                    now_utc,
                )
                ordered_states.append((topic, state))
                states.append(state)
                prerequisite = topic
            states_by_course[course_id] = ordered_states

        # Remediation plans (need the prerequisite's state, computed above).
        plans: dict[uuid.UUID, RemediationPlan] = {}
        for ordered_states in states_by_course.values():
            for index, (topic, state) in enumerate(ordered_states):
                prereq_info, prereq_state = (
                    ordered_states[index - 1] if index > 0 else (None, None)
                )
                plan = self._plan_remediation(
                    state, prereq_info, prereq_state, practice_by_topic.get(topic.id)
                )
                if plan is not None:
                    plans[topic.id] = plan

        pacing = self._evaluate_pacing(states, topics_sorted, answers, attempts)
        recommendations, gaps = self._build_recommendations(
            states_by_course, plans, practice_by_topic, now_utc
        )

        assessed = [s for s in states if s.mastery_level in _ASSESSED_LEVELS]
        average = (
            round(sum(s.mastery_score or 0.0 for s in assessed) / len(assessed), 4)
            if assessed
            else None
        )
        weak = sorted(
            (s for s in states if s.mastery_level in _WEAK_LEVELS),
            key=lambda s: (s.mastery_score or 0.0, s.topic_title),
        )
        strong = [s.topic_id for s in states if s.mastery_level in _STRONG_LEVELS]
        has_data = bool(answers) or any(t.is_accessed for t in topics_sorted)

        if not has_data:
            status = AdaptiveLearningStatus.NO_DATA
        elif plans:
            status = AdaptiveLearningStatus.NEEDS_SUPPORT
        elif average is None:
            status = AdaptiveLearningStatus.IN_PROGRESS
        elif average >= p.proficient_below:
            status = AdaptiveLearningStatus.ADVANCING
        elif average >= p.developing_below:
            status = AdaptiveLearningStatus.ON_TRACK
        else:
            status = AdaptiveLearningStatus.IN_PROGRESS

        return AdaptiveDecision(
            student_id=student_id,
            generated_at=now_utc,
            engine_version=ENGINE_VERSION,
            status=status,
            has_data=has_data,
            mastery_summary=MasterySummary(
                average_mastery=average,
                assessed_topics=len(assessed),
                total_topics=len(states),
                weak_topic_ids=[s.topic_id for s in weak],
                strong_topic_ids=strong,
            ),
            topics=states,
            weak_topics=weak,
            pacing=pacing,
            remediation_plans=list(plans.values()),
            recommendations=recommendations,
            content_gaps=gaps,
        )
