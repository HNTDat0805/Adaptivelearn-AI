"""Application entrypoint and FastAPI application factory for AdaptiveLearn AI."""

import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import bindparam, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from starlette.middleware.cors import CORSMiddleware

from backend.app.api.v1.endpoints.health import router as health_router
from backend.app.api.v1.router import api_v1_router
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import setup_exception_handlers
from backend.app.core.logging import configure_logging, get_logger
from backend.app.core.middleware import (
    RequestCorrelationMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from backend.app.db.session import (
    close_db_engine,
    get_async_engine,
    get_session_factory,
    warm_db_pool,
)
from backend.app.infrastructure.redis import close_redis_pool, get_redis_pool
from backend.app.infrastructure.storage import get_storage_service

logger = get_logger(__name__)

_SPA_ROUTE_PATTERNS: tuple[str, ...] = (
    "/",
    "/login",
    "/signup",
    "/recover-password",
    "/reset-password",
    "/courses",
    "/courses/{subpath:path}",
    "/assessments",
    "/assessments/{subpath:path}",
    "/classes",
    "/classes/{subpath:path}",
    "/classroom/{subpath:path}",
    "/teacher",
    "/teacher/{subpath:path}",
    "/admin",
    "/admin/{subpath:path}",
    "/analytics",
    "/history",
    "/settings",
    "/user/{subpath:path}",
)


class _ResilientAssetStaticFiles(StaticFiles):
    """StaticFiles mount with fallback for cached stale Vite bundle hashes."""

    _FALLBACK_PATTERNS: tuple[tuple[str, str], ...] = (
        ("index-", ".js"),
        ("index-", ".css"),
        ("vision_bundle-", ".js"),
    )

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        full_path, stat_result = super().lookup_path(path)
        if stat_result is not None:
            return full_path, stat_result

        clean_name = Path(path).name
        if "/" not in path.strip("/") and clean_name == path.strip("/"):
            for prefix, suffix in self._FALLBACK_PATTERNS:
                if clean_name.startswith(prefix) and clean_name.endswith(suffix):
                    base_dir = Path(str(self.directory))
                    candidates = sorted(
                        base_dir.glob(f"{prefix}*{suffix}"),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                    if candidates:
                        target = candidates[0].resolve()
                        return str(target), os.stat(target)
        return full_path, stat_result


def _mount_frontend_spa(application: FastAPI) -> None:
    """Mount compiled Vite SPA assets and client routes when bundle is present."""
    frontend_dir = Path(__file__).resolve().parent / "frontend"
    index_file = frontend_dir / "index.html"
    if not index_file.is_file():
        return

    assets_dir = frontend_dir / "assets"
    if assets_dir.is_dir():
        application.mount(
            "/assets",
            _ResilientAssetStaticFiles(directory=str(assets_dir)),
            name="frontend-assets",
        )

    mediapipe_dir = frontend_dir / "mediapipe"
    if mediapipe_dir.is_dir():
        application.mount(
            "/mediapipe",
            StaticFiles(directory=str(mediapipe_dir)),
            name="frontend-mediapipe",
        )

    models_dir = frontend_dir / "models"
    public_models_dir = (
        Path(__file__).resolve().parents[2] / "frontend" / "public" / "models"
    )
    resolved_models_dir: Path | None = None
    if (models_dir / "face_landmarker.task").is_file():
        resolved_models_dir = models_dir
    elif (public_models_dir / "face_landmarker.task").is_file():
        resolved_models_dir = public_models_dir
    elif models_dir.is_dir():
        resolved_models_dir = models_dir

    if resolved_models_dir is not None:
        application.mount(
            "/models",
            StaticFiles(directory=str(resolved_models_dir)),
            name="frontend-models",
        )

    async def _serve_spa_index(subpath: str = "") -> FileResponse:
        _ = subpath
        return FileResponse(
            index_file,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    for pattern in _SPA_ROUTE_PATTERNS:
        application.add_api_route(
            pattern,
            _serve_spa_index,
            methods=["GET"],
            include_in_schema=False,
        )


async def _ensure_exam_proctoring_schema_columns(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently add exam proctoring columns on pre-existing serverless DBs."""
    if is_postgres:
        async with engine.connect() as conn:
            found_count = int(
                (
                    await conn.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.columns "
                            "WHERE table_schema = current_schema() AND ("
                            "(table_name = 'assessments' AND column_name IN "
                            "('require_camera', 'prevent_tab_switch', "
                            "'max_violations')) OR ("
                            "table_name = 'assessment_attempts' AND column_name IN "
                            "('violation_count', 'violation_events', "
                            "'auto_submitted_reason')))"
                        )
                    )
                ).scalar_one()
            )
            if found_count >= 6:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            has_req_col = bool(
                (
                    await conn.execute(
                        text(
                            "SELECT EXISTS(SELECT 1 FROM information_schema.columns "
                            "WHERE table_schema = current_schema() "
                            "AND table_name = 'assessments' "
                            "AND column_name = 'require_camera')"
                        )
                    )
                ).scalar_one()
            )
            await conn.execute(
                text(
                    "ALTER TABLE assessments ADD COLUMN IF NOT EXISTS "
                    "require_camera BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE assessments ADD COLUMN IF NOT EXISTS "
                    "prevent_tab_switch BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE assessments ADD COLUMN IF NOT EXISTS "
                    "max_violations INTEGER NOT NULL DEFAULT 3"
                )
            )
            if not has_req_col:
                await conn.execute(
                    text(
                        "UPDATE assessments SET require_camera = TRUE, "
                        "prevent_tab_switch = TRUE WHERE assessment_type = 'EXAM'"
                    )
                )
            await conn.execute(
                text(
                    "ALTER TABLE assessment_attempts ADD COLUMN IF NOT EXISTS "
                    "violation_count INTEGER NOT NULL DEFAULT 0"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE assessment_attempts "
                    "ADD COLUMN IF NOT EXISTS violation_events JSONB"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE assessment_attempts "
                    "ADD COLUMN IF NOT EXISTS auto_submitted_reason VARCHAR(255)"
                )
            )
        return True

    altered = False
    async with engine.begin() as conn:
        ass_cols = {
            row[1]
            for row in (
                await conn.execute(text("PRAGMA table_info(assessments)"))
            ).all()
        }
        if ass_cols:
            if "require_camera" not in ass_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessments "
                        "ADD COLUMN require_camera BOOLEAN NOT NULL DEFAULT 0"
                    )
                )
                altered = True
                backfill_exam = True
            else:
                backfill_exam = False
            if "prevent_tab_switch" not in ass_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessments "
                        "ADD COLUMN prevent_tab_switch BOOLEAN NOT NULL DEFAULT 0"
                    )
                )
                altered = True
            if "max_violations" not in ass_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessments "
                        "ADD COLUMN max_violations INTEGER NOT NULL DEFAULT 3"
                    )
                )
                altered = True
            if backfill_exam:
                await conn.execute(
                    text(
                        "UPDATE assessments SET require_camera = 1, "
                        "prevent_tab_switch = 1 WHERE assessment_type = 'EXAM'"
                    )
                )

        att_cols = {
            row[1]
            for row in (
                await conn.execute(text("PRAGMA table_info(assessment_attempts)"))
            ).all()
        }
        if att_cols:
            if "violation_count" not in att_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessment_attempts "
                        "ADD COLUMN violation_count INTEGER NOT NULL DEFAULT 0"
                    )
                )
                altered = True
            if "violation_events" not in att_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessment_attempts "
                        "ADD COLUMN violation_events JSON"
                    )
                )
                altered = True
            if "auto_submitted_reason" not in att_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE assessment_attempts "
                        "ADD COLUMN auto_submitted_reason VARCHAR(255)"
                    )
                )
                altered = True

    return altered


async def _ensure_classroom_signals_table(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently create classroom_signals table on pre-existing serverless DBs."""
    if is_postgres:
        async with engine.connect() as conn:
            table_ref = (
                await conn.execute(
                    text("SELECT to_regclass('public.classroom_signals')")
                )
            ).scalar_one_or_none()
            if table_ref is not None:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            table_ref = (
                await conn.execute(
                    text("SELECT to_regclass('public.classroom_signals')")
                )
            ).scalar_one_or_none()
            if table_ref is not None:
                return False
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS classroom_signals ("
                    "id BIGSERIAL PRIMARY KEY, "
                    "session_id UUID NOT NULL REFERENCES classroom_sessions(id) "
                    "ON DELETE CASCADE, "
                    "sender_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                    "target_user_id UUID REFERENCES users(id) ON DELETE CASCADE, "
                    "signal_type VARCHAR(64) NOT NULL, "
                    "payload_json TEXT, "
                    "created_at TIMESTAMPTZ NOT NULL"
                    ")"
                )
            )
            for idx_sql in (
                "CREATE INDEX IF NOT EXISTS ix_classroom_signals_session_id "
                "ON classroom_signals (session_id)",
                "CREATE INDEX IF NOT EXISTS ix_classroom_signals_sender_id "
                "ON classroom_signals (sender_id)",
                "CREATE INDEX IF NOT EXISTS ix_classroom_signals_target_user_id "
                "ON classroom_signals (target_user_id)",
                "CREATE INDEX IF NOT EXISTS ix_classroom_signals_created_at "
                "ON classroom_signals (created_at)",
                "CREATE INDEX IF NOT EXISTS ix_classroom_signals_session_id_id "
                "ON classroom_signals (session_id, id)",
            ):
                await conn.execute(text(idx_sql))
        return True

    async with engine.connect() as conn:
        exists_row = (
            await conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='classroom_signals'"
                )
            )
        ).first()
        if exists_row is not None:
            return False

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS classroom_signals ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "session_id CHAR(32) NOT NULL REFERENCES classroom_sessions(id) "
                "ON DELETE CASCADE, "
                "sender_id CHAR(32) NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                "target_user_id CHAR(32) REFERENCES users(id) ON DELETE CASCADE, "
                "signal_type VARCHAR(64) NOT NULL, "
                "payload_json TEXT, "
                "created_at DATETIME NOT NULL"
                ")"
            )
        )
        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS ix_classroom_signals_session_id "
            "ON classroom_signals (session_id)",
            "CREATE INDEX IF NOT EXISTS ix_classroom_signals_sender_id "
            "ON classroom_signals (sender_id)",
            "CREATE INDEX IF NOT EXISTS ix_classroom_signals_target_user_id "
            "ON classroom_signals (target_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_classroom_signals_created_at "
            "ON classroom_signals (created_at)",
            "CREATE INDEX IF NOT EXISTS ix_classroom_signals_session_id_id "
            "ON classroom_signals (session_id, id)",
        ):
            await conn.execute(text(idx_sql))
    return True


