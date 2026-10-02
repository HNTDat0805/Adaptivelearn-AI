"""Unit and persistence model tests for the Assessment domain."""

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
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
    Question,
    QuestionDifficulty,
    QuestionOption,
    QuestionStatus,
    QuestionType,
)
from backend.app.models.auth import Role, SystemRole, User
from backend.app.models.course import Course, CourseStatus


@pytest.fixture
async def db_session(tmp_path: Path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fixture providing an isolated SQLite database session factory."""
    db_file = tmp_path / "assessment_models_test.db"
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

    # Seed baseline roles
    async with session_factory() as session:
        for role_name in (SystemRole.STUDENT, SystemRole.TEACHER, SystemRole.ADMIN):
            session.add(Role(name=role_name.value, description=f"Role {role_name}"))
        await session.commit()

    yield session_factory

    await engine.dispose()


@pytest.mark.asyncio
async def test_migration_0004_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify migration 0004 applies cleanly and downgrades reversibly."""
    import asyncio

    db_file = tmp_path / "alembic_assessment_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to head (0004)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    # Downgrade to 0003
    await asyncio.to_thread(
        command.downgrade, alembic_cfg, "0003_course_learning_management"
    )

    # Re-upgrade to head (0004)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")


@pytest.mark.asyncio
async def test_question_and_options_persistence(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify Question Bank entity persistence and cascade deletion of options."""
    async with db_session() as session:
        teacher = User(
            email="teacher_q@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher Q",
        )
        session.add(teacher)
        await session.flush()

        course = Course(
            title="Python Testing",
            slug="py-test",
            description="Course on pytest and DB tests",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        question = Question(
            course_id=course.id,
            creator_id=teacher.id,
            question_text="What is 2 + 2?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            difficulty=QuestionDifficulty.EASY.value,
            status=QuestionStatus.ACTIVE.value,
            explanation="Basic arithmetic: 2 + 2 = 4.",
        )
        session.add(question)
        await session.flush()

        opt1 = QuestionOption(
            question_id=question.id,
            option_text="3",
            is_correct=False,
            position=1,
        )
        opt2 = QuestionOption(
            question_id=question.id,
            option_text="4",
            is_correct=True,
            position=2,
        )
        session.add_all([opt1, opt2])
        await session.commit()

        # Query back
        stmt = select(Question).where(Question.id == question.id)
        loaded = await session.scalar(stmt)
        assert loaded is not None
        assert loaded.question_text == "What is 2 + 2?"
        assert len(loaded.options) == 2

        # Verify cascade deletion of options
        await session.delete(loaded)
        await session.commit()

        opt_stmt = select(QuestionOption).where(
            QuestionOption.question_id == question.id
        )
        remaining_options = (await session.scalars(opt_stmt)).all()
        assert len(remaining_options) == 0


@pytest.mark.asyncio
async def test_assessment_and_snapshot_question_immutability(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify assessment creation and snapshot immutability upon bank mutation."""
    async with db_session() as session:
        teacher = User(
            email="teacher_snap@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher Snap",
        )
        session.add(teacher)
        await session.flush()

        course = Course(
            title="Algorithms",
            slug="algo",
            description="Algorithms Course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        # 1. Create Question Bank item
        question = Question(
            course_id=course.id,
            creator_id=teacher.id,
            question_text="Original question text: What is O(1)?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            difficulty=QuestionDifficulty.MEDIUM.value,
            status=QuestionStatus.ACTIVE.value,
        )
        session.add(question)
        await session.flush()

        opt = QuestionOption(
            question_id=question.id,
            option_text="Constant time complexity",
            is_correct=True,
            position=1,
        )
        session.add(opt)
        await session.flush()

        # 2. Create Assessment
        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Algorithm Quiz 1",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            max_attempts=3,
            time_limit_minutes=30,
        )
        session.add(assessment)
        await session.flush()

        # 3. Attach Question with snapshot
        snapshot_options = [
            {
                "id": str(opt.id),
                "option_text": opt.option_text,
                "is_correct": True,
                "position": 1,
            }
        ]
        aq = AssessmentQuestion(
            assessment_id=assessment.id,
            question_id=question.id,
            points=10.0,
            position=1,
            question_type_snapshot=question.question_type,
            question_text_snapshot=question.question_text,
            options_snapshot=snapshot_options,
        )
        session.add(aq)
        await session.commit()

        # 4. Modify original Question Bank question and option
        question.question_text = "MODIFIED Question Text: What is O(N)?"
        opt.option_text = "Linear time complexity"
        await session.commit()

        # 5. Verify snapshot remains pristine
        loaded_aq = await session.scalar(
            select(AssessmentQuestion).where(
                AssessmentQuestion.assessment_id == assessment.id,
                AssessmentQuestion.question_id == question.id,
            )
        )
        assert loaded_aq is not None
        assert (
            loaded_aq.question_text_snapshot == "Original question text: What is O(1)?"
        )
        assert (
            loaded_aq.options_snapshot[0]["option_text"] == "Constant time complexity"
        )


@pytest.mark.asyncio
async def test_attempt_unique_constraint(
    db_session: async_sessionmaker[AsyncSession],
) -> None:
    """Verify unique constraint prevents duplicate attempt numbers for same student."""
    async with db_session() as session:
        teacher = User(
            email="teacher_uq@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Teacher UQ",
        )
        student = User(
            email="student_uq@adaptivelearn.ai",
            password_hash="argon2id$hashed",
            full_name="Student UQ",
        )
        session.add_all([teacher, student])
        await session.flush()

        course = Course(
            title="Math",
            slug="math",
            description="Math course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Math Exam",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        att1 = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add(att1)
        await session.commit()

        # Attempting to add duplicate attempt_number for same student and assessment
        att2 = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add(att2)
        with pytest.raises(IntegrityError):
            await session.commit()
