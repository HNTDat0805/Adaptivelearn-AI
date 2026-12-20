"""Centralized, typed application configuration using Pydantic Settings."""

import json
import os
import ssl
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_allowed_origins(v: object) -> list[str]:
    if isinstance(v, str):
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            import json

            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            except json.JSONDecodeError:
                pass
        return [origin.strip() for origin in v.split(",") if origin.strip()]
    if isinstance(v, (list, tuple, set)):
        return [str(item).strip() for item in v if str(item).strip()]
    return ["http://localhost:3000", "http://localhost:5173"]


AllowedOriginsType = Annotated[list[str] | str, BeforeValidator(_parse_allowed_origins)]

# Markers that identify template/example values which must never be used as
# real secrets in staging or production (e.g. values copied from .env examples).
_PLACEHOLDER_MARKERS = ("insecure", "replace", "changethis", "change_me", "changeme")


def _is_placeholder(value: str) -> bool:
    """Return True when value looks like a template placeholder, not a real secret."""
    lowered = value.lower()
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def _is_weak_secret(value: str) -> bool:
    """Return True when a signing secret is a placeholder or shorter than 32 chars."""
    return _is_placeholder(value) or len(value) < 32


_ASYNCPG_STRIPPED_QUERY_PARAMS = frozenset(
    {
        "sslmode",
        "channel_binding",
        "gssencmode",
        "target_session_attrs",
        "pgbouncer",
        "supa",
    }
)


def _is_local_database_url(url: str) -> bool:
    """Return True when a database URL targets localhost or loopback."""
    return "@localhost" in url or "@127.0.0.1" in url


def _is_pooled_database_url(raw: str) -> bool:
    """Return True when a non-SQLite database URL targets a transaction pooler."""
    if not raw or "sqlite" in raw.lower():
        return False
    parts = urlsplit(raw)
    hostname = (parts.hostname or "").lower()
    if "-pooler" in hostname or "pooler." in hostname:
        return True
    try:
        if parts.port == 6543:
            return True
    except ValueError:
        pass
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() == "pgbouncer" and value.strip().lower() in (
            "",
            "1",
            "true",
            "yes",
        ):
            return True
    return False


def parse_asyncpg_url_and_connect_args(
    raw_url: str, *, is_vercel_serverless: bool = False
) -> tuple[str, dict[str, Any]]:
    """Convert a Postgres URL into an asyncpg URL plus driver connect_args.

    Strips libpq/PgBouncer query parameters unsupported by asyncpg.connect()
    and maps sslmode to asyncpg's ``ssl`` argument while disabling statement
    caching for PgBouncer/serverless transaction poolers.
    """
    if "sqlite" in raw_url:
        return raw_url, {}

    url = raw_url
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql+psycopg://"):
        url = url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)

    parts = urlsplit(url)
    kept_params: list[tuple[str, str]] = []
    sslmode: str | None = None
    has_pgbouncer_param = False

    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lower_key = key.lower()
        if lower_key in _ASYNCPG_STRIPPED_QUERY_PARAMS:
            if lower_key == "sslmode" and value:
                sslmode = value.strip().lower()
            elif lower_key == "pgbouncer":
                has_pgbouncer_param = value.strip().lower() in ("", "1", "true", "yes")
            continue
        kept_params.append((key, value))

    sanitized_url = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(kept_params),
            parts.fragment,
        )
    )

    connect_args: dict[str, Any] = {}
    if sslmode == "disable":
        connect_args["ssl"] = False
    elif sslmode in ("allow", "prefer", "require"):
        connect_args["ssl"] = "require"
    elif sslmode == "verify-ca":
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        connect_args["ssl"] = ctx
    elif sslmode == "verify-full":
        connect_args["ssl"] = ssl.create_default_context()

    hostname = (parts.hostname or "").lower()
    if is_vercel_serverless or "-pooler" in hostname or has_pgbouncer_param:
        connect_args["statement_cache_size"] = 0

    return sanitized_url, connect_args