async def _ensure_proctor_signals_table(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently create proctor_signals table on pre-existing serverless DBs."""
    if is_postgres:
        async with engine.connect() as conn:
            table_ref = (
                await conn.execute(text("SELECT to_regclass('public.proctor_signals')"))
            ).scalar_one_or_none()
            if table_ref is not None:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            table_ref = (
                await conn.execute(text("SELECT to_regclass('public.proctor_signals')"))
            ).scalar_one_or_none()
            if table_ref is not None:
                return False
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS proctor_signals ("
                    "id BIGSERIAL PRIMARY KEY, "
                    "session_id UUID NOT NULL REFERENCES monitoring_sessions(id) "
                    "ON DELETE CASCADE, "
                    "sender_role VARCHAR(16) NOT NULL, "
                    "watcher_id VARCHAR(64), "
                    "signal_type VARCHAR(64) NOT NULL, "
                    "payload_json TEXT, "
                    "created_at TIMESTAMPTZ NOT NULL"
                    ")"
                )
            )
            for idx_sql in (
                "CREATE INDEX IF NOT EXISTS ix_proctor_signals_session_id "
                "ON proctor_signals (session_id)",
                "CREATE INDEX IF NOT EXISTS ix_proctor_signals_watcher_id "
                "ON proctor_signals (watcher_id)",
                "CREATE INDEX IF NOT EXISTS ix_proctor_signals_created_at "
                "ON proctor_signals (created_at)",
                "CREATE INDEX IF NOT EXISTS ix_proctor_signals_session_id_id "
                "ON proctor_signals (session_id, id)",
            ):
                await conn.execute(text(idx_sql))
        return True

    async with engine.connect() as conn:
        exists_row = (
            await conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='proctor_signals'"
                )
            )
        ).first()
        if exists_row is not None:
            return False

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS proctor_signals ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "session_id CHAR(32) NOT NULL REFERENCES monitoring_sessions(id) "
                "ON DELETE CASCADE, "
                "sender_role VARCHAR(16) NOT NULL, "
                "watcher_id VARCHAR(64), "
                "signal_type VARCHAR(64) NOT NULL, "
                "payload_json TEXT, "
                "created_at DATETIME NOT NULL"
                ")"
            )
        )
        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS ix_proctor_signals_session_id "
            "ON proctor_signals (session_id)",
            "CREATE INDEX IF NOT EXISTS ix_proctor_signals_watcher_id "
            "ON proctor_signals (watcher_id)",
            "CREATE INDEX IF NOT EXISTS ix_proctor_signals_created_at "
            "ON proctor_signals (created_at)",
            "CREATE INDEX IF NOT EXISTS ix_proctor_signals_session_id_id "
            "ON proctor_signals (session_id, id)",
        ):
            await conn.execute(text(idx_sql))
    return True


async def _ensure_teacher_student_roles_migrated(
    engine: AsyncEngine,
    *,
    is_postgres: bool,
    settings: Settings | None = None,
) -> bool:
    """Idempotently seed STUDENT/TEACHER roles and pin default user1/user2 roles."""
    cfg = settings or get_settings()
    teacher_emails = {
        (cfg.resolved_first_user_1 or "user1@adaptivelearn.ai").strip().lower(),
        "user1@adaptivelearn.ai",
        "user@adaptivelearn.ai",
    }
    student_emails = {
        (cfg.FIRST_USER_2 or "user2@adaptivelearn.ai").strip().lower(),
        "user2@adaptivelearn.ai",
    } - teacher_emails
    tracked_emails = sorted(teacher_emails | student_emails)

    async with engine.connect() as conn:
        role_count = int(
            (
                await conn.execute(
                    text(
                        "SELECT COUNT(*) FROM roles "
                        "WHERE name IN ('STUDENT', 'TEACHER')"
                    )
                )
            ).scalar_one()
        )
        legacy_assignments = int(
            (
                await conn.execute(
                    text(
                        "SELECT COUNT(*) FROM user_roles ur "
                        "JOIN roles r ON ur.role_id = r.id WHERE r.name = 'USER'"
                    )
                )
            ).scalar_one()
        )
        tracked_rows = (
            await conn.execute(
                text(
                    "SELECT LOWER(u.email) AS email, r.name AS role_name "
                    "FROM users u "
                    "LEFT JOIN user_roles ur ON ur.user_id = u.id "
                    "LEFT JOIN roles r ON r.id = ur.role_id "
                    "WHERE LOWER(u.email) IN :emails"
                ).bindparams(bindparam("emails", expanding=True)),
                {"emails": tracked_emails},
            )
        ).all()

    roles_by_email: dict[str, set[str]] = {}
    for email_val, role_name in tracked_rows:
        em = str(email_val).lower()
        roles_by_email.setdefault(em, set())
        if role_name is not None:
            roles_by_email[em].add(str(role_name))

    default_mismatch = False
    for em, assigned in roles_by_email.items():
        non_admin = assigned - {"ADMIN"}
        expected = {"TEACHER"} if em in teacher_emails else {"STUDENT"}
        if non_admin != expected:
            default_mismatch = True
            break

    if role_count >= 2 and legacy_assignments == 0 and not default_mismatch:
        return False

    from backend.app.core.authorization import (
        STUDENT_PERMISSIONS,
        TEACHER_PERMISSIONS,
        SystemPermission,
        SystemRole,
    )
    from backend.app.models.auth import (
        Permission,
        Role,
        RolePermission,
        User,
        UserRole,
    )

    changed = False
    async with AsyncSession(engine, expire_on_commit=False) as session:
        async with session.begin():
            if is_postgres:
                await session.execute(text("SELECT pg_advisory_xact_lock(742819)"))

            perm_map: dict[str, Permission] = {
                p.name: p for p in (await session.scalars(select(Permission))).all()
            }
            for perm_enum in SystemPermission:
                if perm_enum.value not in perm_map:
                    p_obj = Permission(
                        name=perm_enum.value,
                        description=f"Permission for {perm_enum.value}",
                    )
                    session.add(p_obj)
                    await session.flush()
                    perm_map[perm_enum.value] = p_obj
                    changed = True

            role_map: dict[str, Role] = {
                r.name: r for r in (await session.scalars(select(Role))).all()
            }
            target_specs: tuple[
                tuple[SystemRole, str, frozenset[SystemPermission]], ...
            ] = (
                (
                    SystemRole.STUDENT,
                    "Student Role (Learning & Assessment Taking)",
                    STUDENT_PERMISSIONS,
                ),
                (
                    SystemRole.TEACHER,
                    "Teacher Role (Course, Class, Assessment & Proctoring Management)",
                    TEACHER_PERMISSIONS,
                ),
            )
            for role_enum, desc, role_perms in target_specs:
                role_obj = role_map.get(role_enum.value)
                if role_obj is None:
                    role_obj = Role(name=role_enum.value, description=desc)
                    session.add(role_obj)
                    await session.flush()
                    role_map[role_enum.value] = role_obj
                    changed = True

                existing_rp = set(
                    (
                        await session.scalars(
                            select(RolePermission.permission_id).where(
                                RolePermission.role_id == role_obj.id
                            )
                        )
                    ).all()
                )
                for p_enum in role_perms:
                    pid = perm_map[p_enum.value].id
                    if pid not in existing_rp:
                        session.add(
                            RolePermission(role_id=role_obj.id, permission_id=pid)
                        )
                        existing_rp.add(pid)
                        changed = True

            legacy_user_role = role_map.get(SystemRole.USER.value)
            student_role = role_map[SystemRole.STUDENT.value]
            teacher_role = role_map[SystemRole.TEACHER.value]
            if legacy_user_role is not None:
                legacy_links = list(
                    (
                        await session.scalars(
                            select(UserRole).where(
                                UserRole.role_id == legacy_user_role.id
                            )
                        )
                    ).all()
                )
                if legacy_links:
                    educator_ids: set[uuid.UUID] = set(
                        (
                            await session.scalars(
                                select(User.id).where(
                                    func.lower(User.email).in_(sorted(teacher_emails))
                                )
                            )
                        ).all()
                    )
                    forced_student_ids: set[uuid.UUID] = set(
                        (
                            await session.scalars(
                                select(User.id).where(
                                    func.lower(User.email).in_(sorted(student_emails))
                                )
                            )
                        ).all()
                    )
                    for tbl, col in (
                        ("courses", "creator_id"),
                        ("classes", "teacher_id"),
                        ("assessments", "creator_id"),
                        ("questions", "creator_id"),
                        ("classroom_sessions", "host_id"),
                    ):
                        try:
                            rows = (
                                await session.execute(
                                    text(
                                        f"SELECT DISTINCT {col} FROM {tbl} "
                                        f"WHERE {col} IS NOT NULL"
                                    )
                                )
                            ).all()
                            for row in rows:
                                if row[0] is not None:
                                    educator_ids.add(
                                        row[0]
                                        if isinstance(row[0], uuid.UUID)
                                        else uuid.UUID(str(row[0]))
                                    )
                        except Exception:
                            pass
                    educator_ids.difference_update(forced_student_ids)

                    existing_target_pairs: set[tuple[uuid.UUID, uuid.UUID]] = {
                        (row[0], row[1])
                        for row in (
                            await session.execute(
                                select(UserRole.user_id, UserRole.role_id).where(
                                    UserRole.role_id.in_(
                                        (student_role.id, teacher_role.id)
                                    )
                                )
                            )
                        ).all()
                    }
                    for link in legacy_links:
                        target_rid = (
                            teacher_role.id
                            if link.user_id in educator_ids
                            else student_role.id
                        )
                        if (link.user_id, target_rid) not in existing_target_pairs:
                            session.add(
                                UserRole(user_id=link.user_id, role_id=target_rid)
                            )
                            existing_target_pairs.add((link.user_id, target_rid))
                        await session.delete(link)
                    changed = True

            # Strictly enforce pinned roles: user1 -> TEACHER, user2 -> STUDENT
            tracked_users = list(
                (
                    await session.scalars(
                        select(User).where(func.lower(User.email).in_(tracked_emails))
                    )
                ).all()
            )
            if tracked_users:
                tracked_user_ids = [u.id for u in tracked_users]
                user_role_links = list(
                    (
                        await session.scalars(
                            select(UserRole).where(
                                UserRole.user_id.in_(tracked_user_ids)
                            )
                        )
                    ).all()
                )
                links_by_uid: dict[uuid.UUID, list[UserRole]] = {}
                for ur in user_role_links:
                    links_by_uid.setdefault(ur.user_id, []).append(ur)
                non_admin_role_ids = {
                    student_role.id,
                    teacher_role.id,
                }
                if legacy_user_role is not None:
                    non_admin_role_ids.add(legacy_user_role.id)

                for user_obj in tracked_users:
                    target_rid = (
                        teacher_role.id
                        if user_obj.email.strip().lower() in teacher_emails
                        else student_role.id
                    )
                    has_target = False
                    for ur in links_by_uid.get(user_obj.id, []):
                        if ur.role_id == target_rid:
                            has_target = True
                        elif ur.role_id in non_admin_role_ids:
                            await session.delete(ur)
                            changed = True
                    if not has_target:
                        session.add(UserRole(user_id=user_obj.id, role_id=target_rid))
                        changed = True

    return changed


async def _ensure_gemini_monitoring_cleaned(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently drop legacy gemini_analyses table and config columns."""
    if is_postgres:
        async with engine.connect() as conn:
            has_table = bool(
                (
                    await conn.execute(
                        text("SELECT to_regclass('public.gemini_analyses') IS NOT NULL")
                    )
                ).scalar_one()
            )
            has_cols = int(
                (
                    await conn.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.columns "
                            "WHERE table_schema = current_schema() "
                            "AND table_name = 'monitoring_configurations' "
                            "AND column_name IN ("
                            "'gemini_analysis_enabled', "
                            "'gemini_analysis_interval_seconds')"
                        )
                    )
                ).scalar_one()
            )
            if not has_table and has_cols == 0:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            await conn.execute(text("DROP TABLE IF EXISTS gemini_analyses CASCADE"))
            cfg_table = (
                await conn.execute(
                    text("SELECT to_regclass('public.monitoring_configurations')")
                )
            ).scalar_one_or_none()
            if cfg_table is not None:
                await conn.execute(
                    text(
                        "ALTER TABLE monitoring_configurations "
                        "DROP COLUMN IF EXISTS gemini_analysis_enabled"
                    )
                )
                await conn.execute(
                    text(
                        "ALTER TABLE monitoring_configurations "
                        "DROP COLUMN IF EXISTS gemini_analysis_interval_seconds"
                    )
                )
        return True

    altered = False
    async with engine.begin() as conn:
        gem_table = (
            await conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='gemini_analyses'"
                )
            )
        ).first()
        if gem_table is not None:
            await conn.execute(text("DROP TABLE IF EXISTS gemini_analyses"))
            altered = True

        cfg_cols = {
            row[1]
            for row in (
                await conn.execute(text("PRAGMA table_info(monitoring_configurations)"))
            ).all()
        }
        for col_name in (
            "gemini_analysis_enabled",
            "gemini_analysis_interval_seconds",
        ):
            if col_name in cfg_cols:
                await conn.execute(
                    text(
                        f"ALTER TABLE monitoring_configurations DROP COLUMN {col_name}"
                    )
                )
                altered = True
    return altered


