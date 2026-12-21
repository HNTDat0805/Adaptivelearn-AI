"""Repository layer for Phase 10 Teacher Intelligence.

Encapsulates database access for:
- Teacher class scoping and IDOR authorization
- Paginated student rosters with eager loading and search
- Set-based class metrics aggregation avoiding N+1 queries
- Alert lifecycle management with deduplication and coalescing
- Intervention recording and audit logging
- Live examination session monitoring queries
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.authorization import is_admin
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import ForbiddenError, NotFoundError
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentResult,
    AttemptStatus,
)
from backend.app.models.auth import User
from backend.app.models.classroom import ClassroomSession, ClassroomSessionStatus
from backend.app.models.course import (
    Class,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
)
from backend.app.models.monitoring import (
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationDataQuality,
    ObservationSignal,
    ObservationStatus,
    ProctorSignalMessage,
    SignalType,
)
from backend.app.models.teacher import (
    AlertSeverity,
    AlertStatus,
    TeacherAlert,
    TeacherIntervention,
)
from backend.app.services.exam_proctor_relay import exam_proctor_relay
from backend.app.services.monitoring.aggregator import EventAggregationService


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize a naive or timezone-aware datetime to a UTC-aware datetime."""
    if dt is None:
        return None
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class TeacherRepository:
    """Data access repository for Teacher Intelligence operations."""

    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self._session = session
        self._settings = settings or get_settings()

    # ==========================================================================
    # AUTHORIZATION & CLASS RESOLUTION
    # ==========================================================================

    async def verify_teacher_class_access(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> Class:
        """Verify that user is authorized to manage the specified class.

        Admins have platform-wide access; standard users (USER) must be the
        assigned class instructor (teacher_id).
        Raises NotFoundError if class does not exist.
        Raises ForbiddenError if user does not teach this class.
        """
        stmt = (
            select(Class)
            .where(Class.id == class_id)
            .options(selectinload(Class.course))
        )
        cls = await self._session.scalar(stmt)
        if not cls:
            raise NotFoundError(message=f"Class {class_id} not found")

        if not is_admin(user) and cls.teacher_id != user.id:
            raise ForbiddenError(
                message="You are not authorized to access this class",
                code="TEACHER_CLASS_ACCESS_DENIED",
            )
        return cls

    async def is_student_enrolled_in_class(
        self,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> bool:
        """Return True if student has an ACTIVE enrollment in class_id."""
        stmt = select(Enrollment.id).where(
            Enrollment.class_id == class_id,
            Enrollment.student_id == student_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        return (await self._session.scalar(stmt)) is not None

    async def get_teacher_classes(
        self,
        user: User,
    ) -> list[dict[str, Any]]:
        """Fetch all classes accessible to teacher with course info and count."""
        stmt = select(Class).options(selectinload(Class.course))
        if not is_admin(user):
            stmt = stmt.where(Class.teacher_id == user.id)
        stmt = stmt.order_by(Class.created_at.desc())

        classes = list((await self._session.scalars(stmt)).all())
        if not classes:
            return []

        # Count active enrollments per class in a single group query
        class_ids = [c.id for c in classes]
        count_stmt = (
            select(Enrollment.class_id, func.count(Enrollment.id))
            .where(
                Enrollment.class_id.in_(class_ids),
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
            .group_by(Enrollment.class_id)
        )
        counts: dict[uuid.UUID, int] = {
            row[0]: int(row[1])
            for row in (await self._session.execute(count_stmt)).all()
        }

        # Batch-load classroom sessions for all classes (active/upcoming/latest)
        sess_stmt = (
            select(ClassroomSession)
            .where(
                ClassroomSession.class_id.in_(class_ids),
                ClassroomSession.status != ClassroomSessionStatus.CANCELLED.value,
            )
            .order_by(ClassroomSession.created_at.desc())
        )
        sessions_by_class: dict[uuid.UUID, list[ClassroomSession]] = {}
        for cs in (await self._session.scalars(sess_stmt)).all():
            sessions_by_class.setdefault(cs.class_id, []).append(cs)

        def _pick_session(
            items: list[ClassroomSession],
        ) -> dict[str, Any] | None:
            if not items:
                return None
            priority = {
                ClassroomSessionStatus.LIVE.value: 0,
                ClassroomSessionStatus.LOBBY.value: 1,
                ClassroomSessionStatus.SCHEDULED.value: 2,
                ClassroomSessionStatus.ENDED.value: 3,
            }
            chosen = sorted(
                items,
                key=lambda s: (
                    priority.get(s.status, 9),
                    (
                        _ensure_utc(s.scheduled_start_at)
                        or _ensure_utc(s.started_at)
                        or _ensure_utc(s.created_at)
                        or datetime.min.replace(tzinfo=UTC)
                    ).timestamp()
                    * (1 if s.status == ClassroomSessionStatus.SCHEDULED.value else -1),
                ),
            )[0]
            return {
                "id": chosen.id,
                "title": chosen.title,
                "room_code": chosen.room_code,
                "status": chosen.status,
                "scheduled_start_at": chosen.scheduled_start_at,
                "started_at": chosen.started_at,
                "ended_at": chosen.ended_at,
            }

        results = []
        for c in classes:
            results.append(
                {
                    "id": c.id,
                    "name": c.name,
                    "description": c.description,
                    "course_id": c.course_id,
                    "course_title": c.course.title if c.course else "Unknown Course",
                    "status": c.status,
                    "student_count": counts.get(c.id, 0),
                    "next_or_active_session": _pick_session(
                        sessions_by_class.get(c.id, [])
                    ),
                }
            )
        return results

    # ==========================================================================
    # DASHBOARD SUMMARY AGGREGATION
    # ==========================================================================

    async def get_class_dashboard_summary(
        self,
        class_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Aggregate high-level operational metrics for a teaching cohort."""
        cls_stmt = (
            select(Class)
            .where(Class.id == class_id)
            .options(selectinload(Class.course))
        )
        target_class = await self._session.scalar(cls_stmt)
        if not target_class:
            raise NotFoundError(message=f"Class {class_id} not found")

        course_id = target_class.course_id
        now = datetime.now(UTC)
        cutoff_24h = now - timedelta(hours=self._settings.TEACHER_LEARNING_ACTIVE_HOURS)
        cutoff_7d = now - timedelta(
            days=self._settings.TEACHER_INACTIVITY_THRESHOLD_DAYS
        )

        # 1. Total enrolled students
        enrollment_stmt = select(Enrollment.student_id).where(
            Enrollment.class_id == class_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        student_ids = list((await self._session.scalars(enrollment_stmt)).all())
        total_students = len(student_ids)

        if total_students == 0:
            return {
                "class_id": class_id,
                "class_name": target_class.name,
                "course_id": course_id,
                "course_title": target_class.course.title
                if target_class.course
                else "",
                "total_students": 0,
                "active_students": 0,
                "currently_learning_students": 0,
                "inactive_students": 0,
                "students_requiring_attention": 0,
                "average_progress_percent": 0.0,
                "average_assessment_score": 0.0,
                "average_accuracy_percent": 0.0,
                "active_alerts_count": 0,
                "critical_alerts_count": 0,
                "mastery_distribution": {
                    "Beginner": 0,
                    "Intermediate": 0,
                    "Advanced": 0,
                },
            }

        # 2. Activity metrics across student progress records
        # Students active in last 24h
        learning_stmt = select(
            func.count(func.distinct(LessonProgress.student_id))
        ).where(
            LessonProgress.student_id.in_(student_ids),
            LessonProgress.course_id == course_id,
            LessonProgress.last_accessed_at >= cutoff_24h,
        )
        currently_learning = (await self._session.scalar(learning_stmt)) or 0

        # Students active in last 7d
        active_stmt = select(
            func.count(func.distinct(LessonProgress.student_id))
        ).where(
            LessonProgress.student_id.in_(student_ids),
            LessonProgress.course_id == course_id,
            LessonProgress.last_accessed_at >= cutoff_7d,
        )
        active_students = (await self._session.scalar(active_stmt)) or 0
        inactive_students = max(0, total_students - active_students)

        # 3. Average course progress %
        total_lessons_stmt = select(func.count(Lesson.id)).where(
            Lesson.course_id == course_id
        )
        total_lessons = (await self._session.scalar(total_lessons_stmt)) or 0
        avg_progress = 0.0
        if total_lessons > 0 and total_students > 0:
            completed_stmt = select(func.count(LessonProgress.id)).where(
                LessonProgress.student_id.in_(student_ids),
                LessonProgress.course_id == course_id,
                LessonProgress.is_completed.is_(True),
            )
            total_completed = (await self._session.scalar(completed_stmt)) or 0
            avg_progress = (total_completed / (total_students * total_lessons)) * 100.0

        # 4. Average assessment score and accuracy for course assessments
        assessment_ids_stmt = select(Assessment.id).where(
            Assessment.course_id == course_id
        )
        assessment_ids = list((await self._session.scalars(assessment_ids_stmt)).all())

        avg_score = 0.0
        avg_accuracy = 0.0
        if assessment_ids:
            results_stmt = (
                select(
                    func.avg(AssessmentResult.total_score),
                    func.avg(AssessmentResult.percentage),
                )
                .join(
                    AssessmentAttempt,
                    AssessmentResult.attempt_id == AssessmentAttempt.id,
                )
                .where(
                    AssessmentAttempt.student_id.in_(student_ids),
                    AssessmentAttempt.assessment_id.in_(assessment_ids),
                )
            )
            score_row = (await self._session.execute(results_stmt)).first()
            if score_row:
                avg_score = float(score_row[0] or 0.0)
                avg_accuracy = float(score_row[1] or 0.0)

        # 5. Alert counts
        alerts_stmt = select(
            func.count(TeacherAlert.id),
            func.count(
                case((TeacherAlert.severity == AlertSeverity.CRITICAL.value, 1))
            ),
            func.count(func.distinct(TeacherAlert.student_id)),
        ).where(
            TeacherAlert.class_id == class_id,
            TeacherAlert.status.in_(
                [AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]
            ),
        )
        alert_row = (await self._session.execute(alerts_stmt)).first()
        active_alerts_count = alert_row[0] if alert_row else 0
        critical_alerts_count = alert_row[1] if alert_row else 0
        students_with_alerts = alert_row[2] if alert_row else 0

        # Students requiring attention = students with active alerts or accuracy < 60
        attention_count = max(
            students_with_alerts, 1 if avg_accuracy > 0 and avg_accuracy < 60.0 else 0
        )

        # 6. Mastery distribution heuristic based on individual student accuracy
        student_accuracies: dict[uuid.UUID, float] = {}
        if assessment_ids:
            student_accuracy_stmt = (
                select(
                    AssessmentAttempt.student_id,
                    func.avg(AssessmentResult.percentage),
                )
                .join(
                    AssessmentResult,
                    AssessmentResult.attempt_id == AssessmentAttempt.id,
                )
                .where(
                    AssessmentAttempt.student_id.in_(student_ids),
                    AssessmentAttempt.assessment_id.in_(assessment_ids),
                )
                .group_by(AssessmentAttempt.student_id)
            )
            student_accuracies = {
                row[0]: float(row[1] or 0.0)
                for row in (await self._session.execute(student_accuracy_stmt)).all()
            }

        mastery_dist = {"Beginner": 0, "Intermediate": 0, "Advanced": 0}
        for sid in student_ids:
            acc = student_accuracies.get(sid)
            if (
                acc is None
                or acc < self._settings.TEACHER_MASTERY_INTERMEDIATE_THRESHOLD
            ):
                mastery_dist["Beginner"] += 1
            elif acc >= self._settings.TEACHER_MASTERY_ADVANCED_THRESHOLD:
                mastery_dist["Advanced"] += 1
            else:
                mastery_dist["Intermediate"] += 1

        return {
            "class_id": class_id,
            "class_name": target_class.name,
            "course_id": course_id,
            "course_title": target_class.course.title if target_class.course else "",
            "total_students": total_students,
            "active_students": active_students,
            "currently_learning_students": currently_learning,
            "inactive_students": inactive_students,
            "students_requiring_attention": min(
                total_students, max(attention_count, mastery_dist["Beginner"])
            ),
            "average_progress_percent": round(float(avg_progress), 1),
            "average_assessment_score": round(float(avg_score), 1),
            "average_accuracy_percent": round(float(avg_accuracy), 1),
            "active_alerts_count": active_alerts_count,
            "critical_alerts_count": critical_alerts_count,
            "mastery_distribution": mastery_dist,
        }

    # ==========================================================================
    # STUDENT ROSTER OVERVIEW (PAGINATED)
    # ==========================================================================

    async def get_class_students_paginated(
        self,
        class_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch paginated student status list for a class with progress and scores."""
        target_class = await self._session.scalar(
            select(Class).where(Class.id == class_id)
        )
        if not target_class:
            raise NotFoundError(message=f"Class {class_id} not found")

        course_id = target_class.course_id

        # Total lessons in course
        total_lessons = (
            await self._session.scalar(
                select(func.count(Lesson.id)).where(
                    Lesson.course_id == course_id,
                    Lesson.status == LessonStatus.PUBLISHED.value,
                )
            )
        ) or 0

        # Course assessments
        assessment_ids = list(
            (
                await self._session.scalars(
                    select(Assessment.id).where(Assessment.course_id == course_id)
                )
            ).all()
        )

        # Base query for enrolled students
        base_query = (
            select(User)
            .join(Enrollment, Enrollment.student_id == User.id)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        )

        if search and search.strip():
            term = f"%{search.strip()}%"
            base_query = base_query.where(
                or_(User.full_name.ilike(term), User.email.ilike(term))
            )

        # Count total
        count_stmt = select(func.count()).select_from(base_query.subquery())
        total_count = (await self._session.scalar(count_stmt)) or 0

        # Pagination
        offset = (page - 1) * page_size
        users = list(
            (
                await self._session.scalars(
                    base_query.order_by(User.full_name.asc())
                    .offset(offset)
                    .limit(page_size)
                )
            ).all()
        )

        if not users:
            return [], total_count

        user_ids = [u.id for u in users]
        now = datetime.now(UTC)
        cutoff_24h = now - timedelta(hours=self._settings.TEACHER_LEARNING_ACTIVE_HOURS)
        cutoff_7d = now - timedelta(
            days=self._settings.TEACHER_INACTIVITY_THRESHOLD_DAYS
        )

        # Query progress aggregated per student
        progress_stmt = (
            select(
                LessonProgress.student_id,
                func.coalesce(
                    func.sum(case((LessonProgress.is_completed.is_(True), 1), else_=0)),
                    0,
                ),
                func.coalesce(func.max(LessonProgress.last_accessed_at), None),
            )
            .where(
                LessonProgress.student_id.in_(user_ids),
                LessonProgress.course_id == course_id,
            )
            .group_by(LessonProgress.student_id)
        )
        progress_data = {
            row[0]: {"completed": row[1], "last_activity": row[2]}
            for row in (await self._session.execute(progress_stmt)).all()
        }

        # Query assessment accuracy per student
        score_data: dict[uuid.UUID, dict[str, float]] = {}
        if assessment_ids:
            score_stmt = (
                select(
                    AssessmentAttempt.student_id,
                    func.avg(AssessmentResult.total_score),
                    func.avg(AssessmentResult.percentage),
                )
                .join(
                    AssessmentResult,
                    AssessmentResult.attempt_id == AssessmentAttempt.id,
                )
                .where(
                    AssessmentAttempt.student_id.in_(user_ids),
                    AssessmentAttempt.assessment_id.in_(assessment_ids),
                )
                .group_by(AssessmentAttempt.student_id)
            )
            for row in (await self._session.execute(score_stmt)).all():
                score_data[row[0]] = {
                    "avg_score": float(row[1] or 0.0),
                    "accuracy": float(row[2] or 0.0),
                }

        # Query active alerts count per student
        alerts_stmt = (
            select(
                TeacherAlert.student_id,
                func.count(TeacherAlert.id),
                func.count(
                    case((TeacherAlert.severity == AlertSeverity.CRITICAL.value, 1))
                ),
            )
            .where(
                TeacherAlert.class_id == class_id,
                TeacherAlert.student_id.in_(user_ids),
                TeacherAlert.status == AlertStatus.ACTIVE.value,
            )
            .group_by(TeacherAlert.student_id)
        )
        alerts_data = {
            row[0]: {"count": row[1], "has_critical": row[2] > 0}
            for row in (await self._session.execute(alerts_stmt)).all()
        }

        # Query recent monitoring session anomalies if any
        monitoring_stmt = (
            select(
                MonitoringSession.student_id,
                MonitoringSession.camera_state,
                func.count(ObservationSignal.id),
            )
            .join(
                ObservationSignal,
                ObservationSignal.session_id == MonitoringSession.id,
                isouter=True,
            )
            .where(
                MonitoringSession.student_id.in_(user_ids),
                MonitoringSession.created_at >= cutoff_7d,
            )
            .group_by(MonitoringSession.student_id, MonitoringSession.camera_state)
        )
        monitoring_map: dict[uuid.UUID, str] = {}
        for row in (await self._session.execute(monitoring_stmt)).all():
            sid, cam_state, sig_count = row[0], row[1], row[2]
            if cam_state in [
                "camera_unavailable",
                "camera_permission_denied",
                "camera_error",
            ]:
                monitoring_map[sid] = "Camera Inactive"
            elif sig_count >= self._settings.TEACHER_MONITORING_ANOMALY_THRESHOLD:
                monitoring_map[sid] = "Review Suggested"
            else:
                monitoring_map[sid] = "Normal"

        items = []
        for u in users:
            p = progress_data.get(u.id, {"completed": 0, "last_activity": None})
            s = score_data.get(u.id, {"avg_score": None, "accuracy": None})
            a = alerts_data.get(u.id, {"count": 0, "has_critical": False})

            completed_lessons = p["completed"]
            progress_pct = (
                round((completed_lessons / total_lessons) * 100.0, 1)
                if total_lessons > 0
                else 0.0
            )

            last_act = _ensure_utc(p["last_activity"])

            # Determine learning status
            if last_act and last_act >= cutoff_24h:
                learning_status = "LEARNING"
            elif last_act and last_act >= cutoff_7d:
                learning_status = "IDLE"
            else:
                learning_status = "INACTIVE"

            # Filter check if status_filter is applied
            if status_filter and status_filter.upper() != learning_status:
                continue

            items.append(
                {
                    "student_id": u.id,
                    "student_name": u.full_name,
                    "student_email": u.email,
                    "learning_status": learning_status,
                    "progress_percent": min(100.0, progress_pct),
                    "completed_lessons_count": completed_lessons,
                    "total_lessons_count": total_lessons,
                    "average_score": round(s["avg_score"], 1)
                    if s["avg_score"] is not None
                    else None,
                    "accuracy_percent": round(s["accuracy"], 1)
                    if s["accuracy"] is not None
                    else None,
                    "last_activity_at": last_act,
                    "monitoring_signal_summary": monitoring_map.get(u.id),
                    "active_alerts_count": a["count"],
                    "has_critical_alert": a["has_critical"],
                }
            )

        return items, total_count

    # ==========================================================================
    # STUDENT DETAIL FOR TEACHER
    # ==========================================================================

    async def get_student_detail_for_teacher(
        self,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Fetch comprehensive student performance, attempt history, and alerts."""
        # 1. Verify student is actively enrolled in class
        enrollment_stmt = (
            select(Enrollment)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.student_id == student_id,
            )
            .options(
                selectinload(Enrollment.student),
                selectinload(Enrollment.class_).selectinload(Class.course),
            )
        )
        enrollment = await self._session.scalar(enrollment_stmt)
        if not enrollment or not enrollment.student:
            raise NotFoundError(message="Student is not enrolled in this class")

        student = enrollment.student
        target_class = enrollment.class_
        course = target_class.course
        course_id = course.id

        # 2. Total and completed lessons
        lessons_stmt = (
            select(Lesson)
            .where(
                Lesson.course_id == course_id,
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.position.asc())
        )
        lessons = list((await self._session.scalars(lessons_stmt)).all())
        total_lessons = len(lessons)

        progress_stmt = select(LessonProgress).where(
            LessonProgress.student_id == student_id,
            LessonProgress.course_id == course_id,
        )
        progress_records = list((await self._session.scalars(progress_stmt)).all())
        completed_lessons = sum(1 for p in progress_records if p.is_completed)
        progress_pct = (
            round((completed_lessons / total_lessons) * 100.0, 1)
            if total_lessons > 0
            else 0.0
        )

        # 3. Assessment attempts and results
        attempts_stmt = (
            select(AssessmentAttempt)
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .where(
                AssessmentAttempt.student_id == student_id,
                Assessment.course_id == course_id,
            )
            .options(
                selectinload(AssessmentAttempt.assessment),
                selectinload(AssessmentAttempt.result),
            )
            .order_by(AssessmentAttempt.started_at.desc())
        )
        attempts = list((await self._session.scalars(attempts_stmt)).all())

        scores = [a.result.total_score for a in attempts if a.result]
        accuracies = [a.result.percentage for a in attempts if a.result]
        avg_score = round(sum(scores) / len(scores), 1) if scores else None
        avg_acc = round(sum(accuracies) / len(accuracies), 1) if accuracies else None

        durations: list[float] = []
        for a in attempts:
            st = _ensure_utc(a.started_at)
            sub = _ensure_utc(a.submitted_at)
            if (
                st is not None
                and sub is not None
                and sub >= st
                and a.status
                in (AttemptStatus.SUBMITTED.value, AttemptStatus.GRADED.value)
            ):
                durations.append((sub - st).total_seconds())
        avg_response_time_seconds = (
            round(sum(durations) / len(durations), 1) if durations else None
        )

        # 4. Topic mastery breakdown across lessons (LMS completion metrics)
        topic_masteries = []
        weak_topics = []
        strong_topics = []
        for les in lessons:
            # find progress record
            rec = next((p for p in progress_records if p.lesson_id == les.id), None)
            topic_pct = 100.0 if (rec and rec.is_completed) else (50.0 if rec else 0.0)
            status_label = (
                "Mastered"
                if topic_pct >= self._settings.TEACHER_MASTERY_ADVANCED_THRESHOLD
                else ("In Progress" if topic_pct >= 50.0 else "Needs Review")
            )
            if (
                topic_pct < self._settings.TEACHER_MASTERY_INTERMEDIATE_THRESHOLD
                and rec is not None
            ):
                weak_topics.append(les.title)
            elif topic_pct >= self._settings.TEACHER_MASTERY_ADVANCED_THRESHOLD:
                strong_topics.append(les.title)

            topic_masteries.append(
                {
                    "topic_id": str(les.id),
                    "title": les.title,
                    "mastery_score": round(topic_pct / 100.0, 2),
                    "status": status_label,
                }
            )

        # 6. Active and historical alerts for this student in class
        alerts_stmt = (
            select(TeacherAlert)
            .where(
                TeacherAlert.class_id == class_id,
                TeacherAlert.student_id == student_id,
            )
            .order_by(TeacherAlert.created_at.desc())
            .limit(10)
        )
        alerts = list((await self._session.scalars(alerts_stmt)).all())

        # 7. Recorded interventions
        interventions_stmt = (
            select(TeacherIntervention)
            .where(
                TeacherIntervention.class_id == class_id,
                TeacherIntervention.student_id == student_id,
            )
            .options(selectinload(TeacherIntervention.teacher))
            .order_by(TeacherIntervention.created_at.desc())
            .limit(10)
        )
        interventions = list((await self._session.scalars(interventions_stmt)).all())

        # 8. Recent monitoring sessions strictly scoped to this student & course
        monitoring_stmt = (
            select(MonitoringSession)
            .join(
                AssessmentAttempt,
                MonitoringSession.attempt_id == AssessmentAttempt.id,
            )
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .where(
                MonitoringSession.student_id == student_id,
                Assessment.course_id == course_id,
            )
            .options(
                selectinload(MonitoringSession.signals),
                selectinload(MonitoringSession.aggregates),
                selectinload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
            .limit(5)
        )
        sessions = list((await self._session.scalars(monitoring_stmt)).all())
        attempt_summaries = [
            {
                "attempt_id": str(a.id),
                "assessment_id": str(a.assessment_id),
                "assessment_title": (
                    a.assessment.title if a.assessment else "Assessment"
                ),
                "score": float(a.result.total_score) if a.result else 0.0,
                "max_score": float(a.result.max_score) if a.result else 0.0,
                "percentage": float(a.result.percentage) if a.result else 0.0,
                "passed": bool(a.result.passed) if a.result else False,
                "submitted_at": (
                    a.submitted_at.isoformat() if a.submitted_at else None
                ),
            }
            for a in attempts
            if a.result is not None
        ]
        aggregator = EventAggregationService(self._settings)
        session_summaries = []
        for s in sessions:
            anomalies = [
                sig.signal_type
                for sig in s.signals
                if sig.signal_type and sig.signal_type.startswith("ANOMALY_")
            ]
            latest_agg = s.aggregates[-1] if s.aggregates else None
            if latest_agg is None and s.signals:
                latest_agg = aggregator.build_aggregate(s, list(s.signals))
            latest_gem = s.gemini_analyses[-1] if s.gemini_analyses else None
            session_summaries.append(
                {
                    "session_id": str(s.id),
                    "attempt_id": str(s.attempt_id),
                    "status": s.status,
                    "camera_state": s.camera_state,
                    "started_at": s.started_at.isoformat() if s.started_at else None,
                    "ended_at": s.stopped_at.isoformat() if s.stopped_at else None,
                    "total_signals": len(s.signals),
                    "anomalies_detected": anomalies,
                    "observation_status": (
                        latest_agg.observation_status
                        if latest_agg
                        else ObservationStatus.INSUFFICIENT_OBSERVATION_DATA.value
                    ),
                    "average_confidence": (
                        latest_agg.average_detection_confidence if latest_agg else None
                    ),
                    "latest_gemini_status": latest_gem.status if latest_gem else None,
                    "latest_gemini_summary": (
                        latest_gem.analysis_summary if latest_gem else None
                    ),
                }
            )

        return {
            "student_id": student.id,
            "student_name": student.full_name,
            "student_email": student.email,
            "class_id": class_id,
            "class_name": target_class.name,
            "course_id": course_id,
            "course_title": course.title,
            "progress_percent": progress_pct,
            "completed_lessons": completed_lessons,
            "total_lessons": total_lessons,
            "average_score": avg_score,
            "accuracy_percent": avg_acc,
            "average_response_time_seconds": avg_response_time_seconds,
            "mastery_topics": topic_masteries,
            "weak_topics": weak_topics[:5],
            "strong_topics": strong_topics[:5],
            "attempts": attempt_summaries,
            "recent_monitoring_sessions": session_summaries,
            "active_alerts": alerts,
            "interventions": interventions,
        }

    # ==========================================================================
    # CLASS-LEVEL ANALYTICS
    # ==========================================================================

    async def get_class_analytics(
        self,
        class_id: uuid.UUID,
        now_override: datetime | None = None,
    ) -> dict[str, Any]:
        """Aggregate comprehensive class analytics across performance and mastery."""
        target_class = await self._session.scalar(
            select(Class)
            .where(Class.id == class_id)
            .options(selectinload(Class.course))
        )
        if not target_class:
            raise NotFoundError(message=f"Class {class_id} not found")

        course_id = target_class.course_id
        now = _ensure_utc(now_override) or datetime.now(UTC)
        cutoff_7d = now - timedelta(
            days=self._settings.TEACHER_INACTIVITY_THRESHOLD_DAYS
        )

        # Enrolled students
        enrollment_stmt = select(Enrollment.student_id).where(
            Enrollment.class_id == class_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        student_ids = list((await self._session.scalars(enrollment_stmt)).all())
        total_enrolled = len(student_ids)

        if total_enrolled == 0:
            return {
                "class_id": class_id,
                "class_name": target_class.name,
                "course_id": course_id,
                "course_title": target_class.course.title
                if target_class.course
                else "",
                "total_enrolled": 0,
                "performance": {
                    "average_score": 0.0,
                    "average_accuracy_percent": 0.0,
                    "total_attempts": 0,
                    "pass_rate_percent": 0.0,
                    "score_distribution": {
                        "0-59": 0,
                        "60-69": 0,
                        "70-79": 0,
                        "80-89": 0,
                        "90-100": 0,
                    },
                },
                "mastery": {
                    "average_mastery": 0.0,
                    "strong_topics": [],
                    "weak_topics": [],
                    "all_topics": [],
                    "students_below_threshold": 0,
                },
                "engagement": {
                    "active_learning_days_avg": 0.0,
                    "lesson_completion_rate": 0.0,
                    "average_response_time_seconds": None,
                    "inactivity_distribution": {
                        "active_today": 0,
                        "active_this_week": 0,
                        "inactive_7d_plus": 0,
                    },
                },
                "progression": {
                    "progress_distribution": {
                        "0-25%": 0,
                        "26-50%": 0,
                        "51-75%": 0,
                        "76-100%": 0,
                    },
                    "struggling_students": [],
                    "advanced_students": [],
                },
            }

        # 1. Performance Section
        assessment_ids = list(
            (
                await self._session.scalars(
                    select(Assessment.id).where(Assessment.course_id == course_id)
                )
            ).all()
        )

        total_attempts = 0
        pass_count = 0
        score_distribution = {
            "0-59": 0,
            "60-69": 0,
            "70-79": 0,
            "80-89": 0,
            "90-100": 0,
        }
        scores_list = []
        accuracies_list = []
        student_acc_map: dict[uuid.UUID, list[float]] = {}
        class_avg_response_time_seconds: float | None = None
        attempt_timestamps: list[
            tuple[uuid.UUID, datetime | None, datetime | None]
        ] = []

        if assessment_ids:
            results_stmt = (
                select(AssessmentResult, AssessmentAttempt.student_id)
                .join(
                    AssessmentAttempt,
                    AssessmentResult.attempt_id == AssessmentAttempt.id,
                )
                .where(
                    AssessmentAttempt.student_id.in_(student_ids),
                    AssessmentAttempt.assessment_id.in_(assessment_ids),
                )
            )
            result_rows = (await self._session.execute(results_stmt)).all()
            total_attempts = len(result_rows)
            for res, row_student_id in result_rows:
                scores_list.append(res.total_score)
                accuracies_list.append(res.percentage)
                student_acc_map.setdefault(row_student_id, []).append(res.percentage)
                if res.passed:
                    pass_count += 1
                acc = res.percentage
                if acc < 60.0:
                    score_distribution["0-59"] += 1
                elif acc < 70.0:
                    score_distribution["60-69"] += 1
                elif acc < 80.0:
                    score_distribution["70-79"] += 1
                elif acc < 90.0:
                    score_distribution["80-89"] += 1
                else:
                    score_distribution["90-100"] += 1

            attempt_ts_rows = (
                await self._session.execute(
                    select(
                        AssessmentAttempt.student_id,
                        AssessmentAttempt.status,
                        AssessmentAttempt.started_at,
                        AssessmentAttempt.submitted_at,
                    ).where(
                        AssessmentAttempt.student_id.in_(student_ids),
                        AssessmentAttempt.assessment_id.in_(assessment_ids),
                    )
                )
            ).all()
            attempt_timestamps = [(r[0], r[2], r[3]) for r in attempt_ts_rows]
            class_durations: list[float] = []
            for _, att_status, raw_st, raw_sub in attempt_ts_rows:
                st = _ensure_utc(raw_st)
                sub = _ensure_utc(raw_sub)
                if (
                    st is not None
                    and sub is not None
                    and sub >= st
                    and att_status
                    in (AttemptStatus.SUBMITTED.value, AttemptStatus.GRADED.value)
                ):
                    class_durations.append((sub - st).total_seconds())
            if class_durations:
                class_avg_response_time_seconds = round(
                    sum(class_durations) / len(class_durations), 1
                )

        avg_score = (
            round(sum(scores_list) / len(scores_list), 1) if scores_list else 0.0
        )
        avg_acc = (
            round(sum(accuracies_list) / len(accuracies_list), 1)
            if accuracies_list
            else 0.0
        )
        pass_rate = (
            round((pass_count / total_attempts) * 100.0, 1)
            if total_attempts > 0
            else 0.0
        )

        # 2. Mastery Section per topic/lesson
        lessons_stmt = (
            select(Lesson)
            .where(
                Lesson.course_id == course_id,
                Lesson.status == LessonStatus.PUBLISHED.value,
            )
            .order_by(Lesson.position.asc())
        )
        lessons = list((await self._session.scalars(lessons_stmt)).all())

        all_topics = []
        strong_topics = []
        weak_topics = []

        mastery_rates: list[float] = []
        if lessons:
            prog_stmt = (
                select(
                    LessonProgress.lesson_id,
                    func.sum(case((LessonProgress.is_completed.is_(True), 1), else_=0)),
                )
                .where(
                    LessonProgress.student_id.in_(student_ids),
                    LessonProgress.course_id == course_id,
                )
                .group_by(LessonProgress.lesson_id)
            )
            completed_counts = {
                row[0]: int(row[1] or 0)
                for row in (await self._session.execute(prog_stmt)).all()
            }

            for les in lessons:
                comp_count = completed_counts.get(les.id, 0)
                rate = (
                    round(comp_count / total_enrolled, 2) if total_enrolled > 0 else 0.0
                )
                struggling_count = total_enrolled - comp_count
                item = {
                    "topic_id": les.id,
                    "title": les.title,
                    "average_mastery": rate,
                    "struggling_students_count": struggling_count,
                }
                all_topics.append(item)
                mastery_rates.append(rate)
                if rate >= (self._settings.TEACHER_MASTERY_ADVANCED_THRESHOLD / 100.0):
                    strong_topics.append(item)
                elif rate < (
                    self._settings.TEACHER_MASTERY_INTERMEDIATE_THRESHOLD / 100.0
                ):
                    weak_topics.append(item)

        total_mastery = sum(mastery_rates)
        avg_class_mastery = (
            round(total_mastery / len(mastery_rates), 2) if mastery_rates else 0.0
        )

        # 3. Engagement Section
        progress_all_stmt = select(LessonProgress).where(
            LessonProgress.student_id.in_(student_ids),
            LessonProgress.course_id == course_id,
        )
        all_progress_records = list(
            (await self._session.scalars(progress_all_stmt)).all()
        )

        inactivity_dist = {
            "active_today": 0,
            "active_this_week": 0,
            "inactive_7d_plus": 0,
        }
        student_last_acts: dict[uuid.UUID, datetime] = {}
        student_active_days: dict[uuid.UUID, set[date]] = {}
        for rec in all_progress_records:
            for ts_candidate in (
                _ensure_utc(rec.last_accessed_at),
                _ensure_utc(rec.completed_at),
            ):
                if ts_candidate is not None:
                    student_active_days.setdefault(rec.student_id, set()).add(
                        ts_candidate.date()
                    )
            rec_ts = _ensure_utc(rec.last_accessed_at)
            if rec_ts is not None:
                curr = student_last_acts.get(rec.student_id)
                if curr is None or rec_ts > curr:
                    student_last_acts[rec.student_id] = rec_ts

        for att_sid, started_ts, submitted_ts in attempt_timestamps:
            for ts_candidate in (
                _ensure_utc(started_ts),
                _ensure_utc(submitted_ts),
            ):
                if ts_candidate is not None:
                    student_active_days.setdefault(att_sid, set()).add(
                        ts_candidate.date()
                    )
                    curr = student_last_acts.get(att_sid)
                    if curr is None or ts_candidate > curr:
                        student_last_acts[att_sid] = ts_candidate

        total_active_days = sum(len(days) for days in student_active_days.values())
        active_learning_days_avg = (
            round(total_active_days / total_enrolled, 1) if total_enrolled > 0 else 0.0
        )

        cutoff_today = now - timedelta(
            hours=self._settings.TEACHER_LEARNING_ACTIVE_HOURS
        )
        for sid in student_ids:
            last_t = _ensure_utc(student_last_acts.get(sid))
            if last_t is not None and last_t >= cutoff_today:
                inactivity_dist["active_today"] += 1
            elif last_t is not None and last_t >= cutoff_7d:
                inactivity_dist["active_this_week"] += 1
            else:
                inactivity_dist["inactive_7d_plus"] += 1

        total_possible_lessons = total_enrolled * len(lessons)
        total_completed_lessons = sum(1 for p in all_progress_records if p.is_completed)
        lesson_completion_rate = (
            round((total_completed_lessons / total_possible_lessons) * 100.0, 1)
            if total_possible_lessons > 0
            else 0.0
        )

        # 4. Progression Section
        progress_dist = {"0-25%": 0, "26-50%": 0, "51-75%": 0, "76-100%": 0}
        struggling_students = []
        advanced_students = []

        # Get student names
        students_stmt = select(User).where(User.id.in_(student_ids))
        students_map = {
            u.id: u.full_name
            for u in (await self._session.scalars(students_stmt)).all()
        }

        # Student-level progress sums
        for sid in student_ids:
            s_completed = sum(
                1
                for p in all_progress_records
                if p.student_id == sid and p.is_completed
            )
            s_pct = round((s_completed / len(lessons)) * 100.0, 1) if lessons else 0.0

            if s_pct <= 25.0:
                progress_dist["0-25%"] += 1
            elif s_pct <= 50.0:
                progress_dist["26-50%"] += 1
            elif s_pct <= 75.0:
                progress_dist["51-75%"] += 1
            else:
                progress_dist["76-100%"] += 1

            s_name = students_map.get(sid, "Student")
            s_accs = student_acc_map.get(sid, [])
            s_accuracy = round(sum(s_accs) / len(s_accs), 1) if s_accs else None

            if s_pct < self._settings.TEACHER_PROGRESSION_STRUGGLING_THRESHOLD:
                struggling_students.append(
                    {
                        "student_id": sid,
                        "name": s_name,
                        "progress_percent": s_pct,
                        "accuracy_percent": s_accuracy,
                        "primary_struggle": (
                            "Pacing deficit (< "
                            f"{int(self._settings.TEACHER_PROGRESSION_STRUGGLING_THRESHOLD)}"
                            "% course completion)"
                        ),
                    }
                )
            elif s_pct >= self._settings.TEACHER_PROGRESSION_ADVANCED_THRESHOLD:
                advanced_students.append(
                    {
                        "student_id": sid,
                        "name": s_name,
                        "progress_percent": s_pct,
                        "accuracy_percent": s_accuracy,
                    }
                )

        return {
            "class_id": class_id,
            "class_name": target_class.name,
            "course_id": course_id,
            "course_title": target_class.course.title if target_class.course else "",
            "total_enrolled": total_enrolled,
            "performance": {
                "average_score": avg_score,
                "average_accuracy_percent": avg_acc,
                "total_attempts": total_attempts,
                "pass_rate_percent": pass_rate,
                "score_distribution": score_distribution,
            },
            "mastery": {
                "average_mastery": avg_class_mastery,
                "strong_topics": strong_topics,
                "weak_topics": weak_topics,
                "all_topics": all_topics,
                "students_below_threshold": len(struggling_students),
            },
            "engagement": {
                "active_learning_days_avg": active_learning_days_avg,
                "lesson_completion_rate": lesson_completion_rate,
                "average_response_time_seconds": class_avg_response_time_seconds,
                "inactivity_distribution": inactivity_dist,
            },
            "progression": {
                "progress_distribution": progress_dist,
                "struggling_students": struggling_students[:10],
                "advanced_students": advanced_students[:10],
            },
        }

    # ==========================================================================
    # ALERTS & LIFECYCLE MANAGEMENT (WITH DEDUPLICATION / COALESCING)
    # ==========================================================================

    async def get_alerts_for_teacher(
        self,
        user: User,
        class_id: uuid.UUID | None = None,
        status: str | None = None,
        severity: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[TeacherAlert], int]:
        """Fetch alerts for classes taught by teacher with filtering and pagination."""
        stmt = select(TeacherAlert).options(
            selectinload(TeacherAlert.student),
            selectinload(TeacherAlert.class_),
        )

        if not is_admin(user):
            # Scope to classes taught by this teacher
            stmt = stmt.join(Class, TeacherAlert.class_id == Class.id).where(
                Class.teacher_id == user.id
            )

        if class_id:
            stmt = stmt.where(TeacherAlert.class_id == class_id)
        if status:
            stmt = stmt.where(TeacherAlert.status == status)
        if severity:
            stmt = stmt.where(TeacherAlert.severity == severity)

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_count = (await self._session.scalar(count_stmt)) or 0

        # Paginate
        offset = (page - 1) * page_size
        alerts = list(
            (
                await self._session.scalars(
                    stmt.order_by(TeacherAlert.created_at.desc())
                    .offset(offset)
                    .limit(page_size)
                )
            ).all()
        )
        return alerts, total_count

    async def get_alert_by_id(
        self,
        alert_id: uuid.UUID,
    ) -> TeacherAlert | None:
        """Fetch a single alert by ID with student and class relationships."""
        stmt = (
            select(TeacherAlert)
            .where(TeacherAlert.id == alert_id)
            .options(
                selectinload(TeacherAlert.student),
                selectinload(TeacherAlert.class_),
            )
        )
        res_alert: TeacherAlert | None = await self._session.scalar(stmt)
        return res_alert

    async def create_or_coalesce_alert(
        self,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
        alert_type: str,
        title: str,
        message: str,
        severity: str = AlertSeverity.MEDIUM.value,
        signal_data: dict[str, Any] | None = None,
        dedup_window_minutes: int | None = None,
        anomaly_event_id: str | None = None,
        commit: bool = True,
    ) -> tuple[TeacherAlert, bool]:
        """Create new alert or coalesce with active/acknowledged alert in window.

        Tracks `processed_anomaly_ids` and `occurrence_count` idempotently so
        replaying or concurrently retrying the same anomaly is a safe no-op.
        Returns (TeacherAlert, is_new: bool).
        """
        window = (
            dedup_window_minutes
            if dedup_window_minutes is not None
            else self._settings.TEACHER_ALERT_DEDUP_WINDOW_MINUTES
        )
        cutoff = datetime.now(UTC) - timedelta(minutes=window)

        dedup_stmt = (
            select(TeacherAlert)
            .where(
                TeacherAlert.class_id == class_id,
                TeacherAlert.student_id == student_id,
                TeacherAlert.alert_type == alert_type,
                TeacherAlert.status.in_(
                    [AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]
                ),
                TeacherAlert.created_at >= cutoff,
            )
            .order_by(TeacherAlert.created_at.desc())
        )
        candidates = list((await self._session.scalars(dedup_stmt)).all())

        inc_meta = dict(signal_data) if isinstance(signal_data, dict) else {}
        inc_category = inc_meta.get("notice_category")
        inc_classroom_id = inc_meta.get("classroom_session_id")
        inc_mon_session_id = inc_meta.get("monitoring_session_id") or inc_meta.get(
            "session_id"
        )
        eff_anomaly_id = anomaly_event_id or (
            str(inc_meta.get("client_event_id"))
            if inc_meta.get("client_event_id")
            else None
        )

        existing: TeacherAlert | None = None
        for cand in candidates:
            cand_meta = cand.signal_data if isinstance(cand.signal_data, dict) else {}
            cand_category = cand_meta.get("notice_category")
            cand_classroom_id = cand_meta.get("classroom_session_id")
            cand_mon_session_id = cand_meta.get(
                "monitoring_session_id"
            ) or cand_meta.get("session_id")

            if inc_category is not None or cand_category is not None:
                if inc_category != cand_category:
                    continue

            if inc_classroom_id is not None or cand_classroom_id is not None:
                if str(inc_classroom_id or "") != str(cand_classroom_id or ""):
                    continue
            elif inc_mon_session_id is not None or cand_mon_session_id is not None:
                if str(inc_mon_session_id or "") != str(cand_mon_session_id or ""):
                    continue

            existing = cand
            break

        if existing:
            existing_meta = dict(
                existing.signal_data if isinstance(existing.signal_data, dict) else {}
            )
            processed_ids = list(existing_meta.get("processed_anomaly_ids") or [])
            # Idempotent retry / duplicate guard on same anomaly_event_id
            if eff_anomaly_id and eff_anomaly_id in processed_ids:
                return existing, False

            existing.updated_at = datetime.now(UTC)
            existing.title = title
            existing.message = message

            merged_data = dict(existing_meta)
            inc_src = list(inc_meta.pop("source_observation_ids", []) or [])
            inc_meta.pop("processed_anomaly_ids", None)
            inc_meta.pop("occurrence_count", None)
            merged_data.update(inc_meta)

            existing_src = list(existing_meta.get("source_observation_ids") or [])
            merged_data["source_observation_ids"] = list(
                dict.fromkeys(existing_src + [str(x) for x in inc_src if x])
            )[-200:]

            prev_count = int(existing_meta.get("occurrence_count") or 1)
            merged_data["occurrence_count"] = prev_count + 1
            if eff_anomaly_id:
                processed_ids.append(eff_anomaly_id)
            merged_data["processed_anomaly_ids"] = list(dict.fromkeys(processed_ids))[
                -500:
            ]

            if "recovered" not in inc_meta:
                merged_data.pop("recovered", None)
                merged_data.pop("recovered_at", None)
                merged_data.pop("recovery_signal_type", None)
                merged_data.pop("recovery_details", None)
            existing.signal_data = merged_data

            severity_order = {
                AlertSeverity.LOW.value: 1,
                AlertSeverity.MEDIUM.value: 2,
                AlertSeverity.HIGH.value: 3,
                AlertSeverity.CRITICAL.value: 4,
            }
            if severity_order.get(severity, 2) > severity_order.get(
                existing.severity, 2
            ):
                existing.severity = severity
                if existing.status == AlertStatus.ACKNOWLEDGED.value:
                    existing.status = AlertStatus.ACTIVE.value

            if commit:
                await self._session.commit()
                await self._session.refresh(existing)
            else:
                await self._session.flush()
            return existing, False

        fresh_data = dict(inc_meta)
        fresh_src = list(fresh_data.get("source_observation_ids") or [])
        fresh_data["source_observation_ids"] = list(
            dict.fromkeys([str(x) for x in fresh_src if x])
        )[-200:]
        fresh_data["occurrence_count"] = int(fresh_data.get("occurrence_count") or 1)
        fresh_ids = list(fresh_data.get("processed_anomaly_ids") or [])
        if eff_anomaly_id and eff_anomaly_id not in fresh_ids:
            fresh_ids.append(eff_anomaly_id)
        fresh_data["processed_anomaly_ids"] = fresh_ids[-500:]

        new_alert = TeacherAlert(
            class_id=class_id,
            student_id=student_id,
            alert_type=alert_type,
            severity=severity,
            status=AlertStatus.ACTIVE.value,
            title=title,
            message=message,
            signal_data=fresh_data,
        )

        self._session.add(new_alert)
        if commit:
            await self._session.commit()
            await self._session.refresh(new_alert)
        else:
            await self._session.flush()
        return new_alert, True

    async def acknowledge_alert(
        self,
        alert: TeacherAlert,
        teacher: User,
        notes: str | None = None,
    ) -> TeacherAlert:
        """Mark an alert acknowledged by the teacher."""
        alert.status = AlertStatus.ACKNOWLEDGED.value
        alert.acknowledged_at = datetime.now(UTC)
        alert.acknowledged_by = teacher.id
        if notes:
            alert.resolution_notes = notes
        alert.updated_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(alert)
        return alert

    async def resolve_alert(
        self,
        alert: TeacherAlert,
        teacher: User,
        resolution_notes: str | None = None,
    ) -> TeacherAlert:
        """Mark an alert resolved with resolution notes."""
        alert.status = AlertStatus.RESOLVED.value
        alert.resolved_at = datetime.now(UTC)
        alert.resolved_by = teacher.id
        if resolution_notes:
            alert.resolution_notes = resolution_notes
        alert.updated_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(alert)
        return alert

    # ==========================================================================
    # TEACHER INTERVENTIONS
    # ==========================================================================

    async def create_intervention(
        self,
        teacher_id: uuid.UUID,
        student_id: uuid.UUID,
        class_id: uuid.UUID,
        intervention_type: str,
        notes: str,
        alert_id: uuid.UUID | None = None,
        action_taken: str | None = None,
    ) -> TeacherIntervention:
        """Record an educational intervention entry with full audit details."""
        intervention = TeacherIntervention(
            teacher_id=teacher_id,
            student_id=student_id,
            class_id=class_id,
            alert_id=alert_id,
            intervention_type=intervention_type,
            notes=notes,
            action_taken=action_taken,
        )
        self._session.add(intervention)
        await self._session.commit()
        await self._session.refresh(intervention)
        return intervention

    async def get_interventions_for_class(
        self,
        class_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TeacherIntervention]:
        """Fetch interventions recorded for students in a specific class."""
        stmt = (
            select(TeacherIntervention)
            .where(TeacherIntervention.class_id == class_id)
            .options(
                selectinload(TeacherIntervention.teacher),
                selectinload(TeacherIntervention.student),
            )
            .order_by(TeacherIntervention.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    # ==========================================================================
    # LIVE ASSESSMENT MONITORING (OBSERVATIONAL TELEMETRY)
    # ==========================================================================

    async def get_live_monitoring_sessions(
        self,
        class_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """Fetch active monitoring sessions for students taking exams in the class.

        Strict Invariant: All signals are observational. Neutral indicators only.
        """
        target_class = await self._session.scalar(
            select(Class).where(Class.id == class_id)
        )
        if not target_class:
            raise NotFoundError(message=f"Class {class_id} not found")

        # Active attempts for enrolled students
        stmt = (
            select(MonitoringSession)
            .join(
                AssessmentAttempt, MonitoringSession.attempt_id == AssessmentAttempt.id
            )
            .join(Enrollment, Enrollment.student_id == MonitoringSession.student_id)
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
                or_(
                    Assessment.class_id == class_id,
                    Assessment.class_id.is_(None),
                ),
                Assessment.course_id == target_class.course_id,
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                ),
                AssessmentAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
            .options(
                selectinload(MonitoringSession.student),
                selectinload(MonitoringSession.attempt).selectinload(
                    AssessmentAttempt.assessment
                ),
                selectinload(MonitoringSession.signals),
                selectinload(MonitoringSession.aggregates),
                selectinload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        sessions = list((await self._session.scalars(stmt)).all())
        session_ids = [s.id for s in sessions]
        online_session_ids = await exam_proctor_relay.get_online_session_ids(
            session_ids
        )
        if session_ids:
            sig_since = datetime.now(UTC) - timedelta(seconds=45)
            sig_stmt = (
                select(
                    ProctorSignalMessage.session_id,
                    ProctorSignalMessage.signal_type,
                )
                .where(
                    ProctorSignalMessage.session_id.in_(session_ids),
                    ProctorSignalMessage.sender_role == "student",
                    ProctorSignalMessage.created_at >= sig_since,
                )
                .order_by(ProctorSignalMessage.id.asc())
            )
            sig_rows = (await self._session.execute(sig_stmt)).all()
            lifecycle_by_session: dict[uuid.UUID, str] = {}
            seen_signal_sessions: set[uuid.UUID] = set()
            for sid, sig_type in sig_rows:
                if sig_type in (
                    "student_online",
                    "student_heartbeat",
                    "student_offline",
                ):
                    lifecycle_by_session[sid] = sig_type
                else:
                    seen_signal_sessions.add(sid)
            for sid, last_state in lifecycle_by_session.items():
                if last_state != "student_offline":
                    online_session_ids.add(sid)
            for sid in seen_signal_sessions:
                if lifecycle_by_session.get(sid) != "student_offline":
                    online_session_ids.add(sid)
        proctoring_transport = self._settings.preferred_classroom_signaling_transport
        aggregator = EventAggregationService(self._settings)

        live_items = []
        seen_ids: set[uuid.UUID] = set()
        for s in sessions:
            if s.id in seen_ids:
                continue
            seen_ids.add(s.id)
            student_name = s.student.full_name if s.student else "Student"
            assessment_title = (
                s.attempt.assessment.title
                if s.attempt and s.attempt.assessment
                else "Assessment"
            )

            anomalies = [
                sig
                for sig in s.signals
                if sig.signal_type and sig.signal_type.startswith("ANOMALY_")
            ]
            latest_sig = s.signals[-1].signal_type if s.signals else None

            latest_agg = s.aggregates[-1] if s.aggregates else None
            if latest_agg is None and s.signals:
                latest_agg = aggregator.build_aggregate(s, list(s.signals))
            latest_gem = s.gemini_analyses[-1] if s.gemini_analyses else None

            latest_expression: str | None = None
            latest_gaze_direction: str | None = None
            latest_head_direction: str | None = None
            for sig in reversed(s.signals):
                sig_meta = sig.signal_metadata or {}
                if (
                    latest_expression is None
                    and sig.signal_type == SignalType.FACIAL_EXPRESSION_DETECTED.value
                ):
                    latest_expression = sig.signal_value
                elif (
                    latest_expression is None
                    and sig.signal_type == SignalType.MOUTH_ACTIVITY_DETECTED.value
                ):
                    latest_expression = sig.signal_value or "talking_or_whispering"

                if latest_gaze_direction is None and sig.signal_type in {
                    SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
                    SignalType.GAZE_FORWARD.value,
                    SignalType.GAZE_TOWARD_SCREEN.value,
                    SignalType.GAZE_AWAY_FROM_SCREEN.value,
                }:
                    gaze_dir = sig_meta.get("gaze_direction")
                    latest_gaze_direction = (
                        str(gaze_dir) if gaze_dir else (sig.signal_value or "forward")
                    )

                if latest_head_direction is None and sig.signal_type in {
                    SignalType.HEAD_DIRECTION_CHANGED.value,
                    SignalType.HEAD_AWAY.value,
                    SignalType.HEAD_DOWN.value,
                    SignalType.HEAD_FORWARD.value,
                }:
                    head_dir = sig_meta.get("head_direction")
                    latest_head_direction = (
                        str(head_dir) if head_dir else (sig.signal_value or "forward")
                    )
                if (
                    latest_expression is not None
                    and latest_gaze_direction is not None
                    and latest_head_direction is not None
                ):
                    break

            attempt_obj = s.attempt
            assessment_obj = attempt_obj.assessment if attempt_obj else None
            violation_count = (
                int(attempt_obj.violation_count or 0) if attempt_obj else 0
            )
            max_violations = (
                int(assessment_obj.max_violations or 3) if assessment_obj else 3
            )

            attention_status = (
                "REVIEW_SUGGESTED"
                if len(anomalies) >= self._settings.TEACHER_MONITORING_ANOMALY_THRESHOLD
                or violation_count > 0
                or s.camera_state == "camera_unavailable"
                or (
                    latest_agg is not None
                    and latest_agg.observation_status
                    == ObservationStatus.OBSERVATION_REQUIRES_ATTENTION.value
                )
                else "NORMAL"
            )

            live_items.append(
                {
                    "attempt_id": s.attempt_id,
                    "session_id": s.id,
                    "student_id": s.student_id,
                    "student_name": student_name,
                    "assessment_id": s.attempt.assessment_id
                    if s.attempt
                    else s.attempt_id,
                    "assessment_title": assessment_title,
                    "status": s.status,
                    "camera_state": s.camera_state,
                    "started_at": s.started_at,
                    "recent_anomalies_count": len(anomalies),
                    "latest_signal_type": latest_sig,
                    "attention_status": attention_status,
                    "observation_status": (
                        latest_agg.observation_status
                        if latest_agg
                        else ObservationStatus.NORMAL_OBSERVATION.value
                    ),
                    "average_confidence": (
                        latest_agg.average_detection_confidence if latest_agg else None
                    ),
                    "multiple_faces_count": (
                        latest_agg.multiple_face_occurrences if latest_agg else 0
                    ),
                    "head_direction_changes": (
                        latest_agg.head_direction_changes if latest_agg else 0
                    ),
                    "off_screen_gaze_seconds": (
                        latest_agg.possible_off_screen_gaze_duration_seconds
                        if latest_agg
                        else 0.0
                    ),
                    "latest_gemini_status": latest_gem.status if latest_gem else None,
                    "latest_gemini_summary": (
                        latest_gem.analysis_summary if latest_gem else None
                    ),
                    "violation_count": violation_count,
                    "max_violations": max_violations,
                    "violation_events": (
                        list(attempt_obj.violation_events or []) if attempt_obj else []
                    ),
                    "auto_submitted_reason": (
                        attempt_obj.auto_submitted_reason if attempt_obj else None
                    ),
                    "require_camera": (
                        bool(assessment_obj.require_camera) if assessment_obj else False
                    ),
                    "prevent_tab_switch": (
                        bool(assessment_obj.prevent_tab_switch)
                        if assessment_obj
                        else False
                    ),
                    "expires_at": attempt_obj.expires_at if attempt_obj else None,
                    "latest_expression": latest_expression,
                    "latest_gaze_direction": latest_gaze_direction,
                    "latest_head_direction": latest_head_direction,
                    "is_student_connected": s.id in online_session_ids,
                    "proctoring_transport": proctoring_transport,
                }
            )

        return live_items

    async def get_class_monitoring_sessions(
        self,
        class_id: uuid.UUID,
        *,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List recent monitoring sessions (live and completed) for a class cohort."""
        target_class = await self._session.scalar(
            select(Class).where(Class.id == class_id)
        )
        if not target_class:
            raise NotFoundError(message=f"Class {class_id} not found")

        stmt = (
            select(MonitoringSession)
            .join(
                AssessmentAttempt, MonitoringSession.attempt_id == AssessmentAttempt.id
            )
            .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
            .join(Enrollment, Enrollment.student_id == MonitoringSession.student_id)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
                or_(
                    Assessment.class_id == class_id,
                    Assessment.class_id.is_(None),
                ),
                Assessment.course_id == target_class.course_id,
            )
            .options(
                selectinload(MonitoringSession.student),
                selectinload(MonitoringSession.attempt).selectinload(
                    AssessmentAttempt.assessment
                ),
                selectinload(MonitoringSession.signals),
                selectinload(MonitoringSession.aggregates),
                selectinload(MonitoringSession.gemini_analyses),
            )
            .order_by(MonitoringSession.started_at.desc())
            .limit(limit)
        )
        sessions = list((await self._session.scalars(stmt)).all())
        aggregator = EventAggregationService(self._settings)

        items: list[dict[str, Any]] = []
        seen_ids: set[uuid.UUID] = set()
        for s in sessions:
            if s.id in seen_ids:
                continue
            seen_ids.add(s.id)
            student_name = (
                s.student.full_name or s.student.email if s.student else "Student"
            )
            student_email = s.student.email if s.student else ""
            assessment_title = (
                s.attempt.assessment.title
                if s.attempt and s.attempt.assessment
                else "Assessment"
            )
            anomalies = [
                sig
                for sig in s.signals
                if sig.signal_type and sig.signal_type.startswith("ANOMALY_")
            ]
            latest_agg = s.aggregates[-1] if s.aggregates else None
            if latest_agg is None and s.signals:
                latest_agg = aggregator.build_aggregate(s, list(s.signals))
            latest_gem = s.gemini_analyses[-1] if s.gemini_analyses else None

            items.append(
                {
                    "session_id": s.id,
                    "attempt_id": s.attempt_id,
                    "student_id": s.student_id,
                    "student_name": student_name,
                    "student_email": student_email,
                    "assessment_id": (
                        s.attempt.assessment_id if s.attempt else s.attempt_id
                    ),
                    "assessment_title": assessment_title,
                    "status": s.status,
                    "camera_state": s.camera_state,
                    "started_at": s.started_at,
                    "stopped_at": s.stopped_at,
                    "total_signals": len(s.signals),
                    "anomalies_count": len(anomalies),
                    "observation_status": (
                        latest_agg.observation_status
                        if latest_agg
                        else ObservationStatus.INSUFFICIENT_OBSERVATION_DATA.value
                    ),
                    "observation_data_quality": (
                        latest_agg.observation_data_quality
                        if latest_agg
                        else ObservationDataQuality.INSUFFICIENT.value
                    ),
                    "average_confidence": (
                        latest_agg.average_detection_confidence if latest_agg else None
                    ),
                    "multiple_faces_count": (
                        latest_agg.multiple_face_occurrences if latest_agg else 0
                    ),
                    "head_direction_changes": (
                        latest_agg.head_direction_changes if latest_agg else 0
                    ),
                    "off_screen_gaze_seconds": (
                        latest_agg.possible_off_screen_gaze_duration_seconds
                        if latest_agg
                        else 0.0
                    ),
                    "latest_gemini_status": latest_gem.status if latest_gem else None,
                    "latest_gemini_summary": (
                        latest_gem.analysis_summary if latest_gem else None
                    ),
                    "latest_gemini_analyzed_at": (
                        latest_gem.analyzed_at if latest_gem else None
                    ),
                    "violation_count": (
                        int(s.attempt.violation_count or 0) if s.attempt else 0
                    ),
                    "max_violations": (
                        int(s.attempt.assessment.max_violations or 3)
                        if s.attempt and s.attempt.assessment
                        else 3
                    ),
                    "auto_submitted_reason": (
                        s.attempt.auto_submitted_reason if s.attempt else None
                    ),
                }
            )
        return items
