"""Unified platform audit logging & data retention service.

Reuses the existing ``monitoring_audit_logs`` relational table (where
``session_id`` is nullable) to avoid redundant schema proliferation while
persisting structured, sanitized security, authentication, RBAC, and LMS audit
events and enforcing configured DATA_RETENTION_* policies.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.core.logging import get_logger
from backend.app.models.assessment import AssessmentAttempt, AttemptStatus
from backend.app.models.auth import User
from backend.app.models.course import Enrollment, EnrollmentStatus
from backend.app.models.monitoring import (
    MonitoringAuditLog,
    MonitoringSession,
    MonitoringSessionStatus,
)

logger = get_logger(__name__)

_SENSITIVE_METADATA_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "new_password",
        "old_password",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "secret_key",
        "api_key",
        "authorization",
        "cookie",
    }
)


def sanitize_audit_metadata(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Recursively strip or redact secret/token/password keys from audit metadata."""
    if raw is None:
        return None
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        lowered = str(k).lower()
        if lowered in _SENSITIVE_METADATA_KEYS or any(
            s in lowered for s in ("password", "secret", "token", "api_key")
        ):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_audit_metadata(v)
        elif isinstance(v, list):
            cleaned[k] = [
                sanitize_audit_metadata(item) if isinstance(item, dict) else item
                for item in v
            ]
        else:
            cleaned[k] = v
    return cleaned


async def record_audit_event(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    session_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> MonitoringAuditLog:
    """Persist an immutable, secret-sanitized audit entry in monitoring_audit_logs."""
    entry = MonitoringAuditLog(
        actor_user_id=actor_user_id,
        session_id=session_id,
        action=action[:64],
        resource_type=resource_type[:64],
        resource_id=str(resource_id)[:64] if resource_id is not None else None,
        audit_metadata=sanitize_audit_metadata(metadata),
    )
    db.add(entry)
    if commit:
        await db.commit()
        await db.refresh(entry)
    else:
        await db.flush()
    return entry


async def list_audit_logs(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    since: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[MonitoringAuditLog, str | None]], int]:
    """Query structured audit logs newest-first with optional filters."""
    filters: list[Any] = []
    if actor_user_id is not None:
        filters.append(MonitoringAuditLog.actor_user_id == actor_user_id)
    if action:
        filters.append(MonitoringAuditLog.action == action.strip())
    if resource_type:
        filters.append(MonitoringAuditLog.resource_type == resource_type.strip())
    if since is not None:
        filters.append(MonitoringAuditLog.created_at >= since)

    count_stmt = select(func.count(MonitoringAuditLog.id)).where(*filters)
    total = int(await db.scalar(count_stmt) or 0)

    offset = (page - 1) * page_size
    stmt = (
        select(MonitoringAuditLog, User.email)
        .outerjoin(User, MonitoringAuditLog.actor_user_id == User.id)
        .where(*filters)
        .order_by(MonitoringAuditLog.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = [(row[0], row[1]) for row in (await db.execute(stmt)).all()]
    return rows, total


async def execute_data_retention_purge(
    db: AsyncSession,
    settings: Settings,
    *,
    actor_user_id: uuid.UUID | None,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """Safely enforce DATA_RETENTION_* policies without touching active data.

    Retention boundaries:
    - DATA_RETENTION_AUDIT_LOGS_DAYS: deletes audit logs strictly older than cutoff.
    - DATA_RETENTION_ANALYTICS_DAYS: deletes abandoned EXPIRED assessment attempts
      without graded outcomes older than cutoff (preserving all GRADED results).
    - DATA_RETENTION_STUDENT_DATA_DAYS: deletes old DROPPED enrollments older than
      cutoff (preserving ACTIVE enrollments and user accounts), plus expired
      non-active MonitoringSessions older than MONITORING_RETENTION_DAYS.
    """
    now = now_override or datetime.now(UTC)

    audit_cutoff = now - timedelta(days=settings.DATA_RETENTION_AUDIT_LOGS_DAYS)
    analytics_cutoff = now - timedelta(days=settings.DATA_RETENTION_ANALYTICS_DAYS)
    student_cutoff = now - timedelta(days=settings.DATA_RETENTION_STUDENT_DATA_DAYS)
    monitoring_cutoff = now - timedelta(days=settings.MONITORING_RETENTION_DAYS)

    # 1. Purge expired non-active monitoring sessions (cascades signals/aggregates)
    mon_res = await db.execute(
        delete(MonitoringSession).where(
            MonitoringSession.status != MonitoringSessionStatus.ACTIVE.value,
            MonitoringSession.created_at < monitoring_cutoff,
        )
    )
    monitoring_purged = int(mon_res.rowcount or 0)  # type: ignore[attr-defined]

    # 2. Purge abandoned EXPIRED attempts beyond analytics retention (keep GRADED)
    att_res = await db.execute(
        delete(AssessmentAttempt).where(
            AssessmentAttempt.status == AttemptStatus.EXPIRED.value,
            AssessmentAttempt.created_at < analytics_cutoff,
        )
    )
    expired_attempts_purged = int(att_res.rowcount or 0)  # type: ignore[attr-defined]

    # 3. Purge historical DROPPED enrollments beyond student data retention
    enr_res = await db.execute(
        delete(Enrollment).where(
            Enrollment.status == EnrollmentStatus.DROPPED.value,
            Enrollment.updated_at < student_cutoff,
        )
    )
    dropped_enrollments_purged = int(enr_res.rowcount or 0)  # type: ignore[attr-defined]

    # 4. Purge historical audit logs older than audit retention cutoff
    aud_res = await db.execute(
        delete(MonitoringAuditLog).where(MonitoringAuditLog.created_at < audit_cutoff)
    )
    audit_logs_purged = int(aud_res.rowcount or 0)  # type: ignore[attr-defined]

    summary = {
        "audit_logs_purged": audit_logs_purged,
        "expired_attempts_purged": expired_attempts_purged,
        "dropped_enrollments_purged": dropped_enrollments_purged,
        "monitoring_sessions_purged": monitoring_purged,
        "executed_at": now,
    }

    await record_audit_event(
        db,
        actor_user_id=actor_user_id,
        action="DATA_RETENTION_PURGE",
        resource_type="SystemRetention",
        metadata={
            "audit_logs_purged": audit_logs_purged,
            "expired_attempts_purged": expired_attempts_purged,
            "dropped_enrollments_purged": dropped_enrollments_purged,
            "monitoring_sessions_purged": monitoring_purged,
        },
        commit=True,
    )
    logger.info("Data retention purge executed: %s", summary)
    return summary
