"""Automated, reproducible WebSocket load & performance benchmark for Phase 09.

Executes real concurrent TCP WebSocket workloads from a dedicated client
load-generator OS process against separate OS Uvicorn worker process(es)
sharing the target database (zero mocked WebSockets, zero aiosqlite monkey-patches,
and durable SQLite WAL synchronous=NORMAL or PostgreSQL).

Scenarios:
  - Scenario A: 100 concurrent sessions, 1 telemetry bundle/second/session
  - Scenario B: Burst load ramping from 50 to 100 concurrent sessions
  - Scenario C: Stress load with 150 concurrent sessions
  - Scenario D: Network disconnect, WebSocket reconnect & duplicate retry
  - Scenario E: Constrained client (LOW_VISIBILITY, CAMERA_OCCLUDED, TAB_SWITCH)
  - Scenario F: Backend Redis outage fallback during active WebSocket streaming
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import ctypes.wintypes
import json
import math
import multiprocessing as mp
import platform
import socket
import sys
import tempfile
import time
import tracemalloc
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import uvicorn
import websockets
from redis.asyncio import BlockingConnectionPool, Redis
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.api.deps import get_redis_service  # noqa: E402
from backend.app.core.config import Settings  # noqa: E402
from backend.app.core.security import JWTService, hash_password  # noqa: E402
from backend.app.db.base import Base  # noqa: E402
from backend.app.db.session import (  # noqa: E402
    configure_idle_aware_pre_ping,
    get_db_session,
    warm_db_pool_for_engine,
)
from backend.app.infrastructure.redis import (  # noqa: E402
    InMemoryRedisClient,
    RedisService,
)
from backend.app.main import create_app  # noqa: E402
from backend.app.models.assessment import (  # noqa: E402
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole  # noqa: E402
from backend.app.models.course import Course, CourseStatus  # noqa: E402
from backend.app.models.monitoring import (  # noqa: E402
    CameraState,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.services.monitoring.service import (  # noqa: E402
    reset_local_rate_buckets,
)


@dataclass(slots=True)
class EventCheckOutcome:
    """Explicit outcome of polling REST GET /events for a derived event."""

    status: (
        str  # observed | not_created | http_4xx | http_5xx | timeout | connection_error
    )
    latency_ms: float | None
    http_status: int | None


@dataclass(slots=True)
class ScenarioBenchmarkResult:
    """Measured telemetry benchmark metrics for an isolated load scenario."""

    scenario: str
    description: str
    concurrent_sessions: int
    concurrent_connections: int
    server_workers: int
    total_messages_sent: int
    successful_ingestions: int
    failed_ingestions: int
    throughput_msgs_per_sec: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    event_generation_p95_ms: float | None
    duplicate_event_count: int
    session_leakage_count: int
    client_memory_peak_mb: float
    server_rss_peak_mb: float
    client_cpu_percent: float
    duration_seconds: float
    passed_sla: bool
    failed_sessions: int = 0
    http_2xx_count: int = 0
    http_4xx_count: int = 0
    http_5xx_count: int = 0
    connection_error_count: int = 0
    request_timeout_count: int = 0
    event_created_unreturned_count: int = 0
    event_not_created_count: int = 0
    event_unmeasurable_count: int = 0
    duplicate_observations_count: int = 0
    pool_max_checked_out: int = 0
    pool_capacity: int = 0
    pool_saturation_percent: float = 0.0
    redis_pool_max_in_use: int = 0
    redis_pool_capacity: int = 0
    redis_utilization_percent: float = 0.0
    pool_acquire_wait_p95_ms: float = 0.0
    pool_acquire_wait_max_ms: float = 0.0
    lock_wait_p95_ms: float = 0.0
    lock_wait_max_ms: float = 0.0
    temporal_query_p95_ms: float = 0.0
    temporal_query_max_ms: float = 0.0
    persistence_p95_ms: float = 0.0
    persistence_max_ms: float = 0.0
    commit_duration_p95_ms: float = 0.0
    commit_duration_max_ms: float = 0.0
    tx_duration_p95_ms: float = 0.0
    tx_duration_max_ms: float = 0.0
    deadlocks_count: int = 0
    handshake_pool_acquire_wait_p95_ms: float = 0.0
    ingest_pool_acquire_wait_p95_ms: float = 0.0
    phys_connects_count: int = 0
    ingest_phys_connects_count: int = 0
    pre_ping_count: int = 0
    pre_ping_p95_ms: float = 0.0
    redis_wait_p95_ms: float = 0.0
    redis_op_p95_ms: float = 0.0
    redis_op_p99_ms: float = 0.0
    redis_pool_timeout_count: int = 0
    redis_connected_clients: int = 0
    redis_server_maxclients: int = 0
    security_verdict: str = "N/A"
    recovery_verdict: str = "N/A"
    recovery_elapsed_ms: float | None = None
    notes: str = ""


class _BenchmarkRedisProxy:
    """Delegate Redis calls to live external Redis (or in-memory) with outage switch."""

    def __init__(
        self,
        inner: Any,
        fail_flag: Any,
        on_call: Any = None,
        op_latencies_ms: list[float] | None = None,
        timeout_counter: list[int] | None = None,
    ) -> None:
        self._inner = inner
        self._fail_flag = fail_flag
        self._on_call = on_call
        self._op_latencies_ms = op_latencies_ms
        self._timeout_counter = timeout_counter

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if callable(attr) and name in {
            "get",
            "set",
            "delete",
            "exists",
            "expire",
            "ttl",
            "incr",
            "ping",
            "eval",
            "evalsha",
        }:

            async def _guarded(*args: Any, **kwargs: Any) -> Any:
                if self._on_call is not None:
                    self._on_call()
                if bool(self._fail_flag.value):
                    raise RedisError("Simulated Redis cluster connection timeout")
                t0 = time.perf_counter()
                try:
                    return await attr(*args, **kwargs)
                except RedisTimeoutError:
                    if self._timeout_counter is not None:
                        self._timeout_counter[0] += 1
                    raise
                finally:
                    if self._op_latencies_ms is not None:
                        self._op_latencies_ms.append(
                            (time.perf_counter() - t0) * 1000.0
                        )

            return _guarded
        return attr


class SharedFlagRedisClient(_BenchmarkRedisProxy):
    """In-memory Redis test double controlled via cross-process shared flag."""

    def __init__(self, fail_flag: Any) -> None:
        super().__init__(InMemoryRedisClient(), fail_flag)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(
        len(sorted_vals) - 1,
        max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1),
    )
    return round(sorted_vals[idx], 2)


def _read_pid_rss_mb(pid: int) -> float:
    """Best-effort OS Resident Set Size (MB) for an external server worker PID."""
    if sys.platform == "win32":
        try:

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.wintypes.DWORD),
                    ("PageFaultCount", ctypes.wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            handle = k32.OpenProcess(0x0400 | 0x0010, False, pid)
            if not handle:
                return 0.0
            try:
                counters = PROCESS_MEMORY_COUNTERS()
                counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
                if psapi.GetProcessMemoryInfo(
                    handle, ctypes.byref(counters), counters.cb
                ):
                    return round(counters.WorkingSetSize / (1024 * 1024), 2)
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return 0.0
    else:
        proc_status = Path(f"/proc/{pid}/status")
        if proc_status.exists():
            for line in proc_status.read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        return round(int(parts[1]) / 1024.0, 2)
    return 0.0


def _worker_server_entrypoint(
    db_url: str,
    port: int,
    ready_evt: Any,
    stop_evt: Any,
    redis_fail_flag: Any,
    redis_url: str | None = None,
    metrics_path: str | None = None,
    ingest_phase_flag: Any = None,
    pool_size: int | None = None,
    max_overflow: int | None = None,
) -> None:
    """Run an isolated Uvicorn ASGI server in a dedicated OS worker process."""
    is_sqlite = db_url.startswith("sqlite")

    async def _serve() -> None:
        settings_kwargs: dict[str, Any] = {
            "_env_file": None,
            "APP_NAME": "AdaptiveLearn AI (Phase 09 Benchmark Worker)",
            "APP_ENV": "test",
            "SECRET_KEY": "bench-phase9-secret-key-min-32-characters-long",
            "JWT_SECRET_KEY": "bench-phase9-jwt-key-min-32-characters-long",
            "DATABASE_URL": db_url,
            "DATABASE_POOL_SIZE": pool_size if pool_size is not None else 10,
            "DATABASE_MAX_OVERFLOW": max_overflow if max_overflow is not None else 20,
            "DATABASE_POOL_TIMEOUT": 30.0,
            "DATABASE_POOL_RECYCLE": 1800,
            "GEMINI_ENABLED": False,
            "GEMINI_ANALYSIS_ENABLED": False,
            "MONITORING_AUTO_ANALYZE_ON_ANOMALY": False,
            "MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS": 4.0,
            "MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS": 5.0,
            "MONITORING_CONFIDENCE_THRESHOLD": 0.5,
            "MONITORING_INGEST_RATE_LIMIT_PER_MINUTE": 600,
            "LOG_LEVEL": "ERROR",
        }
        if redis_url:
            settings_kwargs["REDIS_URL"] = redis_url
        settings = Settings(**settings_kwargs)

        engine_kwargs: dict[str, Any] = {
            "pool_size": settings.DATABASE_POOL_SIZE,
            "max_overflow": settings.DATABASE_MAX_OVERFLOW,
            "pool_timeout": settings.DATABASE_POOL_TIMEOUT,
            "pool_recycle": settings.DATABASE_POOL_RECYCLE,
            "pool_pre_ping": settings.DATABASE_POOL_PRE_PING,
        }
        if is_sqlite:
            engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        else:
            engine_kwargs["pool_use_lifo"] = True

        engine = create_async_engine(db_url, **engine_kwargs)
        checked_out = 0
        max_checked_out = 0
        pool_capacity = settings.DATABASE_POOL_SIZE + settings.DATABASE_MAX_OVERFLOW
        pool_acquire_waits_ms: list[float] = []
        handshake_pool_acquire_waits_ms: list[float] = []
        ingest_pool_acquire_waits_ms: list[float] = []
        phys_connects_count = 0
        ingest_phys_connects_count = 0
        pre_ping_count = 0
        pre_ping_durations_ms: list[float] = []
        lock_waits_ms: list[float] = []
        temporal_queries_ms: list[float] = []
        persistence_ops_ms: list[float] = []
        commit_durations_ms: list[float] = []
        tx_durations_ms: list[float] = []

        orig_ping = engine.sync_engine.dialect.do_ping

        def _timed_real_ping(dbapi_conn: Any) -> bool:
            nonlocal pre_ping_count
            pre_ping_count += 1
            t0 = time.perf_counter()
            ok = bool(orig_ping(dbapi_conn))
            pre_ping_durations_ms.append((time.perf_counter() - t0) * 1000.0)
            return ok

        engine.sync_engine.dialect.do_ping = _timed_real_ping  # type: ignore[method-assign,assignment]
        if (
            not is_sqlite
            and settings.DATABASE_POOL_PRE_PING
            and settings.DATABASE_POOL_PRE_PING_IDLE_SECONDS > 0
        ):
            configure_idle_aware_pre_ping(
                engine,
                idle_seconds=settings.DATABASE_POOL_PRE_PING_IDLE_SECONDS,
            )

        raw_pool = engine.sync_engine.pool
        orig_do_get = getattr(raw_pool, "_do_get", None)
        if callable(orig_do_get):

            def _timed_do_get() -> Any:
                t0 = time.perf_counter()
                try:
                    return orig_do_get()
                finally:
                    dt = (time.perf_counter() - t0) * 1000.0
                    pool_acquire_waits_ms.append(dt)
                    if ingest_phase_flag is not None and bool(ingest_phase_flag.value):
                        ingest_pool_acquire_waits_ms.append(dt)
                    else:
                        handshake_pool_acquire_waits_ms.append(dt)

            raw_pool._do_get = _timed_do_get  # type: ignore[method-assign]

        if is_sqlite:

            @event.listens_for(engine.sync_engine, "connect")
            def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
                nonlocal phys_connects_count, ingest_phys_connects_count
                phys_connects_count += 1
                if ingest_phase_flag is not None and bool(ingest_phase_flag.value):
                    ingest_phys_connects_count += 1
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA synchronous=NORMAL;")
                cursor.execute("PRAGMA busy_timeout=30000;")
                cursor.close()
        else:

            @event.listens_for(engine.sync_engine, "connect")
            def _on_pg_connect(_dbapi_conn: Any, _rec: Any) -> None:
                nonlocal phys_connects_count, ingest_phys_connects_count
                phys_connects_count += 1
                if ingest_phase_flag is not None and bool(ingest_phase_flag.value):
                    ingest_phys_connects_count += 1

        @event.listens_for(engine.sync_engine, "checkout")
        def _on_checkout(_dbapi_conn: Any, _conn_rec: Any, _conn_proxy: Any) -> None:
            nonlocal checked_out, max_checked_out
            checked_out += 1
            if checked_out > max_checked_out:
                max_checked_out = checked_out

        @event.listens_for(engine.sync_engine, "checkin")
        def _on_checkin(_dbapi_conn: Any, _conn_rec: Any) -> None:
            nonlocal checked_out
            checked_out = max(0, checked_out - 1)

        @event.listens_for(engine.sync_engine, "begin")
        def _on_begin(conn: Any) -> None:
            conn.info["_bench_tx_t0"] = time.perf_counter()

        @event.listens_for(engine.sync_engine, "commit")
        def _on_commit(conn: Any) -> None:
            t0 = conn.info.pop("_bench_tx_t0", None)
            if t0 is not None:
                tx_durations_ms.append((time.perf_counter() - t0) * 1000.0)

        @event.listens_for(engine.sync_engine, "rollback")
        def _on_rollback(conn: Any) -> None:
            t0 = conn.info.pop("_bench_tx_t0", None)
            if t0 is not None:
                tx_durations_ms.append((time.perf_counter() - t0) * 1000.0)

        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def _on_before_cursor(
            conn: Any,
            _cursor: Any,
            statement: str,
            _parameters: Any,
            _context: Any,
            _executemany: bool,
        ) -> None:
            stmt_upper = statement.upper()
            stage: str | None = None
            if "FOR UPDATE" in stmt_upper:
                stage = "for_update"
            elif "SELECT" in stmt_upper and "OBSERVATION_SIGNALS" in stmt_upper:
                stage = "temporal"
            elif (
                "INSERT INTO OBSERVATION_SIGNALS" in stmt_upper
                or "UPDATE MONITORING_SESSIONS" in stmt_upper
            ):
                stage = "persist"
            if stage is not None:
                conn.info["_bench_stmt_stage"] = (stage, time.perf_counter())

        @event.listens_for(engine.sync_engine, "after_cursor_execute")
        def _on_after_cursor(
            conn: Any,
            _cursor: Any,
            _statement: str,
            _parameters: Any,
            _context: Any,
            _executemany: bool,
        ) -> None:
            rec = conn.info.pop("_bench_stmt_stage", None)
            if rec is not None:
                stage, t0 = rec
                elapsed = (time.perf_counter() - t0) * 1000.0
                if stage == "for_update":
                    lock_waits_ms.append(elapsed)
                elif stage == "temporal":
                    temporal_queries_ms.append(elapsed)
                elif stage == "persist":
                    persistence_ops_ms.append(elapsed)

        session_factory = async_sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        r_pool: BlockingConnectionPool | None = None
        r_raw: Redis | None = None
        redis_pool_max_in_use = 0
        redis_pool_capacity = settings.REDIS_MAX_CONNECTIONS if redis_url else 0
        redis_wait_durations_ms: list[float] = []
        redis_op_latencies_ms: list[float] = []
        redis_timeout_counter = [0]

        def _sample_redis_pool() -> None:
            nonlocal redis_pool_max_in_use
            if r_pool is not None:
                cur = len(getattr(r_pool, "_in_use_connections", ()))
                if cur > redis_pool_max_in_use:
                    redis_pool_max_in_use = cur

        if redis_url:
            r_pool = BlockingConnectionPool.from_url(
                redis_url,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                timeout=settings.REDIS_POOL_TIMEOUT,
                socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
                decode_responses=True,
            )
            orig_get_conn = r_pool.get_connection

            async def _timed_redis_get_conn(*args: Any, **kwargs: Any) -> Any:
                t0 = time.perf_counter()
                try:
                    return await orig_get_conn(*args, **kwargs)
                except RedisTimeoutError:
                    redis_timeout_counter[0] += 1
                    raise
                finally:
                    redis_wait_durations_ms.append((time.perf_counter() - t0) * 1000.0)

            r_pool.get_connection = _timed_redis_get_conn  # type: ignore[method-assign]
            r_raw = Redis(connection_pool=r_pool)
            redis_client: Any = _BenchmarkRedisProxy(
                r_raw,
                redis_fail_flag,
                on_call=_sample_redis_pool,
                op_latencies_ms=redis_op_latencies_ms,
                timeout_counter=redis_timeout_counter,
            )
        else:
            redis_client = SharedFlagRedisClient(redis_fail_flag)

        await warm_db_pool_for_engine(
            engine,
            pool_size=settings.DATABASE_POOL_SIZE,
            database_url=db_url,
        )
        # Track post-warmup metrics separately so boot warmup is excluded
        # from runtime handshake latency.
        phys_connects_after_warm = phys_connects_count
        pool_acquire_waits_ms.clear()
        handshake_pool_acquire_waits_ms.clear()
        ingest_pool_acquire_waits_ms.clear()
        pre_ping_count = 0
        pre_ping_durations_ms.clear()
        redis_svc = RedisService(client=redis_client, fallback_on_error=True)
        app = create_app(custom_settings=settings)

        async def _override_db() -> Any:
            async with session_factory() as db:
                orig_commit = db.commit

                async def _timed_commit() -> None:
                    t0 = time.perf_counter()
                    try:
                        await orig_commit()
                    finally:
                        commit_durations_ms.append((time.perf_counter() - t0) * 1000.0)

                db.commit = _timed_commit  # type: ignore[method-assign]
                try:
                    yield db
                except Exception:
                    await db.rollback()
                    raise

        app.dependency_overrides[get_db_session] = _override_db
        app.dependency_overrides[get_redis_service] = lambda: redis_svc

        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="error",
            access_log=False,
            ws_max_size=131072,
            ws_per_message_deflate=False,
        )
        server = uvicorn.Server(config)
        srv_task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.02)
        ready_evt.set()
        while not stop_evt.is_set():
            _sample_redis_pool()
            await asyncio.sleep(0.02)
        server.should_exit = True
        await srv_task
        if r_raw is not None:
            await r_raw.aclose()
        if r_pool is not None:
            await r_pool.disconnect()
        await engine.dispose()
        if metrics_path:
            Path(metrics_path).write_text(
                json.dumps(
                    {
                        "max_checked_out": max_checked_out,
                        "pool_capacity": pool_capacity,
                        "redis_pool_max_in_use": redis_pool_max_in_use,
                        "redis_pool_capacity": redis_pool_capacity,
                        "pool_acquire_waits_ms": pool_acquire_waits_ms,
                        "handshake_pool_acquire_waits_ms": (
                            handshake_pool_acquire_waits_ms
                        ),
                        "ingest_pool_acquire_waits_ms": ingest_pool_acquire_waits_ms,
                        "phys_connects_count": phys_connects_count,
                        "runtime_phys_connects_count": max(
                            0, phys_connects_count - phys_connects_after_warm
                        ),
                        "ingest_phys_connects_count": ingest_phys_connects_count,
                        "pre_ping_count": pre_ping_count,
                        "pre_ping_durations_ms": pre_ping_durations_ms,
                        "redis_wait_durations_ms": redis_wait_durations_ms,
                        "redis_op_latencies_ms": redis_op_latencies_ms,
                        "redis_pool_timeout_count": redis_timeout_counter[0],
                        "lock_waits_ms": lock_waits_ms,
                        "temporal_queries_ms": temporal_queries_ms,
                        "persistence_ops_ms": persistence_ops_ms,
                        "commit_durations_ms": commit_durations_ms,
                        "tx_durations_ms": tx_durations_ms,
                    }
                ),
                encoding="utf-8",
            )

    asyncio.run(_serve())


def _derive_isolated_scenario_db_url(
    base_db_url: str, slug: str
) -> tuple[str, str, str]:
    """Build admin DB URL and isolated per-scenario PostgreSQL database URL."""
    safe_slug = "".join(c if c.isalnum() or c == "_" else "_" for c in slug.lower())
    db_name = f"bench_{safe_slug}"
    parsed = urlparse(base_db_url)
    admin_url = urlunparse(parsed._replace(path="/postgres"))
    scenario_url = urlunparse(parsed._replace(path=f"/{db_name}"))
    return admin_url, db_name, scenario_url


async def _collect_db_invariants(
    db_url: str,
    *,
    is_postgres: bool,
    db_name: str | None = None,
) -> tuple[int, int, int]:
    """Query persisted DB directly for duplicate observation keys, deadlocks,
    and persisted anomaly events.
    """
    engine = create_async_engine(db_url)
    dup_obs_count = 0
    deadlocks = 0
    persisted_anomaly_count = 0
    try:
        async with engine.connect() as conn:
            grouped_dups = (
                await conn.execute(
                    select(
                        ObservationSignal.session_id,
                        ObservationSignal.client_event_id,
                        func.count().label("cnt"),
                    )
                    .where(ObservationSignal.client_event_id.is_not(None))
                    .group_by(
                        ObservationSignal.session_id, ObservationSignal.client_event_id
                    )
                    .having(func.count() > 1)
                )
            ).all()
            dup_obs_count = sum(int(r.cnt) - 1 for r in grouped_dups)
            persisted_anomaly_count = int(
                await conn.scalar(
                    select(func.count())
                    .select_from(ObservationSignal)
                    .where(ObservationSignal.signal_type.like("ANOMALY_%"))
                )
                or 0
            )
            if is_postgres and db_name:
                row = (
                    await conn.execute(
                        text(
                            "SELECT deadlocks FROM pg_stat_database WHERE datname = :db"
                        ),
                        {"db": db_name},
                    )
                ).first()
                if row is not None and row[0] is not None:
                    deadlocks = int(row[0])
    finally:
        await engine.dispose()
    return dup_obs_count, deadlocks, persisted_anomaly_count


async def _prepare_clean_scenario_db(
    db_url: str,
    session_count: int,
    scenario_tag: str,
) -> list[dict[str, str]]:
    """Initialize/reset database state and seed fresh sessions per scenario."""
    is_sqlite = db_url.startswith("sqlite")
    kwargs: dict[str, Any] = {}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    engine = create_async_engine(db_url, **kwargs)

    async with engine.begin() as conn:
        if is_sqlite:
            await conn.exec_driver_sql("PRAGMA journal_mode=WAL;")
            await conn.exec_driver_sql("PRAGMA synchronous=NORMAL;")
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="Benchmark Seeder",
        APP_ENV="test",
        SECRET_KEY="bench-phase9-secret-key-min-32-characters-long",
        JWT_SECRET_KEY="bench-phase9-jwt-key-min-32-characters-long",
        DATABASE_URL=db_url,
    )
    jwt_svc = JWTService(settings=settings)
    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    now = datetime.now(UTC)
    pw_hash = hash_password("BenchPass123!")
    records: list[dict[str, str]] = []

    async with session_factory() as db:
        # Clean previous scenario rows completely if reusing external Postgres URL
        await db.execute(delete(ObservationSignal))
        await db.execute(delete(MonitoringSession))
        await db.execute(delete(AssessmentAttempt))
        await db.execute(delete(Assessment))
        await db.execute(delete(Course))
        await db.execute(delete(UserRole))
        await db.execute(delete(User))
        await db.execute(delete(Role))
        await db.commit()

        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add_all([r_teacher, r_student])
        await db.flush()

        teacher = User(
            email=f"teacher_{scenario_tag}@adaptivelearn.ai",
            password_hash=pw_hash,
            full_name="Benchmark Instructor",
            is_active=True,
        )
        db.add(teacher)
        await db.flush()
        db.add(UserRole(user_id=teacher.id, role_id=r_teacher.id))

        course = Course(
            title=f"Bench Course {scenario_tag}",
            slug=f"bench-course-{scenario_tag}-{uuid.uuid4().hex[:6]}",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        db.add(course)
        await db.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title=f"Bench Exam {scenario_tag}",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add(assessment)
        await db.flush()

        students: list[User] = []
        for i in range(session_count):
            students.append(
                User(
                    email=f"stu_{scenario_tag}_{i}@adaptivelearn.ai",
                    password_hash=pw_hash,
                    full_name=f"Student {scenario_tag} {i}",
                    is_active=True,
                )
            )
        db.add_all(students)
        await db.flush()
        db.add_all([UserRole(user_id=s.id, role_id=r_student.id) for s in students])

        attempts: list[AssessmentAttempt] = [
            AssessmentAttempt(
                assessment_id=assessment.id,
                student_id=s.id,
                attempt_number=1,
                status=AttemptStatus.IN_PROGRESS.value,
            )
            for s in students
        ]
        db.add_all(attempts)
        await db.flush()

        mon_sessions: list[MonitoringSession] = [
            MonitoringSession(
                attempt_id=att.id,
                student_id=s.id,
                status=MonitoringSessionStatus.ACTIVE.value,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                started_at=now - timedelta(minutes=2),
                retention_expires_at=now + timedelta(days=90),
            )
            for s, att in zip(students, attempts, strict=True)
        ]
        db.add_all(mon_sessions)
        await db.commit()

        for s, ms in zip(students, mon_sessions, strict=True):
            tok = jwt_svc.create_access_token(
                subject=s.id,
                email=s.email,
                roles=[SystemRole.STUDENT.value],
            )
            records.append(
                {
                    "student_id": str(s.id),
                    "session_id": str(ms.id),
                    "token": tok,
                }
            )
    await engine.dispose()
    return records


def _spawn_workers(
    db_url: str,
    worker_count: int,
    redis_fail_flag: Any,
    *,
    redis_url: str | None = None,
    metrics_dir: Path | None = None,
    scenario_slug: str = "scen",
    ingest_phase_flag: Any = None,
    pool_size: int | None = None,
    max_overflow: int | None = None,
) -> tuple[list[mp.Process], list[int], list[Any], list[Path]]:
    procs: list[mp.Process] = []
    ports: list[int] = []
    stop_events: list[Any] = []
    metrics_paths: list[Path] = []
    for w_idx in range(worker_count):
        port = _find_free_port()
        ready_evt = mp.Event()
        stop_evt = mp.Event()
        m_path: Path | None = None
        if metrics_dir is not None:
            m_path = metrics_dir / f"worker_{scenario_slug}_{w_idx}.json"
            metrics_paths.append(m_path)
        proc = mp.Process(
            target=_worker_server_entrypoint,
            args=(
                db_url,
                port,
                ready_evt,
                stop_evt,
                redis_fail_flag,
                redis_url,
                str(m_path) if m_path is not None else None,
                ingest_phase_flag,
                pool_size,
                max_overflow,
            ),
        )
        proc.start()
        if not ready_evt.wait(timeout=25):
            proc.terminate()
            raise RuntimeError(f"Worker failed to start on port {port}")
        procs.append(proc)
        ports.append(port)
        stop_events.append(stop_evt)
    return procs, ports, stop_events, metrics_paths


def _stop_workers(procs: list[mp.Process], stop_events: list[Any]) -> None:
    for ev in stop_events:
        ev.set()
    for p in procs:
        p.join(timeout=10)
        if p.is_alive():
            p.terminate()


def _build_benchmark_signal_metadata(signal_type: str) -> dict[str, str]:
    """Build valid 4-axis camera metadata matching detectors.py invariants."""
    if signal_type in (
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
    ):
        return {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NO_FACE",
        }
    if signal_type == SignalType.FACE_PRESENT.value:
        return {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "FACE_PRESENT",
        }
    if signal_type == SignalType.LOW_VISIBILITY.value:
        return {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "LOW_VISIBILITY",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NOT_EVALUATED",
        }
    if signal_type == SignalType.CAMERA_OCCLUDED.value:
        return {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "CAMERA_IMAGE_UNUSABLE",
            "lens_occlusion_state": "SUSPECTED_LENS_OCCLUSION",
            "face_detection_state": "NOT_EVALUATED",
        }
    return {}


def _count_expected_event_anomalies(
    items: list[dict[str, Any]], expected_type: str
) -> tuple[int, int]:
    """Return (duplicate_count, missing_count) for expected monitoring events.

    Separates true duplicates (len > 1) from missing events (len == 0) so
    absent events are never misreported as duplicates.
    """
    matched = [e for e in items if e.get("type") == expected_type]
    if len(matched) == 0:
        return 0, 1
    return len(matched) - 1, 0


async def _measure_event_visibility(
    http_client: httpx.AsyncClient,
    http_base_url: str,
    sess: dict[str, str],
    expected_event_type: str,
    t_trigger_send: float,
) -> EventCheckOutcome:
    """Independently measure when the generated event is persisted and queryable
    via GET /api/v1/monitoring/sessions/{session_id}/events over real HTTP,
    explicitly separating HTTP 200 success, 4xx/5xx rejections, timeouts, and
    connection failures without inventing synthetic fallback latencies.
    """
    url = f"{http_base_url}/api/v1/monitoring/sessions/{sess['session_id']}/events"
    headers = {"Authorization": f"Bearer {sess['token']}"}
    deadline = time.perf_counter() + 5.0
    while time.perf_counter() < deadline:
        try:
            resp = await http_client.get(url, headers=headers)
        except httpx.TimeoutException:
            return EventCheckOutcome(
                status="timeout", latency_ms=None, http_status=None
            )
        except httpx.RequestError:
            return EventCheckOutcome(
                status="connection_error", latency_ms=None, http_status=None
            )

        elapsed_ms = (time.perf_counter() - t_trigger_send) * 1000.0
        if resp.status_code == 200:
            items = resp.json().get("items", [])
            if any(e.get("type") == expected_event_type for e in items):
                return EventCheckOutcome(
                    status="observed", latency_ms=elapsed_ms, http_status=200
                )
        elif 400 <= resp.status_code < 500:
            return EventCheckOutcome(
                status="http_4xx", latency_ms=elapsed_ms, http_status=resp.status_code
            )
        elif resp.status_code >= 500:
            return EventCheckOutcome(
                status="http_5xx", latency_ms=elapsed_ms, http_status=resp.status_code
            )
        await asyncio.sleep(0.01)
    return EventCheckOutcome(status="not_created", latency_ms=None, http_status=200)


async def _execute_load_scenario(
    *,
    scenario_code: str,
    description: str,
    worker_ports: list[int],
    worker_pids: list[int],
    sessions: list[dict[str, str]],
    waves: int,
    wave_interval_sec: float,
    ramp_from: int | None = None,
    ingest_phase_flag: Any = None,
) -> ScenarioBenchmarkResult:
    """Execute concurrent real TCP WebSocket sessions from this client process
    against separate OS server worker process(es).
    """
    n_sessions = len(sessions)
    n_workers = len(worker_ports)
    latencies_ms: list[float] = []
    event_latencies_ms: list[float] = []
    success_count = 0
    fail_count = 0
    failed_sessions = 0
    http_2xx = 0
    http_4xx = 0
    http_5xx = 0
    conn_errors = 0
    timeouts = 0
    event_not_created = 0
    event_unmeasurable = 0
    base_ts = datetime.now(UTC) - timedelta(seconds=10)
    probe_count = min(5, n_sessions)

    all_connected = asyncio.Event()
    connected_count = 0
    wall_start = 0.0
    cpu_start = 0.0
    rss_peak_mb = 0.0
    mem_before, _ = tracemalloc.get_traced_memory()

    async with httpx.AsyncClient(timeout=10.0) as http_client:

        async def _client_worker(idx: int, sess: dict[str, str]) -> None:
            nonlocal \
                success_count, \
                fail_count, \
                failed_sessions, \
                http_2xx, \
                http_4xx, \
                http_5xx, \
                conn_errors, \
                timeouts, \
                event_not_created, \
                event_unmeasurable, \
                connected_count, \
                wall_start, \
                cpu_start
            port = worker_ports[idx % n_workers]
            ws_url = (
                f"ws://127.0.0.1:{port}/api/v1/monitoring/ws/"
                f"{sess['session_id']}?token={sess['token']}"
            )
            http_url = f"http://127.0.0.1:{port}"
            is_probe = idx < probe_count

            try:
                async with websockets.connect(
                    ws_url, open_timeout=20, close_timeout=5, compression=None
                ) as ws:
                    connected_count += 1
                    if connected_count >= n_sessions:
                        nonlocal base_ts
                        base_ts = datetime.now(UTC) - timedelta(seconds=10)
                        wall_start = time.perf_counter()
                        cpu_start = time.process_time()
                        if ingest_phase_flag is not None:
                            ingest_phase_flag.value = 1
                        all_connected.set()
                    await all_connected.wait()

                    for w in range(waves):
                        if ramp_from is not None and w == 0 and idx >= ramp_from:
                            offset_sec = wave_interval_sec * 0.5 + (
                                (idx - ramp_from) / max(1, n_sessions - ramp_from)
                            ) * (wave_interval_sec * 0.5)
                        else:
                            offset_sec = (idx / max(1, n_sessions)) * wave_interval_sec

                        target_clock = wall_start + (w * wave_interval_sec) + offset_sec
                        wait_rem = target_clock - time.perf_counter()
                        if wait_rem > 0:
                            await asyncio.sleep(wait_rem)

                        sig_type = (
                            SignalType.FACE_ABSENT.value
                            if is_probe
                            else SignalType.FACE_PRESENT.value
                        )
                        obs_ts = (base_ts + timedelta(seconds=w * 2.0)).isoformat()
                        obs_id = f"bench-{scenario_code}-s{idx}-w{w}"
                        payload = json.dumps(
                            {
                                "schema_version": "1.0",
                                "model_version": "face_landmarker_float16_v1",
                                "client_processing_version": "mediapipe_cv_v1",
                                "signals": [
                                    {
                                        "signal_type": sig_type,
                                        "confidence": 0.93,
                                        "quality": "HIGH",
                                        "captured_at": obs_ts,
                                        "observation_id": obs_id,
                                        "signal_metadata": (
                                            _build_benchmark_signal_metadata(sig_type)
                                        ),
                                    }
                                ],
                            }
                        )
                        t_send = time.perf_counter()
                        await ws.send(payload)
                        ack = json.loads(await ws.recv())
                        rtt_ms = (time.perf_counter() - t_send) * 1000.0

                        if ack.get("status") == "acknowledged":
                            success_count += 1
                            latencies_ms.append(rtt_ms)
                            if is_probe and w == 2:
                                outcome = await _measure_event_visibility(
                                    http_client,
                                    http_url,
                                    sess,
                                    "PROLONGED_ABSENCE_SIGNAL",
                                    t_send,
                                )
                                if (
                                    outcome.status == "observed"
                                    and outcome.latency_ms is not None
                                ):
                                    http_2xx += 1
                                    event_latencies_ms.append(outcome.latency_ms)
                                elif outcome.status == "not_created":
                                    http_2xx += 1
                                    event_not_created += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "http_4xx":
                                    http_4xx += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "http_5xx":
                                    http_5xx += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "timeout":
                                    timeouts += 1
                                    event_unmeasurable += 1
                                else:
                                    conn_errors += 1
                                    event_unmeasurable += 1
                        else:
                            fail_count += 1
            except TimeoutError:
                failed_sessions += 1
                timeouts += 1
                fail_count += waves
                connected_count += 1
                if connected_count >= n_sessions and not all_connected.is_set():
                    wall_start = time.perf_counter()
                    cpu_start = time.process_time()
                    all_connected.set()
            except Exception:
                failed_sessions += 1
                conn_errors += 1
                fail_count += waves
                connected_count += 1
                if connected_count >= n_sessions and not all_connected.is_set():
                    wall_start = time.perf_counter()
                    cpu_start = time.process_time()
                    all_connected.set()

        rss_task_stop = False

        async def _sample_server_rss() -> None:
            nonlocal rss_peak_mb
            while not rss_task_stop:
                total_rss = sum(_read_pid_rss_mb(pid) for pid in worker_pids)
                rss_peak_mb = max(rss_peak_mb, total_rss)
                await asyncio.sleep(0.25)

        rss_sampler = asyncio.create_task(_sample_server_rss())
        try:
            await asyncio.gather(
                *[_client_worker(i, s) for i, s in enumerate(sessions)]
            )
        finally:
            if ingest_phase_flag is not None:
                ingest_phase_flag.value = 0
            rss_task_stop = True
            await rss_sampler

        wall_elapsed = max(0.001, time.perf_counter() - wall_start)
        cpu_elapsed = max(0.0, time.process_time() - cpu_start)
        _, mem_peak = tracemalloc.get_traced_memory()

        # Verify zero duplicate events, zero missing probe events, & zero leakage
        dup_events = 0
        missing_events = 0
        leak_count = 0
        for idx in range(probe_count):
            s_info = sessions[idx]
            port = worker_ports[idx % n_workers]
            r_ev = await http_client.get(
                f"http://127.0.0.1:{port}/api/v1/monitoring/sessions/{s_info['session_id']}/events",
                headers={"Authorization": f"Bearer {s_info['token']}"},
            )
            if r_ev.status_code == 200:
                items = r_ev.json().get("items", [])
                d_cnt, m_cnt = _count_expected_event_anomalies(
                    items, "PROLONGED_ABSENCE_SIGNAL"
                )
                dup_events += d_cnt
                missing_events += m_cnt
                for ev in items:
                    if ev.get("session_id") != s_info["session_id"]:
                        leak_count += 1
                    for src_id in ev.get("source_observation_ids", []):
                        if f"-s{idx}-" not in src_id and not src_id.startswith("evt-"):
                            leak_count += 1

    sorted_lat = sorted(latencies_ms) if latencies_ms else sorted(event_latencies_ms)
    sorted_ev = sorted(event_latencies_ms)
    p50 = _percentile(sorted_lat, 50)
    p95 = _percentile(sorted_lat, 95)
    p99 = _percentile(sorted_lat, 99)
    ev_p95: float | None = _percentile(sorted_ev, 95) if sorted_ev else None
    throughput = round(success_count / wall_elapsed, 2)
    notes_parts: list[str] = []
    if missing_events > 0:
        notes_parts.append(f"missing_events={missing_events}")

    return ScenarioBenchmarkResult(
        scenario=scenario_code,
        description=description,
        concurrent_sessions=n_sessions,
        concurrent_connections=n_sessions,
        server_workers=n_workers,
        total_messages_sent=n_sessions * waves,
        successful_ingestions=success_count,
        failed_ingestions=fail_count,
        throughput_msgs_per_sec=throughput,
        p50_latency_ms=p50,
        p95_latency_ms=p95,
        p99_latency_ms=p99,
        event_generation_p95_ms=ev_p95,
        duplicate_event_count=dup_events,
        session_leakage_count=leak_count,
        client_memory_peak_mb=round((mem_peak - mem_before) / (1024 * 1024), 2)
        if mem_peak > mem_before
        else round(mem_peak / (1024 * 1024), 2),
        server_rss_peak_mb=round(rss_peak_mb, 2),
        client_cpu_percent=round(min(100.0, (cpu_elapsed / wall_elapsed) * 100.0), 1),
        duration_seconds=round(wall_elapsed, 2),
        failed_sessions=failed_sessions,
        http_2xx_count=http_2xx,
        http_4xx_count=http_4xx,
        http_5xx_count=http_5xx,
        connection_error_count=conn_errors,
        request_timeout_count=timeouts,
        event_not_created_count=event_not_created,
        event_unmeasurable_count=event_unmeasurable,
        notes="; ".join(notes_parts),
        passed_sla=(
            fail_count == 0
            and failed_sessions == 0
            and dup_events == 0
            and missing_events == 0
            and event_not_created == 0
            and leak_count == 0
            and p95 <= 500.0
            and ev_p95 is not None
            and ev_p95 <= 3000.0
        ),
    )


async def _execute_scenario_d(
    worker_ports: list[int],
    worker_pids: list[int],
    sessions: list[dict[str, str]],
) -> ScenarioBenchmarkResult:
    """Scenario D: Disconnect, reconnect across workers, and duplicate retry."""
    n_workers = len(worker_ports)
    base_ts = datetime.now(UTC) - timedelta(seconds=10)
    latencies: list[float] = []
    event_latencies: list[float] = []
    success = 0
    fail = 0
    failed_sessions = 0
    http_2xx = 0
    http_4xx = 0
    http_5xx = 0
    conn_errors = 0
    timeouts = 0
    event_not_created = 0
    event_unmeasurable = 0
    dup = 0
    missing = 0
    leak = 0
    mem_before, _ = tracemalloc.get_traced_memory()
    cpu_start = time.process_time()
    wall_start = time.perf_counter()

    async with httpx.AsyncClient(timeout=10.0) as http_client:

        async def _worker_d(idx: int, sess: dict[str, str]) -> None:
            nonlocal \
                success, \
                fail, \
                failed_sessions, \
                http_2xx, \
                http_4xx, \
                http_5xx, \
                conn_errors, \
                timeouts, \
                event_not_created, \
                event_unmeasurable
            port1 = worker_ports[idx % n_workers]
            port2 = worker_ports[(idx + 1) % n_workers]
            ws1_url = (
                f"ws://127.0.0.1:{port1}/api/v1/monitoring/ws/"
                f"{sess['session_id']}?token={sess['token']}"
            )
            ws2_url = (
                f"ws://127.0.0.1:{port2}/api/v1/monitoring/ws/"
                f"{sess['session_id']}?token={sess['token']}"
            )
            obs_1, obs_2, obs_3 = (
                f"scenD-s{idx}-obs1",
                f"scenD-s{idx}-obs2",
                f"scenD-s{idx}-obs3",
            )
            try:
                async with websockets.connect(ws1_url, compression=None) as ws1:
                    for step_s, oid in [(0.0, obs_1), (2.5, obs_2)]:
                        t0 = time.perf_counter()
                        await ws1.send(
                            json.dumps(
                                {
                                    "signals": [
                                        {
                                            "signal_type": SignalType.FACE_ABSENT.value,
                                            "confidence": 0.91,
                                            "captured_at": (
                                                base_ts + timedelta(seconds=step_s)
                                            ).isoformat(),
                                            "observation_id": oid,
                                            "signal_metadata": (
                                                _build_benchmark_signal_metadata(
                                                    SignalType.FACE_ABSENT.value
                                                )
                                            ),
                                        }
                                    ]
                                }
                            )
                        )
                        ack = json.loads(await ws1.recv())
                        latencies.append((time.perf_counter() - t0) * 1000.0)
                        if ack.get("status") == "acknowledged":
                            success += 1
                        else:
                            fail += 1

                async with websockets.connect(ws2_url, compression=None) as ws2:
                    for step_s, oid, expected_cnt in [
                        (2.5, obs_2, 0),
                        (4.5, obs_3, 2),
                        (4.5, obs_3, 0),
                    ]:
                        t0 = time.perf_counter()
                        await ws2.send(
                            json.dumps(
                                {
                                    "signals": [
                                        {
                                            "signal_type": SignalType.FACE_ABSENT.value,
                                            "confidence": 0.91,
                                            "captured_at": (
                                                base_ts + timedelta(seconds=step_s)
                                            ).isoformat(),
                                            "observation_id": oid,
                                            "signal_metadata": (
                                                _build_benchmark_signal_metadata(
                                                    SignalType.FACE_ABSENT.value
                                                )
                                            ),
                                        }
                                    ]
                                }
                            )
                        )
                        ack = json.loads(await ws2.recv())
                        rtt = (time.perf_counter() - t0) * 1000.0
                        latencies.append(rtt)
                        if (
                            ack.get("status") == "acknowledged"
                            and ack.get("ingested_count") == expected_cnt
                        ):
                            success += 1
                            if oid == obs_3 and expected_cnt == 2:
                                outcome = await _measure_event_visibility(
                                    http_client,
                                    f"http://127.0.0.1:{port2}",
                                    sess,
                                    "PROLONGED_ABSENCE_SIGNAL",
                                    t0,
                                )
                                if (
                                    outcome.status == "observed"
                                    and outcome.latency_ms is not None
                                ):
                                    http_2xx += 1
                                    event_latencies.append(outcome.latency_ms)
                                elif outcome.status == "not_created":
                                    http_2xx += 1
                                    event_not_created += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "http_4xx":
                                    http_4xx += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "http_5xx":
                                    http_5xx += 1
                                    event_unmeasurable += 1
                                elif outcome.status == "timeout":
                                    timeouts += 1
                                    event_unmeasurable += 1
                                else:
                                    conn_errors += 1
                                    event_unmeasurable += 1
                        else:
                            fail += 1
            except TimeoutError:
                failed_sessions += 1
                timeouts += 1
                fail += 1
            except Exception:
                failed_sessions += 1
                conn_errors += 1
                fail += 1

        await asyncio.gather(*[_worker_d(i, s) for i, s in enumerate(sessions)])
        wall = max(0.001, time.perf_counter() - wall_start)
        cpu = max(0.0, time.process_time() - cpu_start)
        _, mem_peak = tracemalloc.get_traced_memory()
        server_rss = sum(_read_pid_rss_mb(pid) for pid in worker_pids)

        for idx, s in enumerate(sessions):
            port = worker_ports[idx % n_workers]
            r_ev = await http_client.get(
                f"http://127.0.0.1:{port}/api/v1/monitoring/sessions/{s['session_id']}/events",
                headers={"Authorization": f"Bearer {s['token']}"},
            )
            items = r_ev.json().get("items", [])
            d_cnt, m_cnt = _count_expected_event_anomalies(
                items, "PROLONGED_ABSENCE_SIGNAL"
            )
            dup += d_cnt
            missing += m_cnt
            for e in items:
                if e.get("session_id") != s["session_id"]:
                    leak += 1

    sorted_lat = sorted(latencies)
    sorted_ev = sorted(event_latencies)
    p95 = _percentile(sorted_lat, 95)
    ev_p95: float | None = _percentile(sorted_ev, 95) if sorted_ev else None
    return ScenarioBenchmarkResult(
        scenario="Scenario D",
        description="Network disconnect, multi-worker reconnect & duplicate retry",
        concurrent_sessions=len(sessions),
        concurrent_connections=len(sessions),
        server_workers=n_workers,
        total_messages_sent=len(sessions) * 5,
        successful_ingestions=success,
        failed_ingestions=fail,
        throughput_msgs_per_sec=round(success / wall, 2),
        p50_latency_ms=_percentile(sorted_lat, 50),
        p95_latency_ms=p95,
        p99_latency_ms=_percentile(sorted_lat, 99),
        event_generation_p95_ms=ev_p95,
        duplicate_event_count=dup,
        session_leakage_count=leak,
        client_memory_peak_mb=round(max(0.0, mem_peak - mem_before) / (1024 * 1024), 2),
        server_rss_peak_mb=round(server_rss, 2),
        client_cpu_percent=round(min(100.0, (cpu / wall) * 100.0), 1),
        duration_seconds=round(wall, 2),
        failed_sessions=failed_sessions,
        http_2xx_count=http_2xx,
        http_4xx_count=http_4xx,
        http_5xx_count=http_5xx,
        connection_error_count=conn_errors,
        request_timeout_count=timeouts,
        event_not_created_count=event_not_created,
        event_unmeasurable_count=event_unmeasurable,
        notes=f"missing_events={missing}" if missing > 0 else "",
        passed_sla=(
            fail == 0
            and failed_sessions == 0
            and dup == 0
            and missing == 0
            and event_not_created == 0
            and leak == 0
            and p95 <= 500.0
            and ev_p95 is not None
            and ev_p95 <= 3000.0
        ),
    )


async def _execute_scenario_e_or_f(
    *,
    scenario_code: str,
    description: str,
    worker_ports: list[int],
    worker_pids: list[int],
    sessions: list[dict[str, str]],
    signals_sequence: list[tuple[str, str, float]],
    expected_event_type: str,
    redis_fail_flag: Any | None = None,
) -> ScenarioBenchmarkResult:
    """Execute Scenario E (Constrained Client) or Scenario F (Redis Outage)."""
    n_workers = len(worker_ports)
    base_ts = datetime.now(UTC) - timedelta(seconds=10)
    latencies: list[float] = []
    event_latencies: list[float] = []
    rejection_latencies: list[float] = []
    success = 0
    fail = 0
    failed_sessions = 0
    http_2xx = 0
    http_4xx = 0
    http_5xx = 0
    conn_errors = 0
    timeouts = 0
    event_not_created = 0
    event_unmeasurable = 0
    mem_before, _ = tracemalloc.get_traced_memory()
    cpu_start = time.process_time()
    wall_start = time.perf_counter()

    all_connected = asyncio.Event()
    connected_count = 0
    ws_outage_rejected = 0
    recovery_2xx = 0
    post_recovery_ws_ok = 0
    recovery_elapsed_ms: float | None = None
    security_verdict = "N/A"
    recovery_verdict = "N/A"
    try:
        async with httpx.AsyncClient(timeout=10.0) as http_client:

            async def _worker(idx: int, sess: dict[str, str]) -> None:
                nonlocal \
                    success, \
                    fail, \
                    failed_sessions, \
                    http_2xx, \
                    http_4xx, \
                    http_5xx, \
                    conn_errors, \
                    timeouts, \
                    event_not_created, \
                    event_unmeasurable, \
                    connected_count
                port = worker_ports[idx % n_workers]
                ws_url = (
                    f"ws://127.0.0.1:{port}/api/v1/monitoring/ws/"
                    f"{sess['session_id']}?token={sess['token']}"
                )
                try:
                    async with websockets.connect(ws_url, compression=None) as ws:
                        connected_count += 1
                        if connected_count >= len(sessions):
                            if redis_fail_flag is not None:
                                redis_fail_flag.value = 1
                            all_connected.set()
                        await all_connected.wait()

                        for step_idx, (sig_t, qual, offset_s) in enumerate(
                            signals_sequence
                        ):
                            t0 = time.perf_counter()
                            await ws.send(
                                json.dumps(
                                    {
                                        "signals": [
                                            {
                                                "signal_type": sig_t,
                                                "confidence": 0.9,
                                                "quality": qual,
                                                "captured_at": (
                                                    base_ts
                                                    + timedelta(seconds=offset_s)
                                                ).isoformat(),
                                                "observation_id": (
                                                    f"{scenario_code}-s{idx}-{step_idx}"
                                                ),
                                                "signal_metadata": (
                                                    _build_benchmark_signal_metadata(
                                                        sig_t
                                                    )
                                                ),
                                            }
                                        ]
                                    }
                                )
                            )
                            ack = json.loads(await ws.recv())
                            latencies.append((time.perf_counter() - t0) * 1000.0)
                            if ack.get("status") == "acknowledged":
                                success += 1
                                if step_idx == len(signals_sequence) - 1:
                                    outcome = await _measure_event_visibility(
                                        http_client,
                                        f"http://127.0.0.1:{port}",
                                        sess,
                                        expected_event_type,
                                        t0,
                                    )
                                    if (
                                        outcome.status == "observed"
                                        and outcome.latency_ms is not None
                                    ):
                                        http_2xx += 1
                                        event_latencies.append(outcome.latency_ms)
                                    elif outcome.status == "not_created":
                                        http_2xx += 1
                                        event_not_created += 1
                                        event_unmeasurable += 1
                                    elif outcome.status == "http_4xx":
                                        http_4xx += 1
                                        event_unmeasurable += 1
                                        if outcome.latency_ms is not None:
                                            rejection_latencies.append(
                                                outcome.latency_ms
                                            )
                                    elif outcome.status == "http_5xx":
                                        http_5xx += 1
                                        event_unmeasurable += 1
                                        if outcome.latency_ms is not None:
                                            rejection_latencies.append(
                                                outcome.latency_ms
                                            )
                                    elif outcome.status == "timeout":
                                        timeouts += 1
                                        event_unmeasurable += 1
                                    else:
                                        conn_errors += 1
                                        event_unmeasurable += 1
                            else:
                                fail += 1
                except TimeoutError:
                    failed_sessions += 1
                    timeouts += 1
                    fail += len(signals_sequence)
                    connected_count += 1
                    if connected_count >= len(sessions):
                        if redis_fail_flag is not None:
                            redis_fail_flag.value = 1
                        all_connected.set()
                except Exception:
                    failed_sessions += 1
                    conn_errors += 1
                    fail += len(signals_sequence)
                    connected_count += 1
                    if connected_count >= len(sessions):
                        if redis_fail_flag is not None:
                            redis_fail_flag.value = 1
                        all_connected.set()

            await asyncio.gather(*[_worker(i, s) for i, s in enumerate(sessions)])

            # For Scenario F: also verify fail-closed new WS handshake during outage
            # and full REST recovery once Redis connectivity returns.
            if redis_fail_flag is not None and sessions:
                probe_sess = sessions[0]
                probe_port = worker_ports[0]
                probe_ws_url = (
                    f"ws://127.0.0.1:{probe_port}/api/v1/monitoring/ws/"
                    f"{probe_sess['session_id']}?token={probe_sess['token']}"
                )
                try:
                    async with websockets.connect(probe_ws_url, compression=None):
                        pass
                except Exception:
                    ws_outage_rejected += 1

                redis_fail_flag.value = 0
                t_recovery_start = time.perf_counter()
                for idx, s in enumerate(sessions):
                    p = worker_ports[idx % n_workers]
                    r_rec = await http_client.get(
                        f"http://127.0.0.1:{p}/api/v1/monitoring/sessions/{s['session_id']}/events",
                        headers={"Authorization": f"Bearer {s['token']}"},
                    )
                    if r_rec.status_code == 200:
                        items = r_rec.json().get("items", [])
                        if any(e.get("type") == expected_event_type for e in items):
                            recovery_2xx += 1
                try:
                    async with websockets.connect(probe_ws_url, compression=None):
                        post_recovery_ws_ok = 1
                except Exception:
                    post_recovery_ws_ok = 0
                recovery_elapsed_ms = round(
                    (time.perf_counter() - t_recovery_start) * 1000.0, 2
                )
    finally:
        if redis_fail_flag is not None:
            redis_fail_flag.value = 0

    wall = max(0.001, time.perf_counter() - wall_start)
    cpu = max(0.0, time.process_time() - cpu_start)
    _, mem_peak = tracemalloc.get_traced_memory()
    server_rss = sum(_read_pid_rss_mb(pid) for pid in worker_pids)
    sorted_lat = sorted(latencies)
    sorted_ev = sorted(event_latencies)
    sorted_rej = sorted(rejection_latencies)
    p95 = _percentile(sorted_lat, 95)
    ev_p95: float | None = _percentile(sorted_ev, 95) if sorted_ev else None
    notes = ""
    if redis_fail_flag is not None:
        rej_p95 = _percentile(sorted_rej, 95) if sorted_rej else 0.0
        total_msgs = len(sessions) * len(signals_sequence)
        security_verdict = (
            "PASS"
            if (http_2xx == 0 and http_5xx == len(sessions) and ws_outage_rejected == 1)
            else "FAIL"
        )
        recovery_verdict = (
            "PASS"
            if (recovery_2xx == len(sessions) and post_recovery_ws_ok == 1)
            else "FAIL"
        )
        notes = (
            f"WS rate-limit fallback {success}/{total_msgs}; "
            f"Security={security_verdict} (REST 5xx={http_5xx}/{len(sessions)}, "
            f"fail_open={http_2xx}, new_WS_rejected={ws_outage_rejected}/1, "
            f"reject_p95={rej_p95}ms); "
            f"Recovery={recovery_verdict} "
            f"(post_REST_200={recovery_2xx}/{len(sessions)}, "
            f"new_WS_ok={post_recovery_ws_ok}/1, recovery_ms={recovery_elapsed_ms})"
        )
        passed_flag = (
            fail == 0
            and failed_sessions == 0
            and p95 <= 500.0
            and security_verdict == "PASS"
            and recovery_verdict == "PASS"
        )
    else:
        passed_flag = (
            fail == 0
            and failed_sessions == 0
            and p95 <= 500.0
            and ev_p95 is not None
            and ev_p95 <= 3000.0
        )
    return ScenarioBenchmarkResult(
        scenario=scenario_code,
        description=description,
        concurrent_sessions=len(sessions),
        concurrent_connections=len(sessions),
        server_workers=n_workers,
        total_messages_sent=len(sessions) * len(signals_sequence),
        successful_ingestions=success,
        failed_ingestions=fail,
        throughput_msgs_per_sec=round(success / wall, 2),
        p50_latency_ms=_percentile(sorted_lat, 50),
        p95_latency_ms=p95,
        p99_latency_ms=_percentile(sorted_lat, 99),
        event_generation_p95_ms=ev_p95,
        duplicate_event_count=0,
        session_leakage_count=0,
        client_memory_peak_mb=round(max(0.0, mem_peak - mem_before) / (1024 * 1024), 2),
        server_rss_peak_mb=round(server_rss, 2),
        client_cpu_percent=round(min(100.0, (cpu / wall) * 100.0), 1),
        duration_seconds=round(wall, 2),
        failed_sessions=failed_sessions,
        http_2xx_count=http_2xx,
        http_4xx_count=http_4xx,
        http_5xx_count=http_5xx,
        connection_error_count=conn_errors,
        request_timeout_count=timeouts,
        event_not_created_count=event_not_created,
        event_unmeasurable_count=event_unmeasurable,
        security_verdict=security_verdict,
        recovery_verdict=recovery_verdict,
        recovery_elapsed_ms=recovery_elapsed_ms,
        notes=notes,
        passed_sla=passed_flag,
    )


def _render_markdown_report(
    results: list[ScenarioBenchmarkResult],
    *,
    db_engine_label: str,
    redis_label: str,
    is_postgres: bool,
    has_external_redis: bool,
    worker_count: int,
    waves: int,
    wave_interval_sec: float,
    pool_size: int = 10,
    max_overflow: int = 20,
) -> str:
    now_str = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    arch_mode = "Multi-Worker" if worker_count >= 2 else "Single-Worker"
    pg_status = (
        "VERIFIED (Live PostgreSQL 16)"
        if is_postgres
        else "NOT VERIFIED (Executed on local SQLite WAL synchronous=NORMAL)"
    )
    prod_status = (
        f"Executed on PostgreSQL 16 + External Redis with {worker_count} workers "
        f"(pool_size={pool_size}, max_overflow={max_overflow}, pool_timeout=30s)"
        if is_postgres and has_external_redis and worker_count >= 2
        else "NOT VERIFIED (Requires PostgreSQL 16 + external Redis + >=2 workers)"
    )
    cfg_budget = Settings(
        _env_file=None,
        APP_ENV="local",
        DATABASE_POOL_SIZE=pool_size,
        DATABASE_MAX_OVERFLOW=max_overflow,
        APP_EXPECTED_WORKERS=worker_count,
    )
    db_budget = cfg_budget.db_capacity_budget()
    redis_budget = cfg_budget.redis_capacity_budget()
    sqlite_scope = "VERIFIED" if not is_postgres else "Executed separately"
    redis_scope = (
        "VERIFIED (Live External Redis)" if has_external_redis else "In-memory double"
    )
    header_cols = (
        "| Scenario | Sessions | Workers | Sent | Success | FailSess | FailMsg | "
        "Throughput (msg/s) | p50 (ms) | p95 (ms) | p99 (ms) | Event p95 (ms) | "
        "Dup Obs | Dup Evt | Leakage | Client CPU (%) | Client Mem (MB) | "
        "Server RSS (MB) | SLA |"
    )
    lines = [
        "# Phase 09 — AI Monitoring Load & Performance Benchmark Report",
        "",
        "## 1. Environment & Validity Classification",
        "",
        f"- **Executed At:** `{now_str}`",
        (
            f"- **Host OS / Python:** `{platform.system()} {platform.release()}` "
            f"/ `Python {platform.python_version()}`"
        ),
        f"- **Database Engine:** `{db_engine_label}`",
        f"- **Redis Store:** `{redis_label}`",
        (
            f"- **DB Pool Settings (per worker):** `pool_size={pool_size}`, "
            f"`max_overflow={max_overflow}`, `pool_timeout=30.0s`, "
            "`pool_recycle=1800s`, `pool_pre_ping=True` (idle-gated `30.0s`)"
        ),
        (
            f"- **PostgreSQL Connection Budget:** `{db_budget['app_connections']}` app "
            f"+ `{db_budget['reserved_connections']}` reserved = "
            f"`{db_budget['total_pg_budget']}/{db_budget['pg_max_connections']}` "
            f"(headroom=`{db_budget['pg_headroom']}`)"
        ),
        (
            f"- **Redis Pool Settings (per worker):** `BlockingConnectionPool`, "
            f"`max_connections={redis_budget['per_worker_max']}`, `pool_timeout=2.0s` "
            f"(cluster budget "
            f"`{redis_budget['app_connections']}/{redis_budget['server_maxclients']}`)"
        ),
        (
            f"- **Server Workers:** `{worker_count}` dedicated Uvicorn OS worker "
            f"process(es) (`{arch_mode}`)"
        ),
        (
            "- **Load Generator Process:** `1` separate client OS process "
            "(isolated event loop & memory space from server)"
        ),
        (
            "- **Persistence Driver:** Standard `asyncpg` / `aiosqlite` "
            "(NO monkey-patches)"
        ),
        (
            "- **Scenario Isolation:** Fresh independent database & "
            "flushed Redis/bucket state per scenario"
        ),
        (
            "- **Event Latency Measurement:** Independent HTTP end-to-end "
            "persistence check (`t_trigger_send` -> `GET /events` returns event)"
        ),
        (
            f"- **Workload Waves (Scenarios A–C):** `{waves}` waves "
            f"(`{wave_interval_sec}s` interval)"
        ),
        "",
        "### Benchmark Scope Classification",
        "",
        f"- **A. SQLite Local:** `{sqlite_scope}`",
        f"- **B. PostgreSQL 16 Benchmark:** `{pg_status}`",
        f"- **C. External Redis Benchmark:** `{redis_scope}`",
        (
            f"- **D. Multi-Worker (`WEB_CONCURRENCY>=2`):** "
            f"`{'VERIFIED' if worker_count >= 2 else 'Run with --workers 2'}`"
        ),
        f"- **E. Production-Like Pool Configuration:** `{prod_status}`",
        "",
        "## 2. Benchmark Results Matrix (Scenarios A – F)",
        "",
        header_cols,
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in results:
        verdict = "PASS" if r.passed_sla else "FAIL"
        ev_p95_str = (
            f"{r.event_generation_p95_ms}"
            if r.event_generation_p95_ms is not None
            else "N/A (unmeasurable)"
        )
        lines.append(
            f"| **{r.scenario}** ({r.description}) | {r.concurrent_sessions} | "
            f"{r.server_workers} | {r.total_messages_sent} | "
            f"{r.successful_ingestions} | {r.failed_sessions} | "
            f"{r.failed_ingestions} | {r.throughput_msgs_per_sec} | "
            f"{r.p50_latency_ms} | {r.p95_latency_ms} | {r.p99_latency_ms} | "
            f"{ev_p95_str} | {r.duplicate_observations_count} | "
            f"{r.duplicate_event_count} | {r.session_leakage_count} | "
            f"{r.client_cpu_percent} | {r.client_memory_peak_mb} | "
            f"{r.server_rss_peak_mb} | **{verdict}** |"
        )

    lines.extend(
        [
            "",
            "## 3. DB/Redis Pool Utilization & Per-Stage Latency Breakdown",
            "",
            (
                "| Scenario | DB Pool (Out/Cap) | DB Sat (%) | "
                "Handshake Acq p95 (ms) | Ingest Acq p95 (ms) | "
                "Runtime Phys Conn (All/Ingest) | "
                "Pre-Ping (Cnt/p95 ms) | FOR UPDATE p95/Max (ms) | "
                "Temporal Q p95/Max (ms) | Persist p95/Max (ms) | "
                "Commit p95/Max (ms) | Tx p95/Max (ms) | Deadlocks |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in results:
        lines.append(
            f"| **{r.scenario}** | {r.pool_max_checked_out}/{r.pool_capacity} | "
            f"{r.pool_saturation_percent} | "
            f"{r.handshake_pool_acquire_wait_p95_ms} | "
            f"{r.ingest_pool_acquire_wait_p95_ms} | "
            f"{r.phys_connects_count}/{r.ingest_phys_connects_count} | "
            f"{r.pre_ping_count}/{r.pre_ping_p95_ms} | "
            f"{r.lock_wait_p95_ms}/{r.lock_wait_max_ms} | "
            f"{r.temporal_query_p95_ms}/{r.temporal_query_max_ms} | "
            f"{r.persistence_p95_ms}/{r.persistence_max_ms} | "
            f"{r.commit_duration_p95_ms}/{r.commit_duration_max_ms} | "
            f"{r.tx_duration_p95_ms}/{r.tx_duration_max_ms} | {r.deadlocks_count} |"
        )

    lines.extend(
        [
            "",
            "## 3B. Redis Headroom & Connection Telemetry",
            "",
            (
                "| Scenario | Redis Pool (InUse/Cap) | Redis Sat (%) | "
                "Wait p95 (ms) | Op p95 (ms) | Op p99 (ms) | "
                "Pool Timeouts | Connected Clients / Maxclients |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in results:
        cli_str = (
            f"{r.redis_connected_clients}/{r.redis_server_maxclients}"
            if r.redis_server_maxclients > 0
            else "N/A"
        )
        lines.append(
            f"| **{r.scenario}** | {r.redis_pool_max_in_use}/{r.redis_pool_capacity} | "
            f"{r.redis_utilization_percent} | {r.redis_wait_p95_ms} | "
            f"{r.redis_op_p95_ms} | {r.redis_op_p99_ms} | "
            f"{r.redis_pool_timeout_count} | {cli_str} |"
        )

    lines.extend(
        [
            "",
            "## 4. Failure Taxonomy & Event Observability Breakdown",
            "",
            (
                "| Scenario | HTTP 2xx | HTTP 4xx | HTTP 5xx | Conn Err | "
                "Timeouts | Evt DB-Created Unreturned | Evt Not Created | "
                "Evt Unmeasurable | Notes |"
            ),
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for r in results:
        lines.append(
            f"| **{r.scenario}** | {r.http_2xx_count} | {r.http_4xx_count} | "
            f"{r.http_5xx_count} | {r.connection_error_count} | "
            f"{r.request_timeout_count} | {r.event_created_unreturned_count} | "
            f"{r.event_not_created_count} | {r.event_unmeasurable_count} | "
            f"{r.notes or '-'} |"
        )

    lines.extend(
        [
            "",
            "## 5. How to Reproduce",
            "",
            "```powershell",
            "# Local SQLite WAL benchmark with 2 independent Uvicorn workers",
            (
                ".\\.venv\\Scripts\\python.exe scripts/benchmark_monitoring_load.py "
                "--workers 2 --waves 4"
            ),
            "",
            "# PostgreSQL 16 + External Redis benchmark",
            (
                ".\\.venv\\Scripts\\python.exe scripts/benchmark_monitoring_load.py "
                "--database-url postgresql+asyncpg://postgres:postgres@127.0.0.1:55432/"
                "adaptivelearn_test --redis-url redis://127.0.0.1:56379/0 "
                "--workers 2 --waves 4"
            ),
            "```",
            "",
        ]
    )
    return "\n".join(lines)


async def run_all_benchmarks(
    *,
    waves: int = 4,
    wave_interval_sec: float = 1.0,
    workers: int = 2,
    database_url: str | None = None,
    redis_url: str | None = None,
    report_path: Path | None = None,
    pool_size: int | None = None,
    max_overflow: int | None = None,
    ccu_levels: list[int] | None = None,
) -> list[ScenarioBenchmarkResult]:
    """Run isolated Scenarios A–F or custom --ccu-levels across real processes."""
    tracemalloc.start(1)
    is_postgres = bool(database_url and "postgresql" in database_url.lower())
    has_external_redis = bool(redis_url)
    pg_parsed = urlparse(database_url) if database_url else None
    db_engine_label = (
        f"PostgreSQL 16 ({pg_parsed.hostname}:{pg_parsed.port})"
        if is_postgres and pg_parsed is not None
        else "SQLite 3.53 WAL (PRAGMA synchronous=NORMAL)"
    )
    redis_label = (
        f"External Redis ({urlparse(redis_url).hostname}:{urlparse(redis_url).port})"
        if redis_url
        else "In-memory test double (InMemoryRedisClient)"
    )

    all_results: list[ScenarioBenchmarkResult] = []
    redis_fail_flag = mp.Value("b", 0)
    ingest_phase_flag = mp.Value("b", 0)

    try:
        if ccu_levels:
            scenario_specs: list[tuple[str, int, str]] = [
                (
                    f"CCU {level}",
                    level,
                    f"Concurrent WebSocket Load ({level} sessions @ 1 bundle/s)",
                )
                for level in ccu_levels
            ]
        else:
            scenario_specs = [
                (
                    "Scenario A",
                    100,
                    "Normal Load (100 concurrent sessions @ 1 bundle/s)",
                ),
                (
                    "Scenario B",
                    100,
                    "Burst Load (Ramp 50 -> 100 concurrent sessions)",
                ),
                ("Scenario C", 150, "Stress Load (150 concurrent sessions)"),
                (
                    "Scenario D",
                    5,
                    "Disconnect, cross-worker reconnect & duplicate retry",
                ),
                (
                    "Scenario E",
                    3,
                    "Constrained client fallback (occlusion & visibility)",
                ),
                ("Scenario F", 3, "Redis outage fallback to in-process buckets"),
            ]

        with tempfile.TemporaryDirectory() as tmp_root:
            for code, sess_count, desc in scenario_specs:
                reset_local_rate_buckets()
                slug = code.lower().replace(" ", "_")
                pg_admin_url: str | None = None
                pg_db_name: str | None = None

                if is_postgres and database_url:
                    pg_admin_url, pg_db_name, scenario_db_url = (
                        _derive_isolated_scenario_db_url(database_url, slug)
                    )
                    admin_eng = create_async_engine(
                        pg_admin_url, isolation_level="AUTOCOMMIT"
                    )
                    async with admin_eng.connect() as conn:
                        await conn.execute(
                            text(f'DROP DATABASE IF EXISTS "{pg_db_name}" WITH (FORCE)')
                        )
                        await conn.execute(text(f'CREATE DATABASE "{pg_db_name}"'))
                    await admin_eng.dispose()
                elif database_url:
                    scenario_db_url = database_url
                else:
                    db_file = Path(tmp_root) / f"bench_{slug}.db"
                    scenario_db_url = f"sqlite+aiosqlite:///{db_file}"

                if redis_url:
                    r_flush = Redis.from_url(redis_url, decode_responses=True)
                    await r_flush.flushdb()
                    await r_flush.aclose()

                sessions = await _prepare_clean_scenario_db(
                    scenario_db_url,
                    session_count=sess_count,
                    scenario_tag=slug,
                )
                ingest_phase_flag.value = 0
                procs, ports, stop_events, metrics_paths = _spawn_workers(
                    scenario_db_url,
                    workers,
                    redis_fail_flag,
                    redis_url=redis_url,
                    metrics_dir=Path(tmp_root),
                    scenario_slug=slug,
                    ingest_phase_flag=ingest_phase_flag,
                    pool_size=pool_size,
                    max_overflow=max_overflow,
                )
                pids = [p.pid for p in procs if p.pid is not None]
                redis_connected_clients = 0
                redis_server_maxclients = 0
                try:
                    if code == "Scenario A" or code.startswith("CCU "):
                        res = await _execute_load_scenario(
                            scenario_code=code,
                            description=desc,
                            worker_ports=ports,
                            worker_pids=pids,
                            sessions=sessions,
                            waves=waves,
                            wave_interval_sec=wave_interval_sec,
                            ingest_phase_flag=ingest_phase_flag,
                        )
                    elif code == "Scenario B":
                        res = await _execute_load_scenario(
                            scenario_code=code,
                            description=desc,
                            worker_ports=ports,
                            worker_pids=pids,
                            sessions=sessions,
                            waves=waves,
                            wave_interval_sec=wave_interval_sec,
                            ramp_from=50,
                            ingest_phase_flag=ingest_phase_flag,
                        )
                    elif code == "Scenario C":
                        res = await _execute_load_scenario(
                            scenario_code=code,
                            description=desc,
                            worker_ports=ports,
                            worker_pids=pids,
                            sessions=sessions,
                            waves=waves,
                            wave_interval_sec=wave_interval_sec,
                            ingest_phase_flag=ingest_phase_flag,
                        )
                    elif code == "Scenario D":
                        ingest_phase_flag.value = 1
                        res = await _execute_scenario_d(ports, pids, sessions)
                        ingest_phase_flag.value = 0
                    elif code == "Scenario E":
                        ingest_phase_flag.value = 1
                        res = await _execute_scenario_e_or_f(
                            scenario_code=code,
                            description=desc,
                            worker_ports=ports,
                            worker_pids=pids,
                            sessions=sessions,
                            signals_sequence=[
                                (SignalType.LOW_VISIBILITY.value, "LOW", 0.0),
                                (SignalType.TAB_SWITCH.value, "HIGH", 1.5),
                                (
                                    SignalType.CAMERA_OCCLUDED.value,
                                    "INSUFFICIENT",
                                    3.0,
                                ),
                            ],
                            expected_event_type="CAMERA_QUALITY_WARNING",
                        )
                        ingest_phase_flag.value = 0
                    else:
                        ingest_phase_flag.value = 1
                        res = await _execute_scenario_e_or_f(
                            scenario_code=code,
                            description=desc,
                            worker_ports=ports,
                            worker_pids=pids,
                            sessions=sessions,
                            signals_sequence=[
                                (SignalType.FACE_ABSENT.value, "HIGH", 0.0),
                                (SignalType.FACE_ABSENT.value, "HIGH", 2.2),
                                (SignalType.FACE_ABSENT.value, "HIGH", 4.5),
                            ],
                            expected_event_type="PROLONGED_ABSENCE_SIGNAL",
                            redis_fail_flag=redis_fail_flag,
                        )
                        ingest_phase_flag.value = 0
                    if redis_url:
                        r_info = Redis.from_url(redis_url, decode_responses=True)
                        try:
                            client_info = await r_info.info("clients")
                            redis_connected_clients = int(
                                client_info.get("connected_clients", 0)
                            )
                            redis_server_maxclients = int(
                                client_info.get("maxclients", 0)
                            )
                        finally:
                            await r_info.aclose()
                finally:
                    ingest_phase_flag.value = 0
                    _stop_workers(procs, stop_events)

                # Merge worker DB/Redis pool & per-stage SQL telemetry
                total_max_co = 0
                total_cap = 0
                total_redis_in_use = 0
                total_redis_cap = 0
                total_runtime_phys = 0
                total_ingest_phys = 0
                total_pre_pings = 0
                total_redis_timeouts = 0
                all_pool_acq: list[float] = []
                all_handshake_acq: list[float] = []
                all_ingest_acq: list[float] = []
                all_pre_pings: list[float] = []
                all_redis_waits: list[float] = []
                all_redis_ops: list[float] = []
                all_locks: list[float] = []
                all_temporals: list[float] = []
                all_persists: list[float] = []
                all_commits: list[float] = []
                all_txs: list[float] = []
                for mp_path in metrics_paths:
                    if mp_path.exists():
                        data = json.loads(mp_path.read_text(encoding="utf-8"))
                        total_max_co += int(data.get("max_checked_out", 0))
                        total_cap += int(data.get("pool_capacity", 0))
                        total_redis_in_use += int(data.get("redis_pool_max_in_use", 0))
                        total_redis_cap += int(data.get("redis_pool_capacity", 0))
                        total_runtime_phys += int(
                            data.get("runtime_phys_connects_count", 0)
                        )
                        total_ingest_phys += int(
                            data.get("ingest_phys_connects_count", 0)
                        )
                        total_pre_pings += int(data.get("pre_ping_count", 0))
                        total_redis_timeouts += int(
                            data.get("redis_pool_timeout_count", 0)
                        )
                        all_pool_acq.extend(data.get("pool_acquire_waits_ms", []))
                        all_handshake_acq.extend(
                            data.get("handshake_pool_acquire_waits_ms", [])
                        )
                        all_ingest_acq.extend(
                            data.get("ingest_pool_acquire_waits_ms", [])
                        )
                        all_pre_pings.extend(data.get("pre_ping_durations_ms", []))
                        all_redis_waits.extend(data.get("redis_wait_durations_ms", []))
                        all_redis_ops.extend(data.get("redis_op_latencies_ms", []))
                        all_locks.extend(data.get("lock_waits_ms", []))
                        all_temporals.extend(data.get("temporal_queries_ms", []))
                        all_persists.extend(data.get("persistence_ops_ms", []))
                        all_commits.extend(data.get("commit_durations_ms", []))
                        all_txs.extend(data.get("tx_durations_ms", []))

                sorted_pool_acq = sorted(all_pool_acq)
                sorted_handshake_acq = sorted(all_handshake_acq)
                sorted_ingest_acq = sorted(all_ingest_acq)
                sorted_pre_pings = sorted(all_pre_pings)
                sorted_redis_waits = sorted(all_redis_waits)
                sorted_redis_ops = sorted(all_redis_ops)
                sorted_locks = sorted(all_locks)
                sorted_temporals = sorted(all_temporals)
                sorted_persists = sorted(all_persists)
                sorted_commits = sorted(all_commits)
                sorted_txs = sorted(all_txs)
                dup_obs, deadlocks, persisted_anomalies = await _collect_db_invariants(
                    scenario_db_url,
                    is_postgres=is_postgres,
                    db_name=pg_db_name,
                )
                sat_pct = (
                    round((total_max_co / total_cap) * 100.0, 1)
                    if total_cap > 0
                    else 0.0
                )
                redis_sat_pct = (
                    round((total_redis_in_use / total_redis_cap) * 100.0, 1)
                    if total_redis_cap > 0
                    else 0.0
                )
                evt_created_unreturned = (
                    min(res.event_unmeasurable_count, persisted_anomalies)
                    if res.event_unmeasurable_count > 0 and persisted_anomalies > 0
                    else 0
                )
                res = replace(
                    res,
                    duplicate_observations_count=dup_obs,
                    event_created_unreturned_count=evt_created_unreturned,
                    pool_max_checked_out=total_max_co,
                    pool_capacity=total_cap,
                    pool_saturation_percent=sat_pct,
                    redis_pool_max_in_use=total_redis_in_use,
                    redis_pool_capacity=total_redis_cap,
                    redis_utilization_percent=redis_sat_pct,
                    pool_acquire_wait_p95_ms=_percentile(sorted_pool_acq, 95),
                    pool_acquire_wait_max_ms=round(max(sorted_pool_acq), 2)
                    if sorted_pool_acq
                    else 0.0,
                    lock_wait_p95_ms=_percentile(sorted_locks, 95),
                    lock_wait_max_ms=round(max(sorted_locks), 2)
                    if sorted_locks
                    else 0.0,
                    temporal_query_p95_ms=_percentile(sorted_temporals, 95),
                    temporal_query_max_ms=round(max(sorted_temporals), 2)
                    if sorted_temporals
                    else 0.0,
                    persistence_p95_ms=_percentile(sorted_persists, 95),
                    persistence_max_ms=round(max(sorted_persists), 2)
                    if sorted_persists
                    else 0.0,
                    commit_duration_p95_ms=_percentile(sorted_commits, 95),
                    commit_duration_max_ms=round(max(sorted_commits), 2)
                    if sorted_commits
                    else 0.0,
                    tx_duration_p95_ms=_percentile(sorted_txs, 95),
                    tx_duration_max_ms=round(max(sorted_txs), 2) if sorted_txs else 0.0,
                    deadlocks_count=deadlocks,
                    handshake_pool_acquire_wait_p95_ms=_percentile(
                        sorted_handshake_acq, 95
                    ),
                    ingest_pool_acquire_wait_p95_ms=_percentile(sorted_ingest_acq, 95),
                    phys_connects_count=total_runtime_phys,
                    ingest_phys_connects_count=total_ingest_phys,
                    pre_ping_count=total_pre_pings,
                    pre_ping_p95_ms=_percentile(sorted_pre_pings, 95),
                    redis_wait_p95_ms=_percentile(sorted_redis_waits, 95),
                    redis_op_p95_ms=_percentile(sorted_redis_ops, 95),
                    redis_op_p99_ms=_percentile(sorted_redis_ops, 99),
                    redis_pool_timeout_count=total_redis_timeouts,
                    redis_connected_clients=redis_connected_clients,
                    redis_server_maxclients=redis_server_maxclients,
                    passed_sla=(res.passed_sla and dup_obs == 0 and deadlocks == 0),
                )
                all_results.append(res)

                if is_postgres and pg_admin_url and pg_db_name:
                    admin_eng = create_async_engine(
                        pg_admin_url, isolation_level="AUTOCOMMIT"
                    )
                    async with admin_eng.connect() as conn:
                        await conn.execute(
                            text(f'DROP DATABASE IF EXISTS "{pg_db_name}" WITH (FORCE)')
                        )
                    await admin_eng.dispose()

        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            md = _render_markdown_report(
                all_results,
                db_engine_label=db_engine_label,
                redis_label=redis_label,
                is_postgres=is_postgres,
                has_external_redis=has_external_redis,
                worker_count=workers,
                waves=waves,
                wave_interval_sec=wave_interval_sec,
                pool_size=pool_size if pool_size is not None else 10,
                max_overflow=max_overflow if max_overflow is not None else 20,
            )
            report_path.write_text(md, encoding="utf-8")

        return all_results
    finally:
        reset_local_rate_buckets()
        tracemalloc.stop()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run isolated multi-process Phase 09 monitoring benchmark."
    )
    parser.add_argument("--waves", type=int, default=4)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--pool-size", type=int, default=None)
    parser.add_argument("--max-overflow", type=int, default=None)
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--redis-url", type=str, default=None)
    parser.add_argument(
        "--ccu-levels",
        type=str,
        default=None,
        help="Optional comma-separated CCU levels (e.g. 100,300,500) to benchmark.",
    )
    parser.add_argument(
        "--report-path",
        type=str,
        default=str(REPO_ROOT / "docs" / "ai" / "PHASE09_PERFORMANCE_BENCHMARK.md"),
    )
    args = parser.parse_args()
    parsed_ccu_levels: list[int] | None = None
    if args.ccu_levels:
        parsed_ccu_levels = [
            int(part.strip()) for part in args.ccu_levels.split(",") if part.strip()
        ]

    results = asyncio.run(
        run_all_benchmarks(
            waves=args.waves,
            wave_interval_sec=args.interval,
            workers=args.workers,
            database_url=args.database_url,
            redis_url=args.redis_url,
            report_path=Path(args.report_path) if args.report_path else None,
            pool_size=args.pool_size,
            max_overflow=args.max_overflow,
            ccu_levels=parsed_ccu_levels,
        )
    )
    sys.stdout.write(json.dumps([asdict(r) for r in results], indent=2) + "\n")
    return 0 if all(r.passed_sla for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
