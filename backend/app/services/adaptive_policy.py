"""Domain policy holding every tunable threshold of the Adaptive Learning Engine.

Thresholds live here (not scattered through service code) so behaviour is explicit,
validated, injectable, and provable through tests.
"""

from dataclasses import dataclass, field

from backend.app.models.assessment import QuestionDifficulty


def _default_difficulty_weights() -> dict[str, float]:
    return {
        QuestionDifficulty.EASY.value: 1.0,
        QuestionDifficulty.MEDIUM.value: 1.5,
        QuestionDifficulty.HARD.value: 2.0,
    }


@dataclass(frozen=True, slots=True)
class AdaptivePolicy:
    """Immutable, validated configuration for adaptive decisions."""

    # --- Mastery estimation -------------------------------------------------
    #: Weight multiplier per question difficulty (harder evidence counts more).
    difficulty_weights: dict[str, float] = field(
        default_factory=_default_difficulty_weights
    )
    #: Days after which an observation's influence is halved (recency decay).
    recency_half_life_days: float = 30.0
    #: Mastery assumed before evidence (Bayesian prior) and its pseudo-weight.
    prior_mastery: float = 0.5
    prior_weight: float = 3.0
    #: Minimum graded answers before a qualitative mastery level is asserted.
    min_evidence_answers: int = 3

    # --- Mastery bands (score upper bounds, exclusive) -----------------------
    struggling_below: float = 0.40
    developing_below: float = 0.65
    proficient_below: float = 0.85

    # --- Trend & streak detection -------------------------------------------
    recent_window_answers: int = 5
    trend_min_answers: int = 6
    trend_delta: float = 0.15
    repeated_incorrect_streak: int = 3
    repeated_failure_attempts: int = 2

    # --- Difficulty adaptation ----------------------------------------------
    easy_band_below: float = 0.45
    hard_band_at_or_above: float = 0.75
    promotion_recent_accuracy: float = 0.80
    cold_start_difficulty: str = QuestionDifficulty.MEDIUM.value

    # --- Pacing -------------------------------------------------------------
    pacing_min_answers: int = 5
    pacing_slow_mastery: float = 0.45
    pacing_fast_mastery: float = 0.80
    pacing_accuracy_floor: float = 0.60
    slow_time_ratio: float = 0.90
    fast_time_ratio: float = 0.50

    # --- Recommendations ----------------------------------------------------
    max_recommendations: int = 10
    sequence_recommendation_confidence: float = 0.60

    def __post_init__(self) -> None:
        if not 0.0 < self.struggling_below < self.developing_below:
            raise ValueError("Mastery bands must satisfy 0 < struggling < developing")
        if not self.developing_below < self.proficient_below <= 1.0:
            raise ValueError("Mastery bands must satisfy developing < proficient <= 1")
        if not 0.0 < self.easy_band_below < self.hard_band_at_or_above <= 1.0:
            raise ValueError("Difficulty bands must satisfy 0 < easy < hard <= 1")
        if not 0.0 <= self.prior_mastery <= 1.0:
            raise ValueError("prior_mastery must be within [0, 1]")
        if self.prior_weight <= 0 or self.recency_half_life_days <= 0:
            raise ValueError("prior_weight and recency_half_life_days must be > 0")
        if self.min_evidence_answers < 1 or self.recent_window_answers < 1:
            raise ValueError("Evidence and window sizes must be >= 1")
        if self.max_recommendations < 1:
            raise ValueError("max_recommendations must be >= 1")
        valid = {d.value for d in QuestionDifficulty}
        if self.cold_start_difficulty not in valid:
            raise ValueError("cold_start_difficulty must be a QuestionDifficulty")
        if set(self.difficulty_weights) != valid or any(
            w <= 0 for w in self.difficulty_weights.values()
        ):
            raise ValueError(
                "difficulty_weights must define a positive weight per level"
            )
