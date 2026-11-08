"""Learning Analytics Service calculating descriptive metrics from student data."""

import statistics
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import ForbiddenError, NotFoundError
from backend.app.models.assessment import AttemptStatus
from backend.app.models.auth import SystemRole, User
from backend.app.repositories.analytics_repository import AnalyticsRepository
from backend.app.schemas.analytics import (
    AccuracyAnalytics,
    AssessmentAccuracyItem,
    AssessmentResponseTimeItem,
    CourseEngagementItem,
    CourseMasteryItem,
    DailyActivityItem,
    EngagementAnalytics,
    MasteryAnalytics,
    ResponseTimeAnalytics,
    ScoreAnalytics,
    ScoreTrendItem,
    StudentAnalyticsOverviewResponse,
    StudentCourseAnalyticsResponse,
    TimeRangeFilter,
)


class AnalyticsService:
    """Service orchestrating learning data aggregation and analytics computation."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = AnalyticsRepository(session)

    @staticmethod
    def _normalize_dt(dt: datetime) -> datetime:
        """Ensure datetime is timezone-aware in UTC for safe comparison."""
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    @staticmethod
    def _get_since_cutoff(time_range: str) -> datetime | None:
        """Resolve optional UTC start timestamp based on time range string."""
        now = datetime.now(UTC)
        if time_range == TimeRangeFilter.DAYS_7.value:
            return now - timedelta(days=7)
        if time_range == TimeRangeFilter.DAYS_30.value:
            return now - timedelta(days=30)
        if time_range == TimeRangeFilter.DAYS_90.value:
            return now - timedelta(days=90)
        return None

    @staticmethod
    def _compute_streak_days(active_date_strings: set[str]) -> int:
        """Compute consecutive active learning days leading up to today/yesterday."""
        if not active_date_strings:
            return 0

        today = datetime.now(UTC).date()
        today_str = today.strftime("%Y-%m-%d")
        yesterday_str = (today - timedelta(days=1)).strftime("%Y-%m-%d")

        # Determine streak anchor: start from today if active today, else from yesterday
        if today_str in active_date_strings:
            check_date = today
        elif yesterday_str in active_date_strings:
            check_date = today - timedelta(days=1)
        else:
            return 0

        streak = 0
        while check_date.strftime("%Y-%m-%d") in active_date_strings:
            streak += 1
            check_date -= timedelta(days=1)

        return streak

    async def get_student_overview_analytics(
        self,
        current_user: User,
        time_range: str = "all",
    ) -> StudentAnalyticsOverviewResponse:
        """Aggregate comprehensive learning analytics for the authenticated student."""
        since = self._get_since_cutoff(time_range)
        student_id = current_user.id

        # 1. Fetch student enrollments and enrolled courses
        enrollments = await self._repo.get_student_active_enrollments(student_id)
        enrolled_courses = [
            e.class_.course
            for e in enrollments
            if e.class_ is not None and e.class_.course is not None
        ]
        # Deduplicate courses if student is enrolled in multiple classes of same course
        unique_courses_map = {c.id: c for c in enrolled_courses}
        course_ids = list(unique_courses_map.keys())

        # 2. Fetch all lesson progress and assessment attempts in the time window
        lesson_progress = await self._repo.get_student_lesson_progress(
            student_id=student_id, since=since
        )
        attempts = await self._repo.get_student_assessment_attempts(
            student_id=student_id, since=since
        )

        # 3. Fetch published lessons and assessments for enrolled courses
        published_lessons = await self._repo.get_published_lessons_for_courses(
            course_ids
        )
        published_assessments = await self._repo.get_published_assessments_for_courses(
            course_ids
        )

        # ----------------------------------------------------------------------
        # Dimension 1: Score Analytics
        # ----------------------------------------------------------------------
        completed_results = [
            (att, att.result)
            for att in attempts
            if att.result is not None and att.status == AttemptStatus.GRADED.value
        ]

        if completed_results:
            percentages = [res.percentage for _, res in completed_results]
            passed_count = sum(1 for _, res in completed_results if res.passed)
            avg_score = round(sum(percentages) / len(percentages), 2)
            pass_rate = round((passed_count / len(completed_results)) * 100, 2)
            highest_score = round(max(percentages), 2)
            lowest_score = round(min(percentages), 2)
            score_trend = [
                ScoreTrendItem(
                    assessment_id=att.assessment_id,
                    assessment_title=(
                        att.assessment.title
                        if att.assessment
                        else "Archived Assessment"
                    ),
                    course_id=(att.assessment.course_id if att.assessment else None),
                    score_percentage=round(res.percentage, 2),
                    passed=res.passed,
                    graded_at=res.graded_at,
                )
                for att, res in completed_results
            ]
        else:
            avg_score = None
            pass_rate = None
            highest_score = None
            lowest_score = None
            score_trend = []

        score_analytics = ScoreAnalytics(
            average_score=avg_score,
            total_assessments_taken=len(completed_results),
            assessments_passed=sum(1 for _, res in completed_results if res.passed),
            pass_rate=pass_rate,
            highest_score=highest_score,
            lowest_score=lowest_score,
            score_trend=score_trend,
        )

        # ----------------------------------------------------------------------
        # Dimension 2: Accuracy Analytics
        # ----------------------------------------------------------------------
        total_correct = sum(res.correct_count for _, res in completed_results)
        total_incorrect = sum(res.incorrect_count for _, res in completed_results)
        total_evaluated = total_correct + total_incorrect
        overall_accuracy = (
            round((total_correct / total_evaluated) * 100, 2)
            if total_evaluated > 0
            else None
        )

        accuracy_by_assessment = [
            AssessmentAccuracyItem(
                assessment_id=att.assessment_id,
                assessment_title=(
                    att.assessment.title if att.assessment else "Assessment"
                ),
                correct_count=res.correct_count,
                incorrect_count=res.incorrect_count,
                accuracy_percentage=(
                    round(
                        (res.correct_count / (res.correct_count + res.incorrect_count))
                        * 100,
                        2,
                    )
                    if (res.correct_count + res.incorrect_count) > 0
                    else None
                ),
                graded_at=res.graded_at,
            )
            for att, res in completed_results
        ]

        accuracy_analytics = AccuracyAnalytics(
            overall_accuracy=overall_accuracy,
            total_questions_evaluated=total_evaluated,
            total_correct_answers=total_correct,
            total_incorrect_answers=total_incorrect,
            accuracy_by_assessment=accuracy_by_assessment,
        )

        # ----------------------------------------------------------------------
        # Dimension 3: Response Time Analytics
        # ----------------------------------------------------------------------
        timed_attempts = [
            (att, att.submitted_at)
            for att in attempts
            if att.submitted_at is not None
            and att.submitted_at >= att.started_at
            and att.status
            in [AttemptStatus.SUBMITTED.value, AttemptStatus.GRADED.value]
        ]

        if timed_attempts:
            durations = [
                (sub_at - att.started_at).total_seconds()
                for att, sub_at in timed_attempts
            ]
            avg_duration = round(sum(durations) / len(durations), 1)
            med_duration = round(statistics.median(durations), 1)
            fastest_dur = round(min(durations), 1)
            slowest_dur = round(max(durations), 1)
            response_time_items = [
                AssessmentResponseTimeItem(
                    assessment_id=att.assessment_id,
                    assessment_title=(
                        att.assessment.title if att.assessment else "Assessment"
                    ),
                    duration_seconds=round(
                        (sub_at - att.started_at).total_seconds(), 1
                    ),
                    time_limit_minutes=(
                        att.assessment.time_limit_minutes if att.assessment else None
                    ),
                    submitted_at=sub_at,
                )
                for att, sub_at in timed_attempts
            ]
        else:
            avg_duration = None
            med_duration = None
            fastest_dur = None
            slowest_dur = None
            response_time_items = []

        response_time_analytics = ResponseTimeAnalytics(
            average_response_time_seconds=avg_duration,
            median_response_time_seconds=med_duration,
            fastest_response_time_seconds=fastest_dur,
            slowest_response_time_seconds=slowest_dur,
            response_time_by_assessment=response_time_items,
        )

        # ----------------------------------------------------------------------
        # Dimension 4: Mastery Analytics
        # ----------------------------------------------------------------------
        course_breakdown: list[CourseMasteryItem] = []
        for c_id, course_obj in unique_courses_map.items():
            c_lessons = [
                lesson_item
                for lesson_item in published_lessons
                if lesson_item.course_id == c_id
            ]
            c_assessments = [a for a in published_assessments if a.course_id == c_id]
            c_progress = [p for p in lesson_progress if p.course_id == c_id]
            c_completed_lessons = sum(1 for p in c_progress if p.is_completed)

            lesson_comp_rate = (
                round((c_completed_lessons / len(c_lessons)) * 100, 2)
                if c_lessons
                else 0.0
            )

            # Check passed assessments in this course
            c_passed_assessments = {
                att.assessment_id
                for att, res in completed_results
                if att.assessment is not None
                and att.assessment.course_id == c_id
                and res.passed
            }
            passed_ass_count = len(c_passed_assessments)
            ass_pass_rate = (
                round((passed_ass_count / len(c_assessments)) * 100, 2)
                if c_assessments
                else None
            )

            # Combined mastery computation
            if c_lessons and c_assessments:
                mastery_pct = round(
                    (lesson_comp_rate * 0.5) + ((ass_pass_rate or 0.0) * 0.5), 2
                )
            elif c_lessons:
                mastery_pct = lesson_comp_rate
            elif c_assessments:
                mastery_pct = ass_pass_rate or 0.0
            else:
                mastery_pct = 0.0

            if mastery_pct >= 90.0:
                level = "MASTERED"
            elif mastery_pct >= 80.0:
                level = "PROFICIENT"
            elif mastery_pct >= 50.0:
                level = "COMPETENT"
            elif mastery_pct > 0.0:
                level = "BEGINNER"
            else:
                level = "NOT_STARTED"

            course_breakdown.append(
                CourseMasteryItem(
                    course_id=c_id,
                    course_title=course_obj.title,
                    total_lessons=len(c_lessons),
                    completed_lessons=c_completed_lessons,
                    lesson_completion_rate=lesson_comp_rate,
                    total_assessments=len(c_assessments),
                    passed_assessments=passed_ass_count,
                    assessment_pass_rate=ass_pass_rate,
                    mastery_percentage=mastery_pct,
                    mastery_level=level,
                )
            )

        if course_breakdown:
            avg_mastery = round(
                sum(c.mastery_percentage for c in course_breakdown)
                / len(course_breakdown),
                2,
            )
        else:
            avg_mastery = None

        mastery_analytics = MasteryAnalytics(
            average_mastery_percentage=avg_mastery,
            courses_mastered_count=sum(
                1 for c in course_breakdown if c.mastery_percentage >= 90.0
            ),
            courses_in_progress_count=sum(
                1 for c in course_breakdown if 0.0 < c.mastery_percentage < 90.0
            ),
            course_breakdown=course_breakdown,
        )

        # ----------------------------------------------------------------------
        # Dimension 5: Engagement Analytics
        # ----------------------------------------------------------------------
        total_lessons_completed = sum(1 for p in lesson_progress if p.is_completed)
        total_lessons_accessed = len(lesson_progress)
        total_attempts = len(attempts)

        active_dates: set[str] = set()
        activity_by_date: dict[str, dict[str, int]] = {}

        for p in lesson_progress:
            d_str = p.last_accessed_at.strftime("%Y-%m-%d")
            active_dates.add(d_str)
            activity_by_date.setdefault(d_str, {"lessons": 0, "assessments": 0})[
                "lessons"
            ] += 1

        for att in attempts:
            d_str = att.started_at.strftime("%Y-%m-%d")
            active_dates.add(d_str)
            activity_by_date.setdefault(d_str, {"lessons": 0, "assessments": 0})[
                "assessments"
            ] += 1

        active_days_count = len(active_dates)
        current_streak = self._compute_streak_days(active_dates)

        # Activity counts in rolling 7d and 30d
        now_dt = datetime.now(UTC)
        cutoff_7d = now_dt - timedelta(days=7)
        cutoff_30d = now_dt - timedelta(days=30)

        recent_7d = sum(
            1
            for p in lesson_progress
            if self._normalize_dt(p.last_accessed_at) >= cutoff_7d
        ) + sum(
            1 for att in attempts if self._normalize_dt(att.started_at) >= cutoff_7d
        )

        recent_30d = sum(
            1
            for p in lesson_progress
            if self._normalize_dt(p.last_accessed_at) >= cutoff_30d
        ) + sum(
            1 for att in attempts if self._normalize_dt(att.started_at) >= cutoff_30d
        )

        # Generate chronological daily activity items for the last 14 days
        daily_trend: list[DailyActivityItem] = []
        for i in range(13, -1, -1):
            day_obj = (now_dt - timedelta(days=i)).date()
            day_str = day_obj.strftime("%Y-%m-%d")
            day_data = activity_by_date.get(day_str, {"lessons": 0, "assessments": 0})
            daily_trend.append(
                DailyActivityItem(
                    date=day_str,
                    lessons_accessed=day_data["lessons"],
                    assessments_attempted=day_data["assessments"],
                    total_interactions=day_data["lessons"] + day_data["assessments"],
                )
            )

        engagement_analytics = EngagementAnalytics(
            total_lessons_completed=total_lessons_completed,
            total_lessons_accessed=total_lessons_accessed,
            total_assessment_attempts=total_attempts,
            active_learning_days_count=active_days_count,
            current_streak_days=current_streak,
            recent_activity_count_7d=recent_7d,
            recent_activity_count_30d=recent_30d,
            daily_activity_trend=daily_trend,
        )

        has_data = (total_lessons_accessed > 0) or (total_attempts > 0)

        return StudentAnalyticsOverviewResponse(
            student_id=student_id,
            time_range=time_range,
            has_data=has_data,
            score=score_analytics,
            accuracy=accuracy_analytics,
            response_time=response_time_analytics,
            mastery=mastery_analytics,
            engagement=engagement_analytics,
        )

    async def get_student_course_analytics(
        self,
        course_id: uuid.UUID,
        current_user: User,
        time_range: str = "all",
    ) -> StudentCourseAnalyticsResponse:
        """Aggregate course-specific analytics for the authenticated student."""
        student_id = current_user.id
        course = await self._repo.get_course_by_id(course_id)
        if course is None:
            raise NotFoundError(f"Course with ID {course_id} not found")

        # Authorization: Student must be enrolled in course (or be admin/course creator)
        is_enrolled = await self._repo.is_student_enrolled_in_course(
            student_id=student_id, course_id=course_id
        )
        is_admin = any(r.name == SystemRole.ADMIN.value for r in current_user.roles)
        is_course_owner = course.creator_id == current_user.id
        if not is_enrolled and not is_admin and not is_course_owner:
            raise ForbiddenError(
                message="You do not have access to analytics for this course",
                code="FORBIDDEN_COURSE_ANALYTICS",
            )

        since = self._get_since_cutoff(time_range)

        # Fetch progress and attempts scoped to course_id
        lesson_progress = await self._repo.get_student_lesson_progress(
            student_id=student_id, course_id=course_id, since=since
        )
        attempts = await self._repo.get_student_assessment_attempts(
            student_id=student_id, course_id=course_id, since=since
        )

        published_lessons = await self._repo.get_published_lessons_for_courses(
            [course_id]
        )
        published_assessments = await self._repo.get_published_assessments_for_courses(
            [course_id]
        )

        # ----------------------------------------------------------------------
        # Score Analytics
        # ----------------------------------------------------------------------
        completed_results = [
            (att, att.result)
            for att in attempts
            if att.result is not None and att.status == AttemptStatus.GRADED.value
        ]

        if completed_results:
            percentages = [res.percentage for _, res in completed_results]
            passed_count = sum(1 for _, res in completed_results if res.passed)
            avg_score = round(sum(percentages) / len(percentages), 2)
            pass_rate = round((passed_count / len(completed_results)) * 100, 2)
            highest_score = round(max(percentages), 2)
            lowest_score = round(min(percentages), 2)
            score_trend = [
                ScoreTrendItem(
                    assessment_id=att.assessment_id,
                    assessment_title=(
                        att.assessment.title if att.assessment else "Assessment"
                    ),
                    course_id=course_id,
                    score_percentage=round(res.percentage, 2),
                    passed=res.passed,
                    graded_at=res.graded_at,
                )
                for att, res in completed_results
            ]
        else:
            avg_score = None
            pass_rate = None
            highest_score = None
            lowest_score = None
            score_trend = []

        score_analytics = ScoreAnalytics(
            average_score=avg_score,
            total_assessments_taken=len(completed_results),
            assessments_passed=sum(1 for _, res in completed_results if res.passed),
            pass_rate=pass_rate,
            highest_score=highest_score,
            lowest_score=lowest_score,
            score_trend=score_trend,
        )

        # ----------------------------------------------------------------------
        # Accuracy Analytics
        # ----------------------------------------------------------------------
        total_correct = sum(res.correct_count for _, res in completed_results)
        total_incorrect = sum(res.incorrect_count for _, res in completed_results)
        total_evaluated = total_correct + total_incorrect
        overall_accuracy = (
            round((total_correct / total_evaluated) * 100, 2)
            if total_evaluated > 0
            else None
        )

        accuracy_by_assessment = [
            AssessmentAccuracyItem(
                assessment_id=att.assessment_id,
                assessment_title=(
                    att.assessment.title if att.assessment else "Assessment"
                ),
                correct_count=res.correct_count,
                incorrect_count=res.incorrect_count,
                accuracy_percentage=(
                    round(
                        (res.correct_count / (res.correct_count + res.incorrect_count))
                        * 100,
                        2,
                    )
                    if (res.correct_count + res.incorrect_count) > 0
                    else None
                ),
                graded_at=res.graded_at,
            )
            for att, res in completed_results
        ]

        accuracy_analytics = AccuracyAnalytics(
            overall_accuracy=overall_accuracy,
            total_questions_evaluated=total_evaluated,
            total_correct_answers=total_correct,
            total_incorrect_answers=total_incorrect,
            accuracy_by_assessment=accuracy_by_assessment,
        )

        # ----------------------------------------------------------------------
        # Response Time Analytics
        # ----------------------------------------------------------------------
        timed_attempts = [
            (att, att.submitted_at)
            for att in attempts
            if att.submitted_at is not None
            and att.submitted_at >= att.started_at
            and att.status
            in [AttemptStatus.SUBMITTED.value, AttemptStatus.GRADED.value]
        ]

        if timed_attempts:
            durations = [
                (sub_at - att.started_at).total_seconds()
                for att, sub_at in timed_attempts
            ]
            avg_duration = round(sum(durations) / len(durations), 1)
            med_duration = round(statistics.median(durations), 1)
            fastest_dur = round(min(durations), 1)
            slowest_dur = round(max(durations), 1)
            response_time_items = [
                AssessmentResponseTimeItem(
                    assessment_id=att.assessment_id,
                    assessment_title=(
                        att.assessment.title if att.assessment else "Assessment"
                    ),
                    duration_seconds=round(
                        (sub_at - att.started_at).total_seconds(), 1
                    ),
                    time_limit_minutes=(
                        att.assessment.time_limit_minutes if att.assessment else None
                    ),
                    submitted_at=sub_at,
                )
                for att, sub_at in timed_attempts
            ]
        else:
            avg_duration = None
            med_duration = None
            fastest_dur = None
            slowest_dur = None
            response_time_items = []

        response_time_analytics = ResponseTimeAnalytics(
            average_response_time_seconds=avg_duration,
            median_response_time_seconds=med_duration,
            fastest_response_time_seconds=fastest_dur,
            slowest_response_time_seconds=slowest_dur,
            response_time_by_assessment=response_time_items,
        )

        # ----------------------------------------------------------------------
        # Course Mastery
        # ----------------------------------------------------------------------
        completed_lessons_count = sum(1 for p in lesson_progress if p.is_completed)
        lesson_comp_rate = (
            round((completed_lessons_count / len(published_lessons)) * 100, 2)
            if published_lessons
            else 0.0
        )

        passed_assessments = {
            att.assessment_id
            for att, res in completed_results
            if att.assessment_id
            and any(a.id == att.assessment_id for a in published_assessments)
            and res.passed
        }
        passed_ass_count = len(passed_assessments)
        ass_pass_rate = (
            round((passed_ass_count / len(published_assessments)) * 100, 2)
            if published_assessments
            else None
        )

        if published_lessons and published_assessments:
            mastery_pct = round(
                (lesson_comp_rate * 0.5) + ((ass_pass_rate or 0.0) * 0.5), 2
            )
        elif published_lessons:
            mastery_pct = lesson_comp_rate
        elif published_assessments:
            mastery_pct = ass_pass_rate or 0.0
        else:
            mastery_pct = 0.0

        if mastery_pct >= 90.0:
            level = "MASTERED"
        elif mastery_pct >= 80.0:
            level = "PROFICIENT"
        elif mastery_pct >= 50.0:
            level = "COMPETENT"
        elif mastery_pct > 0.0:
            level = "BEGINNER"
        else:
            level = "NOT_STARTED"

        mastery_item = CourseMasteryItem(
            course_id=course_id,
            course_title=course.title,
            total_lessons=len(published_lessons),
            completed_lessons=completed_lessons_count,
            lesson_completion_rate=lesson_comp_rate,
            total_assessments=len(published_assessments),
            passed_assessments=passed_ass_count,
            assessment_pass_rate=ass_pass_rate,
            mastery_percentage=mastery_pct,
            mastery_level=level,
        )

        # Course Engagement
        last_accessed = max(
            (self._normalize_dt(p.last_accessed_at) for p in lesson_progress),
            default=None,
        )
        last_attempt = max(
            (self._normalize_dt(att.started_at) for att in attempts),
            default=None,
        )
        timestamps = [t for t in [last_accessed, last_attempt] if t is not None]
        last_activity = max(timestamps) if timestamps else None

        engagement_item = CourseEngagementItem(
            course_id=course_id,
            course_title=course.title,
            lessons_completed=completed_lessons_count,
            total_lessons=len(published_lessons),
            last_activity_at=last_activity,
        )

        has_data = (len(lesson_progress) > 0) or (len(attempts) > 0)

        return StudentCourseAnalyticsResponse(
            course_id=course_id,
            course_title=course.title,
            time_range=time_range,
            has_data=has_data,
            score=score_analytics,
            accuracy=accuracy_analytics,
            response_time=response_time_analytics,
            mastery=mastery_item,
            engagement=engagement_item,
        )
