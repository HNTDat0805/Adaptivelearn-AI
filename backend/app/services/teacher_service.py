"""Teacher Intelligence service layer.

Orchestrates class summaries, student rosters, real-time alerts, intervention workflows,
and learning analytics for authorized teachers and admins.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import ForbiddenError, NotFoundError
from backend.app.models.auth import User
from backend.app.models.teacher import (
    AlertSeverity,
    AlertType,
    TeacherAlert,
    TeacherIntervention,
)
from backend.app.repositories.teacher_repository import TeacherRepository
from backend.app.schemas.teacher import (
    ClassAnalyticsResponse,
    ClassMonitoringSessionItem,
    LiveSessionMonitoringItem,
    StudentStatusItem,
    StudentStatusListResponse,
    TeacherAlertResponse,
    TeacherAlertsListResponse,
    TeacherClassItem,
    TeacherDashboardSummary,
    TeacherInterventionCreate,
    TeacherInterventionResponse,
    TeacherStudentDetailResponse,
)
from backend.app.services.teacher_realtime import (
    TeacherRealtimeManager,
    teacher_realtime_manager,
)

logger = logging.getLogger(__name__)


def _map_alert(alert: TeacherAlert) -> TeacherAlertResponse:
    return TeacherAlertResponse(
        id=alert.id,
        class_id=alert.class_id,
        student_id=alert.student_id,
        student_name=alert.student.full_name if alert.student else None,
        student_email=alert.student.email if alert.student else None,
        alert_type=alert.alert_type,
        severity=alert.severity,
        status=alert.status,
        title=alert.title,
        message=alert.message,
        signal_data=alert.signal_data,
        acknowledged_at=alert.acknowledged_at,
        acknowledged_by=alert.acknowledged_by,
        resolved_at=alert.resolved_at,
        resolved_by=alert.resolved_by,
        resolution_notes=alert.resolution_notes,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )


def _map_intervention(
    intervention: TeacherIntervention,
    teacher: User | None = None,
) -> TeacherInterventionResponse:
    teacher_name = (
        teacher.full_name
        if teacher
        else (intervention.teacher.full_name if intervention.teacher else None)
    )
    student_name = intervention.student.full_name if intervention.student else None
    return TeacherInterventionResponse(
        id=intervention.id,
        teacher_id=intervention.teacher_id,
        teacher_name=teacher_name,
        student_id=intervention.student_id,
        student_name=student_name,
        class_id=intervention.class_id,
        alert_id=intervention.alert_id,
        intervention_type=intervention.intervention_type,
        notes=intervention.notes,
        action_taken=intervention.action_taken,
        created_at=intervention.created_at,
        updated_at=intervention.updated_at,
    )


class TeacherService:
    """Business logic orchestrator for Teacher Intelligence."""

    def __init__(
        self,
        session: AsyncSession,
        realtime: TeacherRealtimeManager = teacher_realtime_manager,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.repo = TeacherRepository(session, settings=self.settings)
        self.realtime = realtime

    async def verify_class_access(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> None:
        """Verify that user is authorized to manage or subscribe to class_id."""
        await self.repo.verify_teacher_class_access(user=user, class_id=class_id)

    async def get_teacher_classes(self, user: User) -> list[TeacherClassItem]:
        """Fetch all classes assigned to teacher or all active if admin."""
        classes = await self.repo.get_teacher_classes(user)
        return [TeacherClassItem.model_validate(c) for c in classes]

    async def get_class_dashboard(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> TeacherDashboardSummary:
        """Fetch high-level operational overview metrics for a class."""
        await self.repo.verify_teacher_class_access(user, class_id)
        summary = await self.repo.get_class_dashboard_summary(class_id)
        return TeacherDashboardSummary.model_validate(summary)

    async def get_students_overview(
        self,
        user: User,
        class_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
    ) -> StudentStatusListResponse:
        """Fetch paginated, filtered student roster with progress and risk signals."""
        await self.repo.verify_teacher_class_access(user, class_id)
        items, total = await self.repo.get_class_students_paginated(
            class_id=class_id,
            page=page,
            page_size=page_size,
            search=search,
        )
        total_pages = max(1, (total + page_size - 1) // page_size)
        return StudentStatusListResponse(
            items=[StudentStatusItem.model_validate(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_student_detail(
        self,
        user: User,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> TeacherStudentDetailResponse:
        """Fetch deep diagnostic intelligence for an individual student."""
        await self.repo.verify_teacher_class_access(user, class_id)
        detail = await self.repo.get_student_detail_for_teacher(
            class_id=class_id, student_id=student_id
        )
        return TeacherStudentDetailResponse.model_validate(detail)

    async def get_class_analytics(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> ClassAnalyticsResponse:
        """Compute aggregated class performance, mastery, and engagement."""
        await self.repo.verify_teacher_class_access(user, class_id)
        analytics = await self.repo.get_class_analytics(class_id)
        return ClassAnalyticsResponse.model_validate(analytics)

    async def get_live_monitoring(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> list[LiveSessionMonitoringItem]:
        """Fetch observational monitoring telemetry for in-progress exam sessions."""
        await self.repo.verify_teacher_class_access(user, class_id)
        sessions = await self.repo.get_live_monitoring_sessions(class_id)
        return [LiveSessionMonitoringItem.model_validate(s) for s in sessions]

    async def get_class_monitoring_sessions(
        self,
        user: User,
        class_id: uuid.UUID,
        *,
        limit: int = 50,
    ) -> list[ClassMonitoringSessionItem]:
        """Fetch live and completed monitoring sessions scoped to class_id."""
        await self.repo.verify_teacher_class_access(user, class_id)
        sessions = await self.repo.get_class_monitoring_sessions(
            class_id=class_id, limit=limit
        )
        return [ClassMonitoringSessionItem.model_validate(s) for s in sessions]

    async def list_alerts(
        self,
        user: User,
        class_id: uuid.UUID | None = None,
        status: str | None = None,
        severity: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> TeacherAlertsListResponse:
        """List alerts scoped to classes the teacher is authorized to inspect."""
        if class_id is not None:
            await self.repo.verify_teacher_class_access(user, class_id)

        alerts, total = await self.repo.get_alerts_for_teacher(
            user=user,
            class_id=class_id,
            status=status,
            severity=severity,
            page=page,
            page_size=page_size,
        )
        return TeacherAlertsListResponse(
            items=[_map_alert(a) for a in alerts],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def acknowledge_alert(
        self,
        user: User,
        alert_id: uuid.UUID,
        notes: str | None = None,
    ) -> TeacherAlertResponse:
        """Acknowledge an active alert and notify subscribers in real time."""
        alert = await self.repo.get_alert_by_id(alert_id)
        if not alert:
            raise NotFoundError(message="Alert not found")
        await self.repo.verify_teacher_class_access(user, alert.class_id)

        updated = await self.repo.acknowledge_alert(
            alert=alert,
            teacher=user,
            notes=notes,
        )

        resp = _map_alert(updated)
        await self.realtime.broadcast_to_class(
            class_id=alert.class_id,
            message={
                "event": "alert_acknowledged",
                "alert": resp.model_dump(mode="json"),
            },
        )
        return resp

    async def resolve_alert(
        self,
        user: User,
        alert_id: uuid.UUID,
        resolution_notes: str | None = None,
    ) -> TeacherAlertResponse:
        """Mark an alert as resolved with audit notes and broadcast update."""
        alert = await self.repo.get_alert_by_id(alert_id)
        if not alert:
            raise NotFoundError(message="Alert not found")
        await self.repo.verify_teacher_class_access(user, alert.class_id)

        updated = await self.repo.resolve_alert(
            alert=alert,
            teacher=user,
            resolution_notes=resolution_notes,
        )

        resp = _map_alert(updated)
        await self.realtime.broadcast_to_class(
            class_id=alert.class_id,
            message={
                "event": "alert_resolved",
                "alert": resp.model_dump(mode="json"),
            },
        )
        return resp

    async def evaluate_and_generate_alerts(
        self,
        user: User,
        class_id: uuid.UUID,
    ) -> list[TeacherAlertResponse]:
        """Evaluate class telemetry and generate coalesced operational alerts.

        Evaluates:
        1. Prolonged inactivity (> 7 days without attempts).
        2. Learning struggle (average score < 50% over multiple attempts).
        3. Observational monitoring signals from in-progress exam sessions.
        """
        await self.repo.verify_teacher_class_access(user, class_id)

        generated_alerts: list[TeacherAlert] = []

        # 1. Evaluate roster telemetry
        roster_items, _ = await self.repo.get_class_students_paginated(
            class_id=class_id, page=1, page_size=200
        )
        for item in roster_items:
            avg_score = item.get("average_score")
            completed_count = int(item.get("completed_lessons_count") or 0)
            student_id = item["student_id"]
            student_name = item.get("student_name", "Student")
            progress_pct = item.get("progress_percent", 0.0)

            # Check for low performance / struggle
            if (
                avg_score is not None
                and avg_score < self.settings.TEACHER_STRUGGLE_SCORE_THRESHOLD
                and completed_count > 0
            ):
                severity = (
                    AlertSeverity.HIGH.value
                    if avg_score < self.settings.TEACHER_HIGH_STRUGGLE_SCORE_THRESHOLD
                    else AlertSeverity.MEDIUM.value
                )
                msg = (
                    f"Student maintains average score of {avg_score}% "
                    f"with {completed_count} completed lessons."
                )
                alert, _ = await self.repo.create_or_coalesce_alert(
                    class_id=class_id,
                    student_id=student_id,
                    alert_type=AlertType.POOR_PERFORMANCE.value,
                    title=f"Learning struggle: {student_name}",
                    message=msg,
                    severity=severity,
                    signal_data={
                        "average_score": avg_score,
                        "progress_percent": progress_pct,
                    },
                )
                generated_alerts.append(alert)

            # Check for prolonged inactivity
            if item.get("learning_status") == "INACTIVE":
                msg = (
                    "Student has been inactive for more than "
                    f"{self.settings.TEACHER_INACTIVITY_THRESHOLD_DAYS} "
                    f"days: {student_name}."
                )
                alert, _ = await self.repo.create_or_coalesce_alert(
                    class_id=class_id,
                    student_id=student_id,
                    alert_type=AlertType.PROLONGED_INACTIVITY.value,
                    title=f"Prolonged inactivity: {student_name}",
                    message=msg,
                    severity=AlertSeverity.LOW.value,
                    signal_data={"last_activity_at": str(item.get("last_activity_at"))},
                )
                generated_alerts.append(alert)

        # 2. Evaluate active monitoring sessions
        live_sessions = await self.repo.get_live_monitoring_sessions(class_id=class_id)
        for live in live_sessions:
            if live["attention_status"] == "REVIEW_SUGGESTED":
                sig = live.get("latest_signal_type") or "telemetry flag"
                msg = (
                    f"Telemetry noted observational signals ({sig}). Review suggested."
                )
                alert, _ = await self.repo.create_or_coalesce_alert(
                    class_id=class_id,
                    student_id=live["student_id"],
                    alert_type=AlertType.MONITORING_ANOMALY.value,
                    title=f"Observation signal: {live['student_name']}",
                    message=msg,
                    severity=AlertSeverity.MEDIUM.value,
                    signal_data={
                        "session_id": str(live["session_id"]),
                        "assessment_title": live["assessment_title"],
                        "camera_state": live["camera_state"],
                        "latest_signal": sig,
                    },
                )
                generated_alerts.append(alert)

        # Broadcast new alert summary if any exist
        if generated_alerts:
            await self.realtime.broadcast_to_class(
                class_id=class_id,
                message={
                    "event": "alerts_evaluated",
                    "count": len(generated_alerts),
                },
            )

        return [_map_alert(a) for a in generated_alerts]

    async def create_intervention(
        self,
        user: User,
        payload: TeacherInterventionCreate,
    ) -> TeacherInterventionResponse:
        """Record a structured teacher intervention with audit trail."""
        await self.repo.verify_teacher_class_access(user, payload.class_id)

        enrolled = await self.repo.is_student_enrolled_in_class(
            class_id=payload.class_id,
            student_id=payload.student_id,
        )
        if not enrolled:
            raise NotFoundError(
                message="Student is not actively enrolled in this class"
            )

        linked_alert: TeacherAlert | None = None
        if payload.alert_id:
            linked_alert = await self.repo.get_alert_by_id(payload.alert_id)
            if not linked_alert:
                raise NotFoundError(message="Alert not found")
            if (
                linked_alert.class_id != payload.class_id
                or linked_alert.student_id != payload.student_id
            ):
                raise ForbiddenError(
                    message=(
                        "Alert does not belong to the specified class and student"
                    ),
                    code="ALERT_CLASS_MISMATCH",
                )

        intervention = await self.repo.create_intervention(
            teacher_id=user.id,
            student_id=payload.student_id,
            class_id=payload.class_id,
            intervention_type=payload.intervention_type,
            notes=payload.notes,
            alert_id=payload.alert_id,
            action_taken=payload.action_taken,
        )

        # If linked to a verified alert in this class, acknowledge automatically
        if linked_alert:
            await self.repo.acknowledge_alert(
                alert=linked_alert,
                teacher=user,
                notes=f"Intervention recorded: {payload.intervention_type}",
            )

        resp = _map_intervention(intervention, user)
        await self.realtime.broadcast_to_class(
            class_id=payload.class_id,
            message={
                "event": "intervention_created",
                "intervention": resp.model_dump(mode="json"),
            },
        )
        return resp

    async def list_interventions(
        self,
        user: User,
        class_id: uuid.UUID,
        student_id: uuid.UUID | None = None,
    ) -> list[TeacherInterventionResponse]:
        """Fetch audit log of interventions recorded for this class or student."""
        await self.repo.verify_teacher_class_access(user, class_id)
        interventions = await self.repo.get_interventions_for_class(class_id)
        if student_id:
            interventions = [i for i in interventions if i.student_id == student_id]
        return [_map_intervention(i) for i in interventions]
