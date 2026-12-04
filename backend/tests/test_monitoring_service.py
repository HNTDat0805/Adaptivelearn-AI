"""Unit tests for Phase 9 AI Observational Monitoring service layer."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.core.errors import ForbiddenError, NotFoundError, ValidationError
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
    MonitoringSessionStatus,
    SignalType,
)
from backend.app.schemas.monitoring import (
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
)
from backend.app.services.monitoring.service import MonitoringService


@pytest.fixture
async def db_session(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fixture providing an isolated SQLite database session factory."""
    db_file = tmp_path / "monitoring_service_test.db"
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
        for role_name in (SystemRole.USER, SystemRole.ADMIN):
            session.add(Role(name=role_name.value, description=f"Role {role_name}"))
        await session.commit()

    yield session_factory
    await engine.dispose()


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        APP_ENV="local",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
    )


@pytest.mark.asyncio
async def test_start_session_lifecycle(
    db_session: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """Verify session creation and stopping prior active sessions."""
    async with db_session() as session:
        student = User(
            email="service_student@test.com",
            full_name="Service Student",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="service_teacher@test.com",
            full_name="Service Teacher",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student, teacher])
        await session.flush()

        course = Course(
            title="Service Course",
            slug="service-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Service Assessment",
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

        service = MonitoringService(session, test_settings)

        # 1. Start first session
        mon_session1 = await service.start_session(
            attempt_id=attempt.id,
            student_id=student.id,
            camera_state=CameraState.CAMERA_AVAILABLE.value,
        )
        assert mon_session1.status == MonitoringSessionStatus.ACTIVE.value
        assert mon_session1.camera_state == CameraState.CAMERA_AVAILABLE.value

        # 2. Starting second session should gracefully finalize the first
        mon_session2 = await service.start_session(
            attempt_id=attempt.id,
            student_id=student.id,
            camera_state=CameraState.CAMERA_AVAILABLE.value,
        )
        assert mon_session2.id != mon_session1.id
        assert mon_session2.status == MonitoringSessionStatus.ACTIVE.value

        # Re-fetch session 1 and check it is STOPPED
        refetched_1 = await service._repo.get_session_by_id(mon_session1.id)
        assert refetched_1 is not None
        assert refetched_1.status == MonitoringSessionStatus.STOPPED.value


@pytest.mark.asyncio
async def test_start_session_validation_and_security(
    db_session: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """Verify attempt ownership validation and attempt status guards."""
    async with db_session() as session:
        student1 = User(
            email="s1@test.com",
            full_name="Student 1",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        student2 = User(
            email="s2@test.com",
            full_name="Student 2",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="t1@test.com",
            full_name="Teacher 1",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student1, student2, teacher])
        await session.flush()

        course = Course(
            title="Course S",
            slug="course-s",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Assessment S",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt1 = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student1.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        attempt_submitted = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student2.id,
            attempt_number=1,
            status=AttemptStatus.SUBMITTED.value,
        )
        session.add_all([attempt1, attempt_submitted])
        await session.commit()

        service = MonitoringService(session, test_settings)

        # 1. Non-existent attempt raises NotFoundError
        with pytest.raises(NotFoundError):
            await service.start_session(
                attempt_id=uuid.uuid4(),
                student_id=student1.id,
            )

        # 2. Student 2 cannot start monitoring for Student 1's attempt (ForbiddenError)
        with pytest.raises(ForbiddenError):
            await service.start_session(
                attempt_id=attempt1.id,
                student_id=student2.id,
            )

        # 3. Cannot start monitoring on submitted attempt (ValidationError)
        with pytest.raises(ValidationError):
            await service.start_session(
                attempt_id=attempt_submitted.id,
                student_id=student2.id,
            )


@pytest.mark.asyncio
async def test_signal_ingestion_and_anomaly_detection(
    db_session: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """Verify batch ingestion, detector normalization, and anomaly aggregation."""
    async with db_session() as session:
        student = User(
            email="ingest_student@test.com",
            full_name="Ingest Student",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="ingest_teacher@test.com",
            full_name="Ingest Teacher",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student, teacher])
        await session.flush()

        course = Course(
            title="Ingest Course",
            slug="ingest-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Ingest Assessment",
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

        service = MonitoringService(session, test_settings)
        mon_session = await service.start_session(
            attempt_id=attempt.id,
            student_id=student.id,
        )

        now = datetime.now(UTC)
        # Send a batch with multiple spaced face detections (server persistence)
        batch = ObservationSignalBatchCreate(
            signals=[
                ObservationSignalCreate(
                    signal_type=SignalType.FACE_PRESENT.value,
                    signal_value="face_1",
                    confidence=0.95,
                    timestamp=now - timedelta(seconds=4),
                    signal_metadata={
                        "camera_device_state": "CAMERA_ACTIVE",
                        "image_quality_state": "USABLE",
                        "lens_occlusion_state": "NONE",
                        "face_detection_state": "FACE_PRESENT",
                    },
                ),
                ObservationSignalCreate(
                    signal_type=SignalType.MULTIPLE_FACES.value,
                    signal_value="face_count_2",
                    confidence=0.88,
                    timestamp=now - timedelta(seconds=2),
                    signal_metadata={
                        "camera_device_state": "CAMERA_ACTIVE",
                        "image_quality_state": "USABLE",
                        "lens_occlusion_state": "NONE",
                        "face_detection_state": "MULTIPLE_FACES",
                    },
                ),
                ObservationSignalCreate(
                    signal_type=SignalType.MULTIPLE_FACES.value,
                    signal_value="face_count_2",
                    confidence=0.89,
                    timestamp=now,
                    signal_metadata={
                        "camera_device_state": "CAMERA_ACTIVE",
                        "image_quality_state": "USABLE",
                        "lens_occlusion_state": "NONE",
                        "face_detection_state": "MULTIPLE_FACES",
                    },
                ),
                ObservationSignalCreate(
                    signal_type=SignalType.CAMERA_STATE_CHANGED.value,
                    signal_value=CameraState.CAMERA_STREAM_STARTED.value,
                    confidence=1.0,
                    timestamp=now,
                ),
            ]
        )

        saved = await service.ingest_batch(
            session_id=mon_session.id,
            student_id=student.id,
            batch=batch,
        )

        # Batch should contain 4 incoming + 1 anomaly (ANOMALY_MULTIPLE_PERSONS)
        assert len(saved) == 5
        types = [s.signal_type for s in saved]
        assert SignalType.FACE_PRESENT.value in types
        assert SignalType.MULTIPLE_FACES.value in types
        assert SignalType.ANOMALY_MULTIPLE_PERSONS.value in types

        # Check session summary
        summary = await service.get_session_summary(
            session_id=mon_session.id,
            user_id=student.id,
        )
        assert summary.total_signals >= 4
        assert len(summary.anomalies) == 1
        assert (
            summary.anomalies[0].signal_type
            == SignalType.ANOMALY_MULTIPLE_PERSONS.value
        )


@pytest.mark.asyncio
async def test_session_detail_and_summary_idor_protection(
    db_session: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """Verify that student A cannot access student B's monitoring session."""
    async with db_session() as session:
        student_a = User(
            email="student_a@test.com",
            full_name="Student A",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        student_b = User(
            email="student_b@test.com",
            full_name="Student B",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        teacher = User(
            email="teacher_c@test.com",
            full_name="Teacher C",
            password_hash="hashed_pw_xyz",
            is_active=True,
        )
        session.add_all([student_a, student_b, teacher])
        await session.flush()

        course = Course(
            title="Course C",
            slug="course-c",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Assessment C",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt_a = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student_a.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add(attempt_a)
        await session.commit()

        service = MonitoringService(session, test_settings)
        mon_session_a = await service.start_session(
            attempt_id=attempt_a.id,
            student_id=student_a.id,
        )

        # 1. Student A can access their own session
        detail_a = await service.get_session_detail(
            session_id=mon_session_a.id,
            user_id=student_a.id,
        )
        assert detail_a.id == mon_session_a.id

        # 2. Student B CANNOT access Student A's session (ForbiddenError)
        with pytest.raises(ForbiddenError):
            await service.get_session_detail(
                session_id=mon_session_a.id,
                user_id=student_b.id,
            )

        with pytest.raises(ForbiddenError):
            await service.get_session_summary(
                session_id=mon_session_a.id,
                user_id=student_b.id,
            )

        # 3. Privileged user (Teacher/Admin) can access
        teacher_view = await service.get_session_detail(
            session_id=mon_session_a.id,
            user_id=teacher.id,
            is_privileged=True,
        )
        assert teacher_view.id == mon_session_a.id
