"""Resilience and fault-tolerance tests for Phase 9 AI Monitoring."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import Course, CourseStatus
from backend.app.models.monitoring import (
    SignalType,
)
from backend.app.schemas.monitoring import (
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
)
from backend.app.services.monitoring.service import MonitoringService


@pytest.fixture
async def resilience_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Fixture providing isolated SQLite database, app instance, and auth tokens."""
    db_file = tmp_path / "monitoring_resilience_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Monitoring Resilience Test)",
        APP_ENV="test",
        SECRET_KEY="test-resilience-secret-key-min-32-chars-long",
        JWT_SECRET_KEY="test-resilience-jwt-key-min-32-chars-long",
        DATABASE_URL=db_url,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
    )

    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)

    async with session_factory() as session:
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add(r_student)
        await session.flush()

        student = User(
            email="resilience_student@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Resilience Student",
            is_active=True,
        )
        session.add(student)
        await session.flush()
        session.add(UserRole(user_id=student.id, role_id=r_student.id))

        course = Course(
            title="Resilience Course",
            slug="resilience-course",
            creator_id=student.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=student.id,
            title="Resilience Assessment",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add(attempt)
        await session.commit()

        student_id = student.id
        attempt_id = attempt.id

    token = jwt_svc.create_access_token(
        subject=student_id,
        email="resilience_student@test.com",
        roles=[SystemRole.STUDENT.value],
    )

    app = create_app(custom_settings=settings)

    from backend.app.db.session import get_db_session

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db

    yield {
        "app": app,
        "token": token,
        "student_id": student_id,
        "attempt_id": attempt_id,
        "session_factory": session_factory,
        "settings": settings,
    }

    await engine.dispose()


@pytest.mark.asyncio
async def test_detector_failure_contained_gracefully(
    resilience_env: dict[str, Any],
) -> None:
    """Verify that detector errors do not crash telemetry ingestion."""
    session_factory = resilience_env["session_factory"]
    settings = resilience_env["settings"]
    student_id = resilience_env["student_id"]
    attempt_id = resilience_env["attempt_id"]

    async with session_factory() as session:
        service = MonitoringService(session, settings)
        mon_session = await service.start_session(
            attempt_id=attempt_id,
            student_id=student_id,
        )

        # Mock FacePresenceDetector to simulate native exception
        with patch.object(
            service._face_detector,
            "process_signal",
            side_effect=RuntimeError("Simulated CV library exception"),
        ):
            batch = ObservationSignalBatchCreate(
                signals=[
                    ObservationSignalCreate(
                        signal_type=SignalType.FACE_PRESENT.value,
                        confidence=0.9,
                    )
                ]
            )
            # Ingestion must not crash; raw signal should be persisted as fallback
            saved = await service.ingest_batch(
                session_id=mon_session.id,
                student_id=student_id,
                batch=batch,
            )
            assert len(saved) == 1
            assert saved[0].signal_type == SignalType.FACE_PRESENT.value


@pytest.mark.asyncio
async def test_anomaly_aggregator_failure_contained(
    resilience_env: dict[str, Any],
) -> None:
    """Verify that aggregator errors do not crash signal persistence."""
    session_factory = resilience_env["session_factory"]
    settings = resilience_env["settings"]
    student_id = resilience_env["student_id"]
    attempt_id = resilience_env["attempt_id"]

    async with session_factory() as session:
        service = MonitoringService(session, settings)
        mon_session = await service.start_session(
            attempt_id=attempt_id,
            student_id=student_id,
        )

        with patch.object(
            service._anomaly_aggregator,
            "evaluate_batch",
            side_effect=Exception("Aggregator timeout / queue failure"),
        ):
            batch = ObservationSignalBatchCreate(
                signals=[
                    ObservationSignalCreate(
                        signal_type=SignalType.GAZE_FORWARD.value,
                        confidence=0.9,
                    )
                ]
            )
            saved = await service.ingest_batch(
                session_id=mon_session.id,
                student_id=student_id,
                batch=batch,
            )
            assert len(saved) == 1


@pytest.mark.asyncio
async def test_stopped_session_ignores_telemetry_safely(
    resilience_env: dict[str, Any],
) -> None:
    """Verify late signals on stopped session are safely ignored."""
    session_factory = resilience_env["session_factory"]
    settings = resilience_env["settings"]
    student_id = resilience_env["student_id"]
    attempt_id = resilience_env["attempt_id"]

    async with session_factory() as session:
        service = MonitoringService(session, settings)
        mon_session = await service.start_session(
            attempt_id=attempt_id,
            student_id=student_id,
        )

        # Stop session
        await service.stop_session(session_id=mon_session.id, student_id=student_id)

        # Try to ingest signals into stopped session
        batch = ObservationSignalBatchCreate(
            signals=[
                ObservationSignalCreate(
                    signal_type=SignalType.FACE_PRESENT.value,
                    confidence=0.95,
                )
            ]
        )
        saved = await service.ingest_batch(
            session_id=mon_session.id,
            student_id=student_id,
            batch=batch,
        )
        assert len(saved) == 0  # Gracefully dropped