async def _ensure_monitoring_duration_columns(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently add head_down and eye_closure duration columns."""
    if is_postgres:
        async with engine.connect() as conn:
            cfg_table = (
                await conn.execute(
                    text("SELECT to_regclass('public.monitoring_configurations')")
                )
            ).scalar_one_or_none()
            if cfg_table is None:
                return False
            found_count = int(
                (
                    await conn.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.columns "
                            "WHERE table_schema = current_schema() "
                            "AND table_name = 'monitoring_configurations' "
                            "AND column_name IN ("
                            "'head_down_threshold_seconds', "
                            "'eye_closure_threshold_seconds')"
                        )
                    )
                ).scalar_one()
            )
            if found_count >= 2:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            await conn.execute(
                text(
                    "ALTER TABLE monitoring_configurations "
                    "ADD COLUMN IF NOT EXISTS head_down_threshold_seconds "
                    "DOUBLE PRECISION NOT NULL DEFAULT 12.0"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE monitoring_configurations "
                    "ADD COLUMN IF NOT EXISTS eye_closure_threshold_seconds "
                    "DOUBLE PRECISION NOT NULL DEFAULT 3.0"
                )
            )
        return True

    altered = False
    async with engine.begin() as conn:
        cfg_cols = {
            row[1]
            for row in (
                await conn.execute(text("PRAGMA table_info(monitoring_configurations)"))
            ).all()
        }
        if cfg_cols:
            if "head_down_threshold_seconds" not in cfg_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE monitoring_configurations "
                        "ADD COLUMN head_down_threshold_seconds "
                        "FLOAT NOT NULL DEFAULT 12.0"
                    )
                )
                altered = True
            if "eye_closure_threshold_seconds" not in cfg_cols:
                await conn.execute(
                    text(
                        "ALTER TABLE monitoring_configurations "
                        "ADD COLUMN eye_closure_threshold_seconds "
                        "FLOAT NOT NULL DEFAULT 3.0"
                    )
                )
                altered = True
    return altered


async def _ensure_document_file_content_column(
    engine: AsyncEngine, *, is_postgres: bool
) -> bool:
    """Idempotently add nullable file_content fallback column to documents."""
    if is_postgres:
        async with engine.connect() as conn:
            docs_table = (
                await conn.execute(text("SELECT to_regclass('public.documents')"))
            ).scalar_one_or_none()
            if docs_table is None:
                return False
            has_col = bool(
                (
                    await conn.execute(
                        text(
                            "SELECT EXISTS(SELECT 1 FROM information_schema.columns "
                            "WHERE table_schema = current_schema() "
                            "AND table_name = 'documents' "
                            "AND column_name = 'file_content')"
                        )
                    )
                ).scalar_one()
            )
            if has_col:
                return False

        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
            await conn.execute(
                text(
                    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_content BYTEA"
                )
            )
        return True

    async with engine.begin() as conn:
        doc_cols = {
            row[1]
            for row in (await conn.execute(text("PRAGMA table_info(documents)"))).all()
        }
        if doc_cols and "file_content" not in doc_cols:
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN file_content BLOB")
            )
            return True
    return False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle events."""
    settings = app.state.settings if hasattr(app.state, "settings") else get_settings()
    logger.info(
        "Starting %s [version: %s, env: %s, debug: %s]",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
        settings.DEBUG,
    )

    # Eagerly initialize application-level infrastructure singletons
    if settings.uses_vercel_sqlite_fallback:
        from backend.app.db.blob_sync import (
            restore_sqlite_from_vercel_blob,
            sync_sqlite_to_vercel_blob,
        )

        restored_from_blob = await restore_sqlite_from_vercel_blob(settings, force=True)
    else:
        restored_from_blob = False

    engine = get_async_engine(settings)
    if settings.uses_vercel_sqlite_fallback:
        import backend.app.models  # noqa: F401
        from backend.app.db.base import Base
        from backend.app.db.blob_sync import sync_sqlite_to_vercel_blob
        from backend.app.db.init_db import ensure_serverless_sqlite_seeded

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        schema_altered = await _ensure_exam_proctoring_schema_columns(
            engine, is_postgres=False
        )
        signals_altered = await _ensure_classroom_signals_table(
            engine, is_postgres=False
        )
        proctor_altered = await _ensure_proctor_signals_table(engine, is_postgres=False)
        gemini_cleaned = await _ensure_gemini_monitoring_cleaned(
            engine, is_postgres=False
        )
        durations_altered = await _ensure_monitoring_duration_columns(
            engine, is_postgres=False
        )
        doc_blob_col_altered = await _ensure_document_file_content_column(
            engine, is_postgres=False
        )
        factory = get_session_factory(settings)
        async with factory() as session:
            await ensure_serverless_sqlite_seeded(session, settings)
        roles_migrated = await _ensure_teacher_student_roles_migrated(
            engine, is_postgres=False, settings=settings
        )
        if (
            schema_altered
            or signals_altered
            or proctor_altered
            or gemini_cleaned
            or durations_altered
            or doc_blob_col_altered
            or roles_migrated
            or not restored_from_blob
        ):
            await sync_sqlite_to_vercel_blob(settings)
    elif settings.is_vercel_serverless:
        async with engine.connect() as conn:
            roles_table = (
                await conn.execute(text("SELECT to_regclass('public.roles')"))
            ).scalar_one_or_none()
            if roles_table is not None:
                roles_exist_stmt = text("SELECT EXISTS(SELECT 1 FROM roles LIMIT 1)")
                has_roles = bool((await conn.execute(roles_exist_stmt)).scalar_one())
            else:
                has_roles = False

        if roles_table is not None:
            await _ensure_exam_proctoring_schema_columns(engine, is_postgres=True)
            await _ensure_classroom_signals_table(engine, is_postgres=True)
            await _ensure_proctor_signals_table(engine, is_postgres=True)
            await _ensure_gemini_monitoring_cleaned(engine, is_postgres=True)
            await _ensure_monitoring_duration_columns(engine, is_postgres=True)
            await _ensure_document_file_content_column(engine, is_postgres=True)
            if has_roles:
                await _ensure_teacher_student_roles_migrated(
                    engine, is_postgres=True, settings=settings
                )

        if roles_table is None or not has_roles:
            import backend.app.models  # noqa: F401
            from backend.app.db.base import Base
            from backend.app.db.init_db import ensure_serverless_sqlite_seeded

            if roles_table is None:
                async with engine.begin() as conn:
                    await conn.execute(text("SELECT pg_advisory_xact_lock(742819)"))
                    rechecked_roles = (
                        await conn.execute(text("SELECT to_regclass('public.roles')"))
                    ).scalar_one_or_none()
                    if rechecked_roles is None:
                        await conn.run_sync(Base.metadata.create_all)

            factory = get_session_factory(settings)
            async with factory() as session:
                try:
                    await ensure_serverless_sqlite_seeded(session, settings)
                except IntegrityError:
                    await session.rollback()
                    logger.info(
                        "Serverless PostgreSQL baseline seed already done concurrently"
                    )
    elif not settings.is_vercel_serverless:
        await warm_db_pool(settings)
        get_redis_pool(settings)
    get_storage_service(settings)

    yield

    logger.info("Shutting down %s gracefully", settings.APP_NAME)
    # Dispose persistent connection pools and realtime subscribers
    from backend.app.services.classroom_realtime import classroom_realtime_manager
    from backend.app.services.exam_proctor_relay import exam_proctor_relay

    await classroom_realtime_manager.shutdown()
    await exam_proctor_relay.shutdown()
    await close_redis_pool()
    await close_db_engine()


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """FastAPI application factory."""
    settings = custom_settings or get_settings()

    # Configure centralized logging
    configure_logging(settings.LOG_LEVEL)

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Engineering Foundation for AdaptiveLearn AI Platform",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{settings.API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )

    application.state.settings = settings
    from backend.app.services.classroom_realtime import classroom_realtime_manager
    from backend.app.services.exam_proctor_relay import exam_proctor_relay

    classroom_realtime_manager.configure_settings(settings)
    exam_proctor_relay.configure_settings(settings)
    if custom_settings is not None:
        application.dependency_overrides[get_settings] = lambda: custom_settings

    # 1. Register Request Size Limiting (blocks oversized non-upload payloads)
    application.add_middleware(RequestSizeLimitMiddleware)

    if settings.uses_vercel_sqlite_fallback:
        from backend.app.db.blob_sync import VercelSqliteBlobSyncMiddleware

        application.add_middleware(VercelSqliteBlobSyncMiddleware)

    # 2. Register Cross-Origin Resource Sharing (CORS)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time"],
    )

    # 3. Register HTTP Security Headers
    application.add_middleware(SecurityHeadersMiddleware)

    # 4. Register Request Correlation & Timing Middleware (outermost)
    application.add_middleware(RequestCorrelationMiddleware)

    # 3. Setup Centralized Exception Handlers
    setup_exception_handlers(application)

    # 4. Mount Root Level Probes for Container Orchestrators
    application.include_router(health_router)

    # 5. Mount Versioned API Router
    application.include_router(api_v1_router, prefix=settings.API_PREFIX)

    # 6. Mount Compiled Frontend SPA when available (outside test suite)
    if settings.APP_ENV != "test":
        _mount_frontend_spa(application)

    return application


app = create_app()
