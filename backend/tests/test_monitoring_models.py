"""Unit and persistence tests for Phase 9 AI Observational Monitoring models."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.db.base import Base
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User
from backend.app.models.course import Course, CourseStatus
from backend.app.models.monitoring import (
    CameraState,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)


@pytest.fixture
async def db_session(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fixture providing an isolated SQLite database session factory."""
    db_file = tmp_path / "monitoring_models_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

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

    async with session_factory() as session:
        for role_name in (SystemRole.STUDENT, SystemRole.TEACHER, SystemRole.ADMIN):
            session.add(Role(name=role_name.value, description=f"Role {role_name}"))
        await session.commit()

    yield session_factory
    await engine.dispose()


def test_migration_0006_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify that Alembic migration 0006 upgrades and downgrades cleanly."""
    db_file = tmp_path / "alembic_test_0006.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to head (includes 0006)
    command.upgrade(alembic_cfg, "head")

    # Downgrade back to 0005
    command.downgrade(alembic_cfg, "0005_student_learning_experience")

    # Re-upgrade to head to ensure re-applicability
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_monitoring_session_and_signal_persistence(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Test full relational persistence of MonitoringSession and ObservationSignal."""
    async with db_session() as session:
        # Create student and teacher
        student = User(
            email="student_monitor@test.com",
            full_name="Monitoring Student",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="teacher_monitor@test.com",
            full_name="Monitoring Teacher",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student, teacher])
        await session.flush()

        course = Course(
            title="Monitoring Course",
            slug="monitoring-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Monitored Exam",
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
        await session.flush()

        # Create Monitoring Session
        mon_session = MonitoringSession(
            attempt_id=attempt.id,
            student_id=student.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=CameraState.CAMERA_AVAILABLE.value,
            client_metadata={"browser": "Chrome", "version": "128.0"},
        )
        session.add(mon_session)
        await session.flush()

        # Add Observation Signals
        sig1 = ObservationSignal(
            session_id=mon_session.id,
            attempt_id=attempt.id,
            student_id=student.id,
            signal_type=SignalType.FACE_PRESENT.value,
            signal_value="detected",
            confidence=0.98,
            timestamp=datetime.now(UTC),
            source="client_detector",
        )
        sig2 = ObservationSignal(
            session_id=mon_session.id,
            attempt_id=attempt.id,
            student_id=student.id,
            signal_type=SignalType.ATTENTION_DIVERTED.value,
            signal_value="looking_left",
            confidence=0.85,
            timestamp=datetime.now(UTC),
            source="client_detector",
        )
        session.add_all([sig1, sig2])
        await session.commit()

        # Query back and verify relations
        stmt = select(MonitoringSession).where(MonitoringSession.id == mon_session.id)
        result = await session.execute(stmt)
        fetched_session = result.scalar_one()

        assert fetched_session is not None
        assert fetched_session.status == MonitoringSessionStatus.ACTIVE.value
        assert fetched_session.camera_state == CameraState.CAMERA_AVAILABLE.value
        assert len(fetched_session.signals) == 2
        assert fetched_session.attempt.id == attempt.id
        assert fetched_session.student.id == student.id


@pytest.mark.asyncio
async def test_cascade_delete_integrity(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify that deleting an assessment attempt cascades and cleans up monitoring."""
    async with db_session() as session:
        student = User(
            email="cascade_student@test.com",
            full_name="Cascade Student",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="cascade_teacher@test.com",
            full_name="Cascade Teacher",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student, teacher])
        await session.flush()

        course = Course(
            title="Cascade Course",
            slug="cascade-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Cascade Assessment",
            assessment_type=AssessmentType.QUIZ.value,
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
        await session.flush()

        mon_session = MonitoringSession(
            attempt_id=attempt.id,
            student_id=student.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=CameraState.CAMERA_AVAILABLE.value,
        )
        session.add(mon_session)
        await session.flush()

        sig = ObservationSignal(
            session_id=mon_session.id,
            attempt_id=attempt.id,
            student_id=student.id,
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.92,
        )
        session.add(sig)
        await session.commit()

        session_id = mon_session.id
        signal_id = sig.id

        # Delete the assessment attempt
        await session.delete(attempt)
        await session.commit()

        # Verify cascade deletion
        res_session = await session.execute(
            select(MonitoringSession).where(MonitoringSession.id == session_id)
        )
        assert res_session.scalar_one_or_none() is None

        res_signal = await session.execute(
            select(ObservationSignal).where(ObservationSignal.id == signal_id)
        )
        assert res_signal.scalar_one_or_none() is None
