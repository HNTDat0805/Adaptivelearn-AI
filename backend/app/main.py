"""Application entrypoint and FastAPI application factory for AdaptiveLearn AI."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine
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
        factory = get_session_factory(settings)
        async with factory() as session:
            await ensure_serverless_sqlite_seeded(session, settings)
        if schema_altered or not restored_from_blob:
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
    # Dispose persistent connection pools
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
