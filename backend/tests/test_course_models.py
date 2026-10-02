"""Unit and integration tests for Course & Learning persistence models and schema."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.db.base import Base
from backend.app.models.auth import Role, SystemRole, User
from backend.app.models.course import (
    Class,
    ClassStatus,
    ContentStatus,
    Course,
    CourseStatus,
    Document,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonStatus,
    Video,
)


@pytest.fixture
async def db_session(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fixture providing an isolated SQLite database session factory."""
    db_file = tmp_path / "models_test.db"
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

    # Seed baseline roles and a teacher user
    async with session_factory() as session:
        for role_name in (SystemRole.STUDENT, SystemRole.TEACHER, SystemRole.ADMIN):
            session.add(Role(name=role_name.value, description=f"Role {role_name}"))
        await session.commit()

    yield session_factory

    await engine.dispose()


@pytest.mark.asyncio
async def test_course_creation_and_attributes(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify Course entity persistence, default attributes, and relationships."""
    async with db_session() as session:
        teacher = User(
            email="teacher@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher A",
        )
        session.add(teacher)
        await session.flush()

        course = Course(
            title="Introduction to Machine Learning",
            slug="intro-to-ml",
            description="Foundations of ML and AI algorithms",
            creator_id=teacher.id,
            status=CourseStatus.DRAFT.value,
        )
        session.add(course)
        await session.commit()

        # Query back
        stmt = select(Course).where(Course.slug == "intro-to-ml")
        loaded = await session.scalar(stmt)
        assert loaded is not None
        assert loaded.title == "Introduction to Machine Learning"
        assert loaded.status == CourseStatus.DRAFT.value
        assert loaded.creator_id == teacher.id
        assert loaded.created_at is not None
        assert loaded.updated_at is not None


@pytest.mark.asyncio
async def test_course_slug_uniqueness_enforced(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify that duplicate course slugs trigger integrity constraints."""
    async with db_session() as session:
        teacher = User(
            email="teacher2@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher B",
        )
        session.add(teacher)
        await session.flush()

        c1 = Course(
            title="Python 101",
            slug="python-101",
            creator_id=teacher.id,
        )
        session.add(c1)
        await session.commit()

    async with db_session() as session:
        teacher_id = await session.scalar(
            select(User.id).where(User.email == "teacher2@adaptivelearn.ai")
        )
        assert teacher_id is not None
        c2 = Course(
            title="Python Advanced",
            slug="python-101",  # duplicate slug
            creator_id=teacher_id,
        )
        session.add(c2)
        with pytest.raises(IntegrityError):
            await session.commit()


@pytest.mark.asyncio
async def test_class_and_enrollment_lifecycle(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify Class cohort creation and unique student enrollment constraints."""
    async with db_session() as session:
        teacher = User(
            email="teacher3@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher C",
        )
        student = User(
            email="student1@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Student 1",
        )
        session.add_all([teacher, student])
        await session.flush()

        course = Course(
            title="Data Structures",
            slug="data-structures",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        class_ = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="Fall 2026 Cohort",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(class_)
        await session.flush()

        enrollment = Enrollment(
            student_id=student.id,
            class_id=class_.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add(enrollment)
        await session.commit()

        # Verify duplicate enrollment constraint
        dup_enrollment = Enrollment(
            student_id=student.id,
            class_id=class_.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add(dup_enrollment)
        with pytest.raises(IntegrityError):
            await session.commit()


@pytest.mark.asyncio
async def test_lesson_and_content_cascade_delete(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify that deleting a lesson cascades to its videos and documents."""
    async with db_session() as session:
        teacher = User(
            email="teacher4@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher D",
        )
        session.add(teacher)
        await session.flush()

        course = Course(
            title="Algorithms",
            slug="algorithms",
            creator_id=teacher.id,
        )
        session.add(course)
        await session.flush()

        lesson = Lesson(
            course_id=course.id,
            title="Sorting Algorithms",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add(lesson)
        await session.flush()

        video = Video(
            lesson_id=lesson.id,
            title="QuickSort Walkthrough",
            storage_path="videos/quicksort.mp4",
            duration_seconds=600,
            position=1,
            status=ContentStatus.PUBLISHED.value,
        )
        document = Document(
            lesson_id=lesson.id,
            title="Sorting Cheat Sheet",
            storage_path="docs/sorting.pdf",
            file_name="sorting.pdf",
            mime_type="application/pdf",
            file_size=10240,
            position=1,
            status=ContentStatus.PUBLISHED.value,
        )
        session.add_all([video, document])
        await session.commit()

        # Delete lesson
        await session.delete(lesson)
        await session.commit()

        # Verify cascade
        videos_left = await session.scalars(
            select(Video).where(Video.lesson_id == lesson.id)
        )
        docs_left = await session.scalars(
            select(Document).where(Document.lesson_id == lesson.id)
        )
        assert len(list(videos_left.all())) == 0
        assert len(list(docs_left.all())) == 0


@pytest.mark.asyncio
async def test_migration_0003_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify that migration 0003 applies cleanly and downgrades reversibly."""
    import asyncio

    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to head (0003)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    # Downgrade to 0002
    await asyncio.to_thread(command.downgrade, alembic_cfg, "0002_auth_rbac_schema")

    # Re-upgrade to head (0003)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")