class Settings(BaseSettings):
    """Application settings with environment variable support and validation."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    APP_NAME: str = "AdaptiveLearn AI"
    APP_ENV: Literal["local", "development", "staging", "production", "test"] = "local"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    HOST: str = "0.0.0.0"  # nosec B104
    PORT: int = 8000

    SECRET_KEY: str = "local-dev-insecure-secret-key-replace-in-production-min32chars"

    ALLOWED_ORIGINS: AllowedOriginsType = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]

    # Database Configuration
    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn"
    )
    DATABASE_URL_POOLED: str | None = None
    DATABASE_URL_DIRECT: str | None = None
    POSTGRES_URL: str | None = None
    POSTGRES_PRISMA_URL: str | None = None
    NEON_DATABASE_URL: str | None = None
    NEON_POSTGRES_URL: str | None = None
    NEON_POSTGRES_PRISMA_URL: str | None = None
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: float = 30.0
    DATABASE_POOL_RECYCLE: int = 1800
    DATABASE_POOL_PRE_PING: bool = True
    DATABASE_POOL_PRE_PING_IDLE_SECONDS: float = 30.0
    DATABASE_COMMAND_TIMEOUT_SECONDS: float = 30.0
    DATABASE_STATEMENT_TIMEOUT_MS: int = 30000
    DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS: int = 60000
    DATABASE_APPLICATION_NAME: str = "adaptivelearn-api"
    DATABASE_ECHO: bool = False
    POSTGRES_MAX_CONNECTIONS_BUDGET: int = 100
    POSTGRES_RESERVED_CONNECTIONS: int = 15

    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_SOCKET_TIMEOUT: float = 5.0
    REDIS_SOCKET_CONNECT_TIMEOUT: float = 5.0
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_POOL_TIMEOUT: float = 2.0
    REDIS_SERVER_MAXCLIENTS: int = 10000
    REDIS_PUBSUB_ENABLED: bool = True
    REDIS_PUBSUB_RECONNECT_BASE_SECONDS: float = 0.5
    REDIS_PUBSUB_RECONNECT_MAX_SECONDS: float = 15.0
    REDIS_PRESENCE_TTL_SECONDS: int = 90
    MONITORING_CONFIG_CACHE_TTL_SECONDS: int = 60

    # Multi-worker / multi-instance capacity budget metadata
    WEB_CONCURRENCY: int | None = None
    APP_EXPECTED_WORKERS: int = 2
    APP_EXPECTED_INSTANCES: int = 1
    AUTH_PASSWORD_HASH_CONCURRENCY: int = 8

    # Object Storage Configuration
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    STORAGE_LOCAL_ROOT: str = "./storage_data"
    STORAGE_S3_BUCKET: str | None = None
    STORAGE_S3_ENDPOINT_URL: str | None = None
    STORAGE_S3_ACCESS_KEY: str | None = None
    STORAGE_S3_SECRET_KEY: str | None = None
    STORAGE_S3_REGION: str = "us-east-1"
    STORAGE_S3_PUBLIC_ENDPOINT_URL: str | None = None
    STORAGE_S3_ADDRESSING_STYLE: Literal["auto", "path", "virtual"] = "auto"
    STORAGE_PRESIGNED_UPLOAD_EXPIRE_SECONDS: int = 900
    STORAGE_PRESIGNED_DOWNLOAD_EXPIRE_SECONDS: int = 300

    # JWT Security Configuration
    JWT_SECRET_KEY: str | None = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "adaptivelearn-backend"
    JWT_AUDIENCE: str = "adaptivelearn-api"

    # Initial Administrator Account (from .env, never hardcoded in code)
    FIRST_SUPERUSER: str | None = None
    FIRST_SUPERUSER_PASSWORD: str | None = None

    # Initial Standard User Accounts (from .env, never hardcoded in code)
    FIRST_USER_1: str | None = None
    FIRST_USER_1_PASSWORD: str | None = None
    FIRST_USER_2: str | None = None
    FIRST_USER_2_PASSWORD: str | None = None
    # Legacy aliases kept for backward compatibility
    FIRST_USER: str | None = None
    FIRST_USER_PASSWORD: str | None = None

    @property
    def has_first_superuser(self) -> bool:
        """Check whether initial superuser credentials are configured."""
        return bool(self.FIRST_SUPERUSER and self.FIRST_SUPERUSER_PASSWORD)

    @property
    def resolved_first_user_1(self) -> str | None:
        """Resolve First User 1 email from FIRST_USER_1 or legacy FIRST_USER."""
        return self.FIRST_USER_1 or self.FIRST_USER

    @property
    def resolved_first_user_1_password(self) -> str | None:
        """Resolve First User 1 password from FIRST_USER_1_PASSWORD or legacy alias."""
        return self.FIRST_USER_1_PASSWORD or self.FIRST_USER_PASSWORD

    @property
    def has_first_user(self) -> bool:
        """Check whether initial standard user 1 credentials are configured."""
        return bool(self.resolved_first_user_1 and self.resolved_first_user_1_password)

    @property
    def has_first_user_1(self) -> bool:
        """Alias checking whether First User 1 credentials are configured."""
        return self.has_first_user

    @property
    def has_first_user_2(self) -> bool:
        """Check whether initial standard user 2 credentials are configured."""
        return bool(self.FIRST_USER_2 and self.FIRST_USER_2_PASSWORD)

    # Phase 8 / Phase 9: Gemini AI Backend Configuration
    GEMINI_ENABLED: bool = False
    GEMINI_API_KEY: SecretStr | None = Field(default=None, repr=False)
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: float = 10.0
    GEMINI_REQUEST_TIMEOUT: float | None = None
    GEMINI_MAX_RETRIES: int = 2
    GEMINI_ANALYSIS_ENABLED: bool = False
    GEMINI_ANALYSIS_INTERVAL: float = 60.0
    GEMINI_MAX_INPUT_SIZE: int = 32768
    GEMINI_API_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_CIRCUIT_BREAKER_THRESHOLD: int = 5
    GEMINI_CIRCUIT_BREAKER_COOLDOWN_SECONDS: float = 60.0

    @property
    def gemini_api_key_unmasked(self) -> str | None:
        """Return the unmasked plain-text Gemini API key if configured, or None."""
        if self.GEMINI_API_KEY is None:
            return None
        return self.GEMINI_API_KEY.get_secret_value()

    @property
    def gemini_request_timeout_resolved(self) -> float:
        """Resolve effective Gemini API request timeout in seconds."""
        if self.GEMINI_REQUEST_TIMEOUT is not None:
            return self.GEMINI_REQUEST_TIMEOUT
        return self.GEMINI_TIMEOUT_SECONDS

    @property
    def is_gemini_monitoring_enabled(self) -> bool:
        """Return whether Gemini monitoring analysis is enabled."""
        if "GEMINI_ANALYSIS_ENABLED" in self.model_fields_set:
            return self.GEMINI_ANALYSIS_ENABLED
        return self.GEMINI_ENABLED

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Course & Learning Content Upload Configuration
    MAX_DOCUMENT_UPLOAD_SIZE_BYTES: int = 50 * 1024 * 1024  # 50 MB
    ALLOWED_DOCUMENT_MIME_TYPES: list[str] = Field(
        default_factory=lambda: [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
            "text/plain",
        ]
    )
    ALLOWED_DOCUMENT_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".pdf", ".docx", ".doc", ".txt"]
    )

    # Phase 9: AI Observational Monitoring Configuration
    # (Values below are configurable experimental defaults, NOT scientific truths.)
    MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS: float = 5.0
    MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS: float = 6.0
    MONITORING_HEAD_DOWN_THRESHOLD_SECONDS: float = 12.0
    MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS: float = 3.0
    MONITORING_TELEMETRY_THROTTLE_SECONDS: float = 2.0
    MONITORING_TELEMETRY_JITTER_SECONDS: float = 1.5
    MONITORING_MAX_STEP_CAP_SECONDS: float = 6.0
    MONITORING_STEP_DURATION_CREDIT_CAP_SECONDS: float = 3.5
    MONITORING_PRESENCE_CREDIT_CAP_SECONDS: float = 5.0
    MONITORING_FLICKER_BRIDGE_SECONDS: float = 1.5
    MONITORING_RECOVERY_CONFIRMATION_SECONDS: float = 1.5
    MONITORING_RECOVERY_CONFIRMATION_SAMPLES: int = 2
    MONITORING_RECOVERY_MIN_SAMPLE_SPACING_SECONDS: float = 0.4
    MONITORING_MULTI_FACE_MIN_OBSERVATIONS: int = 2
    MONITORING_MULTI_FACE_MIN_DURATION_SECONDS: float = 1.5
    MONITORING_MULTI_FACE_MAX_STEP_SECONDS: float = 4.0
    MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS: float = 5.0
    MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS: float = 30.0
    MONITORING_BOUNDED_LATENESS_SECONDS: float = 15.0
    MONITORING_MEDIUM_WINDOW_SECONDS: float = 60.0
    MONITORING_MEDIUM_WINDOW_MIN_EPISODES: int = 3
    MONITORING_MEDIUM_WINDOW_MIN_RATIO: float = 0.40
    MONITORING_MEDIUM_WINDOW_COOLDOWN_SECONDS: float = 60.0
    MONITORING_LONG_WINDOW_SECONDS: float = 300.0
    MONITORING_CONFIDENCE_THRESHOLD: float = 0.5
    MONITORING_RETENTION_DAYS: int = 90
    MONITORING_MAX_SIGNALS_PER_BATCH: int = 100
    MONITORING_STREAM_HEARTBEAT_TIMEOUT_SECONDS: float = 30.0
    MONITORING_INGEST_RATE_LIMIT_PER_MINUTE: int = 120
    MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS: float = 300.0
    MONITORING_LOW_CONFIDENCE_RATIO_THRESHOLD: float = 0.4
    MONITORING_MIN_SIGNALS_FOR_SUFFICIENT_DATA: int = 3
    MONITORING_MEDIAPIPE_ENABLED: bool = True
    MONITORING_MEDIAPIPE_FPS: float = 2.0
    MONITORING_AUTO_ANALYZE_ON_ANOMALY: bool = True
    MONITORING_HEAD_YAW_THRESHOLD_DEGREES: float = 18.0
    MONITORING_HEAD_PITCH_THRESHOLD_DEGREES: float = 20.0
    MONITORING_DEFAULT_SCHEMA_VERSION: str = "1.0"
    MONITORING_SUPPORTED_SCHEMA_VERSIONS: list[str] = Field(
        default_factory=lambda: ["1.0"]
    )
    MONITORING_DEFAULT_MODEL_VERSION: str = "face_landmarker_float16_v1"
    MONITORING_SUPPORTED_MODEL_VERSIONS: list[str] = Field(
        default_factory=lambda: [
            "face_landmarker_float16_v1",
            "dom_fallback_v1",
            "legacy_v1",
        ]
    )
    MONITORING_DEFAULT_CLIENT_PROCESSING_VERSION: str = "mediapipe_cv_v1"
    MONITORING_SUPPORTED_CLIENT_PROCESSING_VERSIONS: list[str] = Field(
        default_factory=lambda: [
            "mediapipe_cv_v1",
            "dom_detector_v1",
            "legacy_v1",
        ]
    )

    # Phase 10: Teacher Intelligence Configuration
    TEACHER_ALERT_DEDUP_WINDOW_MINUTES: int = 30
    TEACHER_INACTIVITY_THRESHOLD_DAYS: int = 7
    TEACHER_LEARNING_ACTIVE_HOURS: int = 24
    TEACHER_STRUGGLE_SCORE_THRESHOLD: float = 50.0
    TEACHER_HIGH_STRUGGLE_SCORE_THRESHOLD: float = 35.0
    TEACHER_MASTERY_ADVANCED_THRESHOLD: float = 85.0
    TEACHER_MASTERY_INTERMEDIATE_THRESHOLD: float = 60.0
    TEACHER_MONITORING_ANOMALY_THRESHOLD: int = 3
    TEACHER_PROGRESSION_STRUGGLING_THRESHOLD: float = 40.0
    TEACHER_PROGRESSION_ADVANCED_THRESHOLD: float = 85.0
    TEACHER_DEFAULT_PAGE_SIZE: int = 20
    TEACHER_MAX_PAGE_SIZE: int = 100

    # Online Classroom WebRTC Configuration (Zero-Hardcoding: ICE STUN/TURN from env)
    WEBRTC_ICE_SERVERS: str = "[]"

    # Phase 11: Production Hardening Configuration
    MAX_REQUEST_BODY_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB limit
    SLOW_REQUEST_THRESHOLD_SECONDS: float = 1.0  # Log warning if request > 1s
    ENABLE_SECURITY_HEADERS: bool = True
    CONTENT_SECURITY_POLICY: str | None = None
    HSTS_MAX_AGE_SECONDS: int = 31536000  # 1 year HSTS
    DATA_RETENTION_STUDENT_DATA_DAYS: int = 365
    DATA_RETENTION_ANALYTICS_DAYS: int = 180
    DATA_RETENTION_AUDIT_LOGS_DAYS: int = 730

    # API Rate Limiting Configuration (Redis-backed across workers)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_TRUSTED_PROXY_IPS: AllowedOriginsType = Field(
        default_factory=lambda: ["127.0.0.1", "::1"]
    )
    RATE_LIMIT_FAIL_CLOSED_ON_AUTH: bool = True
    RATE_LIMIT_LOGIN_MAX_REQUESTS: int = 15
    RATE_LIMIT_LOGIN_WINDOW_SECONDS: int = 60
    RATE_LIMIT_REGISTER_MAX_REQUESTS: int = 10
    RATE_LIMIT_REGISTER_WINDOW_SECONDS: int = 300
    RATE_LIMIT_REFRESH_MAX_REQUESTS: int = 30
    RATE_LIMIT_REFRESH_WINDOW_SECONDS: int = 60
    RATE_LIMIT_AUTH_LOGOUT_MAX_REQUESTS: int = 30
    RATE_LIMIT_AUTH_LOGOUT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_SENSITIVE_MAX_REQUESTS: int = 60
    RATE_LIMIT_SENSITIVE_WINDOW_SECONDS: int = 60

    @property
    def webrtc_ice_servers_parsed(self) -> list[dict[str, Any]]:
        """Parse configured WebRTC ICE servers JSON list safely."""
        raw = (self.WEBRTC_ICE_SERVERS or "").strip()
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if not isinstance(parsed, list):
            return []
        valid: list[dict[str, Any]] = []
        for entry in parsed:
            if isinstance(entry, dict) and "urls" in entry:
                valid.append(entry)
        return valid

    @property
    def redis_total_connection_budget(self) -> int:
        """Total Redis sockets needed across configured workers and instances."""
        return (
            self.REDIS_MAX_CONNECTIONS
            * self.APP_EXPECTED_WORKERS
            * self.APP_EXPECTED_INSTANCES
        )

    @property
    def db_total_connection_budget(self) -> int:
        """Peak DB connections needed across configured workers and instances."""
        return (
            (self.DATABASE_POOL_SIZE + self.DATABASE_MAX_OVERFLOW)
            * self.APP_EXPECTED_WORKERS
            * self.APP_EXPECTED_INSTANCES
        )

    def db_capacity_budget(self) -> dict[str, int]:
        """Return PostgreSQL connection budget breakdown including reserved headroom."""
        per_worker_max = self.DATABASE_POOL_SIZE + self.DATABASE_MAX_OVERFLOW
        app_connections = self.db_total_connection_budget
        reserved_connections = max(0, self.POSTGRES_RESERVED_CONNECTIONS)
        total_pg_budget = app_connections + reserved_connections
        pg_max_connections = self.POSTGRES_MAX_CONNECTIONS_BUDGET
        return {
            "per_worker_max": per_worker_max,
            "workers": self.APP_EXPECTED_WORKERS,
            "instances": self.APP_EXPECTED_INSTANCES,
            "app_connections": app_connections,
            "reserved_connections": reserved_connections,
            "total_pg_budget": total_pg_budget,
            "pg_max_connections": pg_max_connections,
            "pg_headroom": pg_max_connections - total_pg_budget,
        }

    def redis_capacity_budget(self) -> dict[str, int]:
        """Return Redis connection budget breakdown vs configured maxclients."""
        app_connections = self.redis_total_connection_budget
        maxclients = self.REDIS_SERVER_MAXCLIENTS
        return {
            "per_worker_max": self.REDIS_MAX_CONNECTIONS,
            "workers": self.APP_EXPECTED_WORKERS,
            "instances": self.APP_EXPECTED_INSTANCES,
            "app_connections": app_connections,
            "server_maxclients": maxclients,
            "redis_headroom": maxclients - app_connections,
        }

    @property
    def is_vercel_serverless(self) -> bool:
        """Return True when running inside Vercel Serverless environment."""
        return bool(os.environ.get("VERCEL"))

    @property
    def effective_database_url(self) -> str:
        """Resolve the active database URL, preferring remote Postgres on Vercel."""
        if self.is_vercel_serverless:
            for candidate in (
                self.DATABASE_URL,
                self.NEON_DATABASE_URL,
                self.NEON_POSTGRES_URL,
                self.DATABASE_URL_POOLED,
                self.POSTGRES_URL,
                self.NEON_POSTGRES_PRISMA_URL,
                self.POSTGRES_PRISMA_URL,
            ):
                if candidate and not _is_local_database_url(candidate):
                    return candidate
            return self.DATABASE_URL
        if "DATABASE_URL" in self.model_fields_set:
            return self.DATABASE_URL
        return (
            self.NEON_DATABASE_URL
            or self.NEON_POSTGRES_URL
            or self.DATABASE_URL_POOLED
            or self.POSTGRES_URL
            or self.NEON_POSTGRES_PRISMA_URL
            or self.POSTGRES_PRISMA_URL
            or self.DATABASE_URL
        )

    @property
    def uses_vercel_sqlite_fallback(self) -> bool:
        """Return True when Vercel has no remote DATABASE_URL configured."""
        return self.is_vercel_serverless and _is_local_database_url(
            self.effective_database_url
        )

    @property
    def uses_vercel_inmemory_redis_fallback(self) -> bool:
        """Return True when Vercel has no remote REDIS_URL configured."""
        return self.is_vercel_serverless and (
            "localhost" in self.REDIS_URL or "127.0.0.1" in self.REDIS_URL
        )

    @property
    def async_database_url(self) -> str:
        """Ensure database URL uses async driver scheme (postgresql+asyncpg)."""
        if self.uses_vercel_sqlite_fallback:
            sqlite_file = (
                Path(tempfile.gettempdir()) / "adaptivelearn_vercel.db"
            ).as_posix()
            return f"sqlite+aiosqlite:///{sqlite_file}"
        sanitized_url, _ = parse_asyncpg_url_and_connect_args(
            self.effective_database_url,
            is_vercel_serverless=self.is_vercel_serverless,
        )
        return sanitized_url

    def migration_database_url_and_connect_args(self) -> tuple[str, dict[str, Any]]:
        """Resolve database URL and connect_args for Alembic migrations.

        Prefers DATABASE_URL_DIRECT when configured so DDL migrations bypass
        transaction poolers (Neon -pooler / PgBouncer).
        """
        if self.DATABASE_URL_DIRECT and self.DATABASE_URL_DIRECT.strip():
            return parse_asyncpg_url_and_connect_args(
                self.DATABASE_URL_DIRECT.strip(),
                is_vercel_serverless=False,
            )
        return self.async_database_url, dict(self.async_database_connect_args)

    @property
    def is_pooled_database_url(self) -> bool:
        """Return True when database URL targets PgBouncer/Neon transaction pooler."""
        if self.is_vercel_serverless:
            return True
        return _is_pooled_database_url(self.effective_database_url)

    @property
    def async_database_connect_args(self) -> dict[str, Any]:
        """Return driver-specific keyword arguments for asyncpg connections."""
        if self.uses_vercel_sqlite_fallback:
            return {}
        _, connect_args = parse_asyncpg_url_and_connect_args(
            self.effective_database_url,
            is_vercel_serverless=self.is_vercel_serverless,
        )
        return connect_args

    def build_asyncpg_connect_args(self) -> dict[str, Any]:
        """Build runtime asyncpg connect_args including safe timeouts.

        Direct PostgreSQL connections receive startup ``server_settings`` for
        ``application_name``, ``statement_timeout``, and
        ``idle_in_transaction_session_timeout``. Pooled connections (Neon
        ``-pooler`` / PgBouncer transaction mode) omit startup ``server_settings``
        because transaction poolers reject or ignore unsupported startup options.
        """
        if "sqlite" in self.async_database_url:
            return {}
        args = dict(self.async_database_connect_args)
        args["command_timeout"] = self.DATABASE_COMMAND_TIMEOUT_SECONDS
        if not self.is_pooled_database_url:
            server_settings: dict[str, str] = {
                "application_name": self.DATABASE_APPLICATION_NAME,
            }
            if self.DATABASE_STATEMENT_TIMEOUT_MS > 0:
                server_settings["statement_timeout"] = str(
                    self.DATABASE_STATEMENT_TIMEOUT_MS
                )
            if self.DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS > 0:
                server_settings["idle_in_transaction_session_timeout"] = str(
                    self.DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS
                )
            args["server_settings"] = server_settings
        return args

    @property
    def jwt_secret_key_resolved(self) -> str:
        """Resolve effective JWT signing secret key, falling back to SECRET_KEY."""
        return (
            self.JWT_SECRET_KEY if self.JWT_SECRET_KEY is not None else self.SECRET_KEY
        )

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Enforce strict security requirements for production and staging."""
        if (
            self.WEB_CONCURRENCY is not None
            and self.WEB_CONCURRENCY >= 1
            and "APP_EXPECTED_WORKERS" not in self.model_fields_set
        ):
            self.APP_EXPECTED_WORKERS = self.WEB_CONCURRENCY

        if self.APP_ENV in ("production", "staging"):
            if _is_weak_secret(self.SECRET_KEY):
                raise ValueError(
                    f"Insecure SECRET_KEY detected for APP_ENV='{self.APP_ENV}'. "
                    "Production requires a strong SECRET_KEY (>= 32 chars)."
                )

            effective_jwt_key = self.jwt_secret_key_resolved
            if _is_weak_secret(effective_jwt_key):
                raise ValueError(
                    f"Insecure JWT secret key detected for APP_ENV='{self.APP_ENV}'. "
                    "Production requires a strong JWT secret key (>= 32 chars)."
                )

            if self.STORAGE_BACKEND == "s3" and not self.STORAGE_S3_BUCKET:
                raise ValueError(
                    f"STORAGE_S3_BUCKET is required when STORAGE_BACKEND='s3' "
                    f"in '{self.APP_ENV}'."
                )

            if self.DEBUG:
                raise ValueError(f"DEBUG must be false when APP_ENV='{self.APP_ENV}'.")

            # Fail fast instead of silently falling back to local-development
            # defaults (localhost database/cache, localhost CORS origins).
            db_configured = any(
                field in self.model_fields_set
                for field in (
                    "DATABASE_URL",
                    "NEON_DATABASE_URL",
                    "NEON_POSTGRES_URL",
                    "DATABASE_URL_POOLED",
                    "POSTGRES_URL",
                    "NEON_POSTGRES_PRISMA_URL",
                    "POSTGRES_PRISMA_URL",
                )
            )
            if not db_configured:
                raise ValueError(
                    "DATABASE_URL must be explicitly configured when "
                    f"APP_ENV='{self.APP_ENV}' (no development default is used)."
                )
            for required in ("REDIS_URL", "ALLOWED_ORIGINS"):
                if required not in self.model_fields_set:
                    raise ValueError(
                        f"{required} must be explicitly configured when "
                        f"APP_ENV='{self.APP_ENV}' (no development default is used)."
                    )

            if not self.ALLOWED_ORIGINS or any(
                origin.strip() == "*" for origin in self.ALLOWED_ORIGINS
            ):
                raise ValueError(
                    "Wildcard or empty ALLOWED_ORIGINS is not permitted when "
                    f"APP_ENV='{self.APP_ENV}'."
                )

            if (
                "sqlite" in self.effective_database_url.lower()
                or (
                    self.DATABASE_URL_DIRECT is not None
                    and "sqlite" in self.DATABASE_URL_DIRECT.lower()
                )
                or self.uses_vercel_sqlite_fallback
            ):
                raise ValueError(
                    f"SQLite is not permitted when APP_ENV='{self.APP_ENV}'. "
                    "Configure a remote PostgreSQL DATABASE_URL."
                )

            if self.DATABASE_URL_DIRECT is not None and _is_pooled_database_url(
                self.DATABASE_URL_DIRECT
            ):
                raise ValueError(
                    "DATABASE_URL_DIRECT must use a direct (non-pooler) PostgreSQL "
                    f"URL when APP_ENV='{self.APP_ENV}'."
                )

            if self.uses_vercel_inmemory_redis_fallback:
                raise ValueError(
                    "In-memory Redis fallback is not permitted when "
                    f"APP_ENV='{self.APP_ENV}'. Configure a remote REDIS_URL."
                )

            if (
                self.APP_EXPECTED_WORKERS > 1 or self.APP_EXPECTED_INSTANCES > 1
            ) and not self.REDIS_PUBSUB_ENABLED:
                raise ValueError(
                    "REDIS_PUBSUB_ENABLED must be true when running multiple "
                    f"workers/instances (workers={self.APP_EXPECTED_WORKERS}, "
                    f"instances={self.APP_EXPECTED_INSTANCES}) in "
                    f"APP_ENV='{self.APP_ENV}'."
                )

            if self.FIRST_SUPERUSER_PASSWORD is not None and (
                _is_placeholder(self.FIRST_SUPERUSER_PASSWORD)
                or len(self.FIRST_SUPERUSER_PASSWORD) < 12
            ):
                raise ValueError(
                    "FIRST_SUPERUSER_PASSWORD must be a non-placeholder value of "
                    f"at least 12 characters when APP_ENV='{self.APP_ENV}'."
                )

            for field_name, pw_value in (
                ("FIRST_USER_PASSWORD", self.FIRST_USER_PASSWORD),
                ("FIRST_USER_1_PASSWORD", self.FIRST_USER_1_PASSWORD),
                ("FIRST_USER_2_PASSWORD", self.FIRST_USER_2_PASSWORD),
            ):
                if pw_value is not None and (
                    _is_placeholder(pw_value) or len(pw_value) < 12
                ):
                    raise ValueError(
                        f"{field_name} must be a non-placeholder value of "
                        f"at least 12 characters when APP_ENV='{self.APP_ENV}'."
                    )

            if self.GEMINI_ENABLED or self.GEMINI_ANALYSIS_ENABLED:
                if (
                    self.GEMINI_API_KEY is None
                    or not self.GEMINI_API_KEY.get_secret_value().strip()
                ):
                    raise ValueError(
                        f"GEMINI_API_KEY is required when GEMINI_ENABLED=true "
                        f"in '{self.APP_ENV}'."
                    )
                api_key_str = self.GEMINI_API_KEY.get_secret_value().strip()
                if _is_placeholder(api_key_str) or len(api_key_str) < 16:
                    raise ValueError(
                        f"GEMINI_API_KEY must be a valid, non-placeholder API key "
                        f"when GEMINI_ENABLED=true in '{self.APP_ENV}'."
                    )

        if self.STORAGE_BACKEND == "s3" and not self.STORAGE_S3_BUCKET:
            raise ValueError(
                "STORAGE_S3_BUCKET is required when STORAGE_BACKEND is set to 's3'."
            )

        if not (60 <= self.STORAGE_PRESIGNED_UPLOAD_EXPIRE_SECONDS <= 3600):
            raise ValueError(
                "STORAGE_PRESIGNED_UPLOAD_EXPIRE_SECONDS must be between 60 and 3600."
            )
        if not (30 <= self.STORAGE_PRESIGNED_DOWNLOAD_EXPIRE_SECONDS <= 3600):
            raise ValueError(
                "STORAGE_PRESIGNED_DOWNLOAD_EXPIRE_SECONDS must be between 30 and 3600."
            )

        if self.JWT_ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be greater than 0.")

        if self.JWT_REFRESH_TOKEN_EXPIRE_DAYS <= 0:
            raise ValueError("JWT_REFRESH_TOKEN_EXPIRE_DAYS must be greater than 0.")

        if self.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS <= 0:
            raise ValueError(
                "MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS must be greater than 0."
            )

        if self.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS <= 0:
            raise ValueError(
                "MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS "
                "must be greater than 0."
            )

        if not (0.0 <= self.MONITORING_CONFIDENCE_THRESHOLD <= 1.0):
            raise ValueError(
                "MONITORING_CONFIDENCE_THRESHOLD must be between 0.0 and 1.0."
            )

        if self.MONITORING_TELEMETRY_THROTTLE_SECONDS <= 0:
            raise ValueError(
                "MONITORING_TELEMETRY_THROTTLE_SECONDS must be greater than 0."
            )

        if self.MONITORING_RETENTION_DAYS <= 0:
            raise ValueError("MONITORING_RETENTION_DAYS must be greater than 0.")

        if self.TEACHER_ALERT_DEDUP_WINDOW_MINUTES <= 0:
            raise ValueError(
                "TEACHER_ALERT_DEDUP_WINDOW_MINUTES must be greater than 0."
            )

        if self.TEACHER_INACTIVITY_THRESHOLD_DAYS <= 0:
            raise ValueError(
                "TEACHER_INACTIVITY_THRESHOLD_DAYS must be greater than 0."
            )

        if self.TEACHER_LEARNING_ACTIVE_HOURS <= 0:
            raise ValueError("TEACHER_LEARNING_ACTIVE_HOURS must be greater than 0.")

        if not (0.0 <= self.TEACHER_STRUGGLE_SCORE_THRESHOLD <= 100.0):
            raise ValueError(
                "TEACHER_STRUGGLE_SCORE_THRESHOLD must be between 0.0 and 100.0."
            )

        if not (0.0 <= self.TEACHER_HIGH_STRUGGLE_SCORE_THRESHOLD <= 100.0):
            raise ValueError(
                "TEACHER_HIGH_STRUGGLE_SCORE_THRESHOLD must be between 0.0 and 100.0."
            )

        if not (0.0 <= self.TEACHER_MASTERY_ADVANCED_THRESHOLD <= 100.0):
            raise ValueError(
                "TEACHER_MASTERY_ADVANCED_THRESHOLD must be between 0.0 and 100.0."
            )

        if not (0.0 <= self.TEACHER_MASTERY_INTERMEDIATE_THRESHOLD <= 100.0):
            raise ValueError(
                "TEACHER_MASTERY_INTERMEDIATE_THRESHOLD must be between 0.0 and 100.0."
            )

        if self.TEACHER_MONITORING_ANOMALY_THRESHOLD <= 0:
            raise ValueError(
                "TEACHER_MONITORING_ANOMALY_THRESHOLD must be greater than 0."
            )

        if self.TEACHER_DEFAULT_PAGE_SIZE <= 0 or self.TEACHER_MAX_PAGE_SIZE <= 0:
            raise ValueError("TEACHER page sizes must be greater than 0.")

        if self.MAX_REQUEST_BODY_SIZE_BYTES <= 0:
            raise ValueError("MAX_REQUEST_BODY_SIZE_BYTES must be greater than 0.")

        if self.SLOW_REQUEST_THRESHOLD_SECONDS <= 0:
            raise ValueError("SLOW_REQUEST_THRESHOLD_SECONDS must be greater than 0.")

        if self.HSTS_MAX_AGE_SECONDS <= 0:
            raise ValueError("HSTS_MAX_AGE_SECONDS must be greater than 0.")

        if (
            self.DATA_RETENTION_STUDENT_DATA_DAYS <= 0
            or self.DATA_RETENTION_ANALYTICS_DAYS <= 0
            or self.DATA_RETENTION_AUDIT_LOGS_DAYS <= 0
        ):
            raise ValueError("Data retention periods must be greater than 0.")

        if self.GEMINI_TIMEOUT_SECONDS <= 0:
            raise ValueError("GEMINI_TIMEOUT_SECONDS must be greater than 0.")

        if self.GEMINI_REQUEST_TIMEOUT is not None and self.GEMINI_REQUEST_TIMEOUT <= 0:
            raise ValueError("GEMINI_REQUEST_TIMEOUT must be greater than 0.")

        if self.GEMINI_MAX_RETRIES < 0:
            raise ValueError("GEMINI_MAX_RETRIES must be greater than or equal to 0.")

        if self.GEMINI_ANALYSIS_INTERVAL <= 0:
            raise ValueError("GEMINI_ANALYSIS_INTERVAL must be greater than 0.")

        if self.GEMINI_MAX_INPUT_SIZE < 1024:
            raise ValueError("GEMINI_MAX_INPUT_SIZE must be at least 1024 bytes.")

        if not self.GEMINI_API_BASE_URL or not self.GEMINI_API_BASE_URL.strip():
            raise ValueError("GEMINI_API_BASE_URL must not be empty.")

        if self.GEMINI_CIRCUIT_BREAKER_THRESHOLD < 1:
            raise ValueError("GEMINI_CIRCUIT_BREAKER_THRESHOLD must be at least 1.")

        if self.GEMINI_CIRCUIT_BREAKER_COOLDOWN_SECONDS <= 0:
            raise ValueError(
                "GEMINI_CIRCUIT_BREAKER_COOLDOWN_SECONDS must be greater than 0."
            )

        if not self.GEMINI_MODEL or not self.GEMINI_MODEL.strip():
            raise ValueError("GEMINI_MODEL must not be empty.")

        if self.MONITORING_INGEST_RATE_LIMIT_PER_MINUTE <= 0:
            raise ValueError(
                "MONITORING_INGEST_RATE_LIMIT_PER_MINUTE must be greater than 0."
            )

        if self.MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS <= 0:
            raise ValueError(
                "MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS must be greater than 0."
            )

        if not (0.0 <= self.MONITORING_LOW_CONFIDENCE_RATIO_THRESHOLD <= 1.0):
            raise ValueError(
                "MONITORING_LOW_CONFIDENCE_RATIO_THRESHOLD must be between 0.0 and 1.0."
            )

        if self.MONITORING_MIN_SIGNALS_FOR_SUFFICIENT_DATA < 1:
            raise ValueError(
                "MONITORING_MIN_SIGNALS_FOR_SUFFICIENT_DATA must be at least 1."
            )

        if not (0.2 <= self.MONITORING_MEDIAPIPE_FPS <= 15.0):
            raise ValueError("MONITORING_MEDIAPIPE_FPS must be between 0.2 and 15.0.")

        if not (5.0 <= self.MONITORING_HEAD_YAW_THRESHOLD_DEGREES <= 75.0):
            raise ValueError(
                "MONITORING_HEAD_YAW_THRESHOLD_DEGREES must be between 5.0 and 75.0."
            )

        if not (5.0 <= self.MONITORING_HEAD_PITCH_THRESHOLD_DEGREES <= 75.0):
            raise ValueError(
                "MONITORING_HEAD_PITCH_THRESHOLD_DEGREES must be between 5.0 and 75.0."
            )

        if self.REDIS_MAX_CONNECTIONS < 1:
            raise ValueError("REDIS_MAX_CONNECTIONS must be at least 1.")
        if self.REDIS_POOL_TIMEOUT <= 0:
            raise ValueError("REDIS_POOL_TIMEOUT must be greater than 0.")
        if self.REDIS_SOCKET_TIMEOUT <= 0 or self.REDIS_SOCKET_CONNECT_TIMEOUT <= 0:
            raise ValueError("Redis socket timeouts must be greater than 0.")
        if self.REDIS_SERVER_MAXCLIENTS < 1:
            raise ValueError("REDIS_SERVER_MAXCLIENTS must be at least 1.")
        if self.REDIS_PUBSUB_RECONNECT_BASE_SECONDS <= 0:
            raise ValueError("REDIS_PUBSUB_RECONNECT_BASE_SECONDS must be > 0.")
        if (
            self.REDIS_PUBSUB_RECONNECT_MAX_SECONDS
            < self.REDIS_PUBSUB_RECONNECT_BASE_SECONDS
        ):
            raise ValueError(
                "REDIS_PUBSUB_RECONNECT_MAX_SECONDS must be >= "
                "REDIS_PUBSUB_RECONNECT_BASE_SECONDS."
            )
        if self.REDIS_PRESENCE_TTL_SECONDS < 10:
            raise ValueError("REDIS_PRESENCE_TTL_SECONDS must be >= 10.")
        if self.MONITORING_CONFIG_CACHE_TTL_SECONDS < 0:
            raise ValueError("MONITORING_CONFIG_CACHE_TTL_SECONDS must be >= 0.")
        if self.APP_EXPECTED_WORKERS < 1 or self.APP_EXPECTED_INSTANCES < 1:
            raise ValueError(
                "APP_EXPECTED_WORKERS and APP_EXPECTED_INSTANCES must be >= 1."
            )
        if self.AUTH_PASSWORD_HASH_CONCURRENCY < 1:
            raise ValueError("AUTH_PASSWORD_HASH_CONCURRENCY must be >= 1.")
        if self.DATABASE_POOL_SIZE < 1 or self.DATABASE_MAX_OVERFLOW < 0:
            raise ValueError(
                "DATABASE_POOL_SIZE must be >= 1 and DATABASE_MAX_OVERFLOW >= 0."
            )
        if self.DATABASE_POOL_TIMEOUT <= 0:
            raise ValueError("DATABASE_POOL_TIMEOUT must be greater than 0.")
        if self.DATABASE_COMMAND_TIMEOUT_SECONDS <= 0:
            raise ValueError("DATABASE_COMMAND_TIMEOUT_SECONDS must be > 0.")
        if self.DATABASE_STATEMENT_TIMEOUT_MS < 0:
            raise ValueError("DATABASE_STATEMENT_TIMEOUT_MS must be >= 0.")
        if self.DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS < 0:
            raise ValueError("DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS must be >= 0.")
        if self.POSTGRES_MAX_CONNECTIONS_BUDGET < 1:
            raise ValueError("POSTGRES_MAX_CONNECTIONS_BUDGET must be at least 1.")

        if self.APP_ENV in ("production", "staging"):
            redis_budget = self.redis_capacity_budget()
            if redis_budget["redis_headroom"] < 0:
                raise ValueError(
                    "Redis connection budget exceeded: "
                    f"{redis_budget['instances']} instances x "
                    f"{redis_budget['workers']} workers x "
                    f"{redis_budget['per_worker_max']} = "
                    f"{redis_budget['app_connections']} > "
                    f"REDIS_SERVER_MAXCLIENTS={redis_budget['server_maxclients']}."
                )

        if (
            self.APP_ENV in ("production", "staging")
            and not self.is_vercel_serverless
            and not self.is_pooled_database_url
            and "sqlite" not in self.async_database_url
        ):
            budget = self.db_capacity_budget()
            if budget["pg_headroom"] < 0:
                raise ValueError(
                    "PostgreSQL connection budget exceeded: "
                    f"{budget['instances']} instances x {budget['workers']} workers x "
                    f"({self.DATABASE_POOL_SIZE} + {self.DATABASE_MAX_OVERFLOW}) "
                    f"+ {budget['reserved_connections']} reserved = "
                    f"{budget['total_pg_budget']} > "
                    f"POSTGRES_MAX_CONNECTIONS_BUDGET="
                    f"{budget['pg_max_connections']}."
                )

        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
