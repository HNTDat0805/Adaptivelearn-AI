"""Tests for Phase 12 free-tier fail-fast validation, outages, and redaction."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.exc import InterfaceError, OperationalError

from backend.app.core.config import Settings
from backend.app.core.logging import SensitiveDataFilter
from backend.app.infrastructure import redis as redis_mod
from backend.app.main import create_app

STRONG_SECRET = "f8a7e3c9b1d54a2e8c7b6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _prod_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "APP_ENV": "production",
        "SECRET_KEY": STRONG_SECRET,
        "DATABASE_URL": "postgresql+asyncpg://app:s3cret@db.neon.tech:5432/adaptivelearn",
        "REDIS_URL": "rediss://default:s3cret@redis.cloud:6379/0",
        "ALLOWED_ORIGINS": ["https://learn.example.org"],
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_rejects_sqlite_database_url(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Staging and production must fail fast on SQLite DATABASE_URL."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="SQLite is not permitted"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                DATABASE_URL="sqlite+aiosqlite:///./prod.db",
            ),
        )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_rejects_vercel_sqlite_fallback(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Staging/production on Vercel must never silently fall back to /tmp SQLite."""
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(ValidationError, match="SQLite is not permitted"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/app",
            ),
        )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_rejects_vercel_inmemory_redis_fallback(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Staging/production on Vercel must never silently use in-memory Redis."""
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(ValidationError, match="In-memory Redis fallback"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                REDIS_URL="redis://localhost:6379/0",
            ),
        )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_rejects_multi_worker_without_redis_pubsub(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Multi-worker/multi-instance release requires REDIS_PUBSUB_ENABLED=true."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="REDIS_PUBSUB_ENABLED must be true"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                APP_EXPECTED_WORKERS=2,
                REDIS_PUBSUB_ENABLED=False,
            ),
        )


def test_release_allows_single_worker_without_redis_pubsub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Single-worker free-tier config may disable Pub/Sub to conserve Redis sockets."""
    monkeypatch.delenv("VERCEL", raising=False)
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV="staging",
            WEB_CONCURRENCY=1,
            APP_EXPECTED_INSTANCES=1,
            REDIS_PUBSUB_ENABLED=False,
            DATABASE_POOL_SIZE=5,
            DATABASE_MAX_OVERFLOW=5,
        ),
    )
    assert cfg.APP_EXPECTED_WORKERS == 1
    assert cfg.REDIS_PUBSUB_ENABLED is False


@pytest.mark.parametrize("env", ["staging", "production"])
def test_get_redis_service_never_returns_inmemory_in_release(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """get_redis_service must never silently use _in_memory_test_client in release."""
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(redis_mod, "_redis_client", None)
    cfg = Settings.model_construct(
        APP_ENV=env,
        REDIS_URL="redis://localhost:6379/0",
        REDIS_MAX_CONNECTIONS=10,
        REDIS_POOL_TIMEOUT=5.0,
        REDIS_SOCKET_TIMEOUT=5.0,
        REDIS_SOCKET_CONNECT_TIMEOUT=5.0,
        REDIS_HEALTH_CHECK_INTERVAL=30,
    )
    sentinel_client = object()
    called = False

    def _fake_get_raw(_settings: Settings) -> Any:
        nonlocal called
        called = True
        return sentinel_client

    monkeypatch.setattr(redis_mod, "get_raw_redis_client", _fake_get_raw)
    svc = redis_mod.get_redis_service(cfg)
    assert called is True
    assert svc.client is sentinel_client
    assert svc.client is not redis_mod._in_memory_test_client


@pytest.mark.asyncio
async def test_database_outage_returns_503_without_leaking_dsn(
    test_settings: Settings,
) -> None:
    """OperationalError/InterfaceError map to 503 SERVICE_UNAVAILABLE safely."""
    test_app = create_app(custom_settings=test_settings)
    outage_router = APIRouter(prefix="/test-db-outage")

    @outage_router.get("/operational")
    async def trigger_operational() -> None:
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("connection refused to postgres://secret:pw@db.neon.tech:5432/x"),
        )

    @outage_router.get("/interface")
    async def trigger_interface() -> None:
        raise InterfaceError(
            "SELECT 1",
            {},
            Exception("connection was closed"),
        )

    test_app.include_router(outage_router)
    transport = ASGITransport(app=test_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        for path in ("/test-db-outage/operational", "/test-db-outage/interface"):
            resp = await client.get(path)
            assert resp.status_code == 503
            body = resp.json()
            assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
            assert "secret" not in body["error"]["message"]
            assert "neon.tech" not in body["error"]["message"]


def test_sensitive_data_filter_redacts_query_tokens_bearer_and_s3_signatures() -> None:
    """Verify query params, opaque Bearer tokens, and S3 signatures are redacted."""
    filt = SensitiveDataFilter()

    record_qs = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="WS connect /api/v1/monitoring/ws/1?token=superSecretTok&session=42",
        args=(),
        exc_info=None,
    )
    filt.filter(record_qs)
    assert "superSecretTok" not in record_qs.msg
    assert "token=[REDACTED]&session=42" in record_qs.msg

    record_bearer = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="Header Authorization: Bearer opaque_secret_token_999",
        args=(),
        exc_info=None,
    )
    filt.filter(record_bearer)
    assert "opaque_secret_token_999" not in record_bearer.msg
    assert "[REDACTED]" in record_bearer.msg

    record_s3 = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg=(
            "GET https://bucket.s3.backblazeb2.com/file.pdf"
            "?X-Amz-Credential=KEY123%2F20261219"
            "&X-Amz-Security-Token=SecTokXYZ"
            "&X-Amz-Signature=deadbeefcafebabe1234"
        ),
        args=(),
        exc_info=None,
    )
    filt.filter(record_s3)
    assert "KEY123" not in record_s3.msg
    assert "SecTokXYZ" not in record_s3.msg
    assert "deadbeefcafebabe1234" not in record_s3.msg
    assert "X-Amz-Signature=[REDACTED]" in record_s3.msg
    assert "X-Amz-Credential=[REDACTED]" in record_s3.msg
    assert "X-Amz-Security-Token=[REDACTED]" in record_s3.msg


def test_free_tier_templates_exist_and_have_no_hardcoded_secrets() -> None:
    """Validate render.yaml and free-tier.env.example contain no real secrets."""
    render_yaml = REPO_ROOT / "deploy" / "free-tier" / "render.yaml"
    env_example = REPO_ROOT / "deploy" / "env" / "free-tier.env.example"
    assert render_yaml.is_file()
    assert env_example.is_file()

    render_text = render_yaml.read_text(encoding="utf-8")
    env_text = env_example.read_text(encoding="utf-8")

    # Confirm YAML parses if PyYAML is installed
    try:
        import yaml  # type: ignore[import-untyped]

        parsed = yaml.safe_load(render_text)
        assert isinstance(parsed, dict)
        svc = parsed["services"][0]
        assert svc["plan"] == "free"
        assert svc["runtime"] == "docker"
        assert svc["dockerfilePath"] == "./docker/Dockerfile"
        assert svc["healthCheckPath"] == "/health"
        assert svc["autoDeploy"] is False
    except ImportError:
        assert "plan: free" in render_text
        assert "dockerfilePath: ./docker/Dockerfile" in render_text

    secret_patterns = [
        r"postgres(ql)?://(?!<user>:<password>)[^/\s:]+:[^@\s<]+@",
        r"rediss?://(?!default:<password>)[^/\s:]+:[^@\s<]+@",
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
    ]
    for pattern in secret_patterns:
        assert not re.search(pattern, render_text)
        assert not re.search(pattern, env_text)


def test_migration_database_url_prefers_direct_over_pooled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Alembic migration helper prefers DATABASE_URL_DIRECT when configured."""
    monkeypatch.delenv("VERCEL", raising=False)
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV="staging",
            DATABASE_URL=(
                "postgresql://u:p@ep-abc-pooler.ap-southeast-1.aws.neon.tech/"
                "neondb?sslmode=require"
            ),
            DATABASE_URL_DIRECT=(
                "postgresql://u:p@ep-abc.ap-southeast-1.aws.neon.tech/"
                "neondb?sslmode=require"
            ),
        ),
    )
    mig_url, mig_args = cfg.migration_database_url_and_connect_args()
    assert "-pooler" not in mig_url
    assert mig_url.startswith(
        "postgresql+asyncpg://u:p@ep-abc.ap-southeast-1.aws.neon.tech/"
    )
    assert mig_args == {"ssl": "require"}
    assert "statement_cache_size" not in mig_args

    cfg_fallback = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV="staging",
            DATABASE_URL=(
                "postgresql://u:p@ep-abc-pooler.ap-southeast-1.aws.neon.tech/"
                "neondb?sslmode=require"
            ),
        ),
    )
    fb_url, fb_args = cfg_fallback.migration_database_url_and_connect_args()
    assert "-pooler" in fb_url
    assert fb_args["statement_cache_size"] == 0


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_rejects_sqlite_in_direct_database_url(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Staging/production must reject SQLite in DATABASE_URL_DIRECT."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="SQLite is not permitted"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                DATABASE_URL_DIRECT="sqlite+aiosqlite:///./direct.db",
            ),
        )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_release_enforces_redis_connection_budget(
    monkeypatch: pytest.MonkeyPatch, env: str
) -> None:
    """Staging/production must fail fast when Redis pool exceeds maxclients."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="Redis connection budget exceeded"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                WEB_CONCURRENCY=1,
                APP_EXPECTED_INSTANCES=1,
                REDIS_MAX_CONNECTIONS=40,
                REDIS_SERVER_MAXCLIENTS=30,
                REDIS_PUBSUB_ENABLED=False,
            ),
        )

    ok_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV=env,
            WEB_CONCURRENCY=1,
            APP_EXPECTED_INSTANCES=1,
            REDIS_MAX_CONNECTIONS=10,
            REDIS_SERVER_MAXCLIENTS=30,
            REDIS_PUBSUB_ENABLED=False,
        ),
    )
    assert ok_cfg.redis_capacity_budget()["redis_headroom"] == 20


def test_get_redis_pool_supports_tls_url_without_logging_secret(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """get_redis_pool accepts rediss:// TLS URLs and sanitizes credentials in logs."""
    monkeypatch.setattr(redis_mod, "_redis_pool", None)
    monkeypatch.setattr(redis_mod, "_redis_client", None)
    captured_url: dict[str, str] = {}

    class _FakePool:
        max_connections = 10

    def _fake_from_url(url: str, **_kwargs: Any) -> _FakePool:
        captured_url["url"] = url
        return _FakePool()

    monkeypatch.setattr(redis_mod.BlockingConnectionPool, "from_url", _fake_from_url)
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV="staging",
            WEB_CONCURRENCY=1,
            APP_EXPECTED_INSTANCES=1,
            REDIS_URL="rediss://default:TopSecretRedisPass@redis.cloud:12345/0",
            REDIS_MAX_CONNECTIONS=10,
            REDIS_SERVER_MAXCLIENTS=30,
            REDIS_PUBSUB_ENABLED=False,
        ),
    )
    with caplog.at_level(logging.INFO):
        redis_mod.get_redis_pool(cfg)
    assert captured_url["url"].startswith("rediss://")
    assert "TopSecretRedisPass" not in caplog.text
    monkeypatch.setattr(redis_mod, "_redis_pool", None)
    monkeypatch.setattr(redis_mod, "_redis_client", None)


@pytest.mark.asyncio
async def test_s3_storage_errors_do_not_leak_internal_details() -> None:
    """S3StorageService client-facing StorageError messages stay sanitized."""
    from unittest.mock import MagicMock, patch

    from botocore.exceptions import ClientError

    from backend.app.core.errors import StorageError
    from backend.app.infrastructure.storage.s3 import S3StorageService

    err = ClientError(
        {
            "Error": {
                "Code": "AccessDenied",
                "Message": "SecretBucketName internal-host.backblazeb2.com denied",
            }
        },
        "Op",
    )
    with patch("boto3.session.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client
        mock_session_cls.return_value = mock_session

        svc = S3StorageService(
            bucket="SecretBucketName",
            endpoint_url="https://s3.us-west-004.backblazeb2.com",
            access_key="key",
            secret_key="secret",
            region_name="us-west-004",
        )
        mock_client.upload_fileobj.side_effect = err
        mock_client.download_fileobj.side_effect = err
        mock_client.head_object.side_effect = err
        mock_client.generate_presigned_url.side_effect = err

        for coro in (
            svc.upload(b"abc", "courses/a.pdf"),
            svc.download("courses/a.pdf"),
            svc.delete("courses/a.pdf"),
            svc.generate_access_url("courses/a.pdf"),
        ):
            with pytest.raises(StorageError) as exc_info:
                await coro
            assert "SecretBucketName" not in exc_info.value.message
            assert "backblazeb2" not in exc_info.value.message


def test_backup_and_restore_scripts_reject_unsafe_inputs() -> None:
    """Verify backup/restore scripts reject pooled/invalid URLs and hide secrets."""
    import os
    import shutil
    import subprocess

    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash not available on PATH")

    backup_script = str(REPO_ROOT / "deploy" / "free-tier" / "backup_managed_pg.sh")
    restore_script = str(REPO_ROOT / "deploy" / "free-tier" / "restore_managed_pg.sh")

    for bad_url in (
        "postgresql://user:SuperSecretPw@ep-x-pooler.aws.neon.tech/db?sslmode=require",
        "postgresql://user:SuperSecretPw@aws-0.pooler.supabase.com:6543/postgres",
        "mysql://user:SuperSecretPw@host/db",
    ):
        env = dict(os.environ)
        env["BACKUP_DATABASE_URL"] = bad_url
        env["BACKUP_ENCRYPTION_PASSPHRASE"] = "SuperSecretPassphrase!"
        res = subprocess.run(
            [bash, backup_script],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert res.returncode != 0
        combined = res.stdout + res.stderr
        assert "SuperSecretPw" not in combined
        assert "SuperSecretPassphrase" not in combined

    env_missing = dict(os.environ)
    env_missing["BACKUP_DATABASE_URL"] = (
        "postgresql://user:SuperSecretPw@ep-x.aws.neon.tech/db?sslmode=require"
    )
    env_missing.pop("BACKUP_ENCRYPTION_PASSPHRASE", None)
    res_missing = subprocess.run(
        [bash, backup_script],
        capture_output=True,
        text=True,
        env=env_missing,
        check=False,
    )
    assert res_missing.returncode != 0
    assert "SuperSecretPw" not in (res_missing.stdout + res_missing.stderr)

    # Restore script rejects missing file without leaking passphrase
    env_restore = dict(os.environ)
    env_restore["BACKUP_ENCRYPTION_PASSPHRASE"] = "SuperSecretPassphrase!"
    res_restore = subprocess.run(
        [bash, restore_script, "nonexistent_file.dump.enc", "--verify-only"],
        capture_output=True,
        text=True,
        env=env_restore,
        check=False,
    )
    assert res_restore.returncode != 0
    assert "SuperSecretPassphrase" not in (res_restore.stdout + res_restore.stderr)


@pytest.mark.parametrize("env", ["staging", "production"])
@pytest.mark.parametrize("bad_origins", [["*"], []])
def test_release_rejects_wildcard_or_empty_allowed_origins(
    monkeypatch: pytest.MonkeyPatch, env: str, bad_origins: list[str]
) -> None:
    """Staging/production must reject wildcard or empty ALLOWED_ORIGINS."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="Wildcard or empty ALLOWED_ORIGINS"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                ALLOWED_ORIGINS=bad_origins,
            ),
        )


def test_benchmark_harness_metadata_and_duplicate_accounting() -> None:
    """Benchmark helpers produce valid 4-axis metadata and separate missing vs dup."""
    from datetime import UTC, datetime

    from backend.app.models.monitoring import SignalType
    from backend.app.schemas.monitoring import ObservationSignalCreate
    from backend.app.services.monitoring.detectors import (
        validate_camera_metadata_consistency,
    )
    from scripts.benchmark_monitoring_load import (
        _build_benchmark_signal_metadata,
        _count_expected_event_anomalies,
    )

    now = datetime.now(UTC)
    for sig_type in (
        SignalType.FACE_ABSENT.value,
        SignalType.FACE_PRESENT.value,
        SignalType.LOW_VISIBILITY.value,
        SignalType.CAMERA_OCCLUDED.value,
    ):
        meta = _build_benchmark_signal_metadata(sig_type)
        sig = ObservationSignalCreate(
            signal_type=sig_type,
            confidence=0.9,
            timestamp=now,
            captured_at=now,
            signal_metadata=meta,
        )
        ok, reason, _status = validate_camera_metadata_consistency(sig)
        assert ok is True, f"{sig_type} rejected by detector: {reason}"

    assert _count_expected_event_anomalies([], "PROLONGED_ABSENCE_SIGNAL") == (0, 1)
    assert _count_expected_event_anomalies(
        [{"type": "PROLONGED_ABSENCE_SIGNAL"}], "PROLONGED_ABSENCE_SIGNAL"
    ) == (0, 0)
    assert _count_expected_event_anomalies(
        [
            {"type": "PROLONGED_ABSENCE_SIGNAL"},
            {"type": "PROLONGED_ABSENCE_SIGNAL"},
            {"type": "PROLONGED_ABSENCE_SIGNAL"},
        ],
        "PROLONGED_ABSENCE_SIGNAL",
    ) == (2, 0)


def test_render_blueprint_matches_settings_contract() -> None:
    """Validate render.yaml env defaults align with Settings and security rules."""
    import yaml  # type: ignore[import-untyped]

    render_yaml = REPO_ROOT / "deploy" / "free-tier" / "render.yaml"
    parsed = yaml.safe_load(render_yaml.read_text(encoding="utf-8"))
    svc = parsed["services"][0]
    env_map = {item["key"]: item for item in svc["envVars"]}

    assert svc["runtime"] == "docker"
    assert svc["dockerfilePath"] == "./docker/Dockerfile"
    assert svc["dockerContext"] == "."
    assert svc["plan"] == "free"
    assert svc["healthCheckPath"] == "/health"
    assert svc["autoDeploy"] is False
    assert env_map["PORT"]["value"] == "8000"
    assert env_map["WEB_CONCURRENCY"]["value"] == "1"
    assert env_map["APP_EXPECTED_WORKERS"]["value"] == "1"
    assert env_map["APP_EXPECTED_INSTANCES"]["value"] == "1"
    assert env_map["REDIS_PUBSUB_ENABLED"]["value"] == "false"
    assert env_map["GEMINI_ENABLED"]["value"] == "false"
    assert env_map["GEMINI_ANALYSIS_ENABLED"]["value"] == "false"
    assert env_map["MONITORING_AUTO_ANALYZE_ON_ANOMALY"]["value"] == "false"

    for secret_key in (
        "SECRET_KEY",
        "JWT_SECRET_KEY",
        "DATABASE_URL",
        "DATABASE_URL_DIRECT",
        "REDIS_URL",
        "ALLOWED_ORIGINS",
        "STORAGE_S3_BUCKET",
        "STORAGE_S3_ENDPOINT_URL",
        "STORAGE_S3_PUBLIC_ENDPOINT_URL",
        "STORAGE_S3_ACCESS_KEY",
        "STORAGE_S3_SECRET_KEY",
        "STORAGE_S3_REGION",
        "FIRST_SUPERUSER",
        "FIRST_SUPERUSER_PASSWORD",
    ):
        assert env_map[secret_key].get("sync") is False

    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(
            APP_ENV="staging",
            WEB_CONCURRENCY=1,
            APP_EXPECTED_WORKERS=1,
            APP_EXPECTED_INSTANCES=1,
            REDIS_PUBSUB_ENABLED=False,
            WEBRTC_ICE_SERVERS=env_map["WEBRTC_ICE_SERVERS"]["value"],
        ),
    )
    ice = cfg.webrtc_ice_servers_parsed
    assert len(ice) == 1
    assert ice[0]["urls"] == "stun:stun.l.google.com:19302"


@pytest.mark.parametrize("env", ["staging", "production"])
@pytest.mark.parametrize(
    "pooled_url",
    [
        "postgresql://u:p@ep-abc-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require",
        "postgresql://u:p@aws-0.pooler.supabase.com:6543/postgres",
        "postgresql://u:p@db.internal:5432/app?pgbouncer=true",
    ],
)
def test_release_rejects_pooled_database_url_direct(
    monkeypatch: pytest.MonkeyPatch, env: str, pooled_url: str
) -> None:
    """Staging/production must reject pooled URLs in DATABASE_URL_DIRECT."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="DATABASE_URL_DIRECT must use a direct"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(
                APP_ENV=env,
                DATABASE_URL_DIRECT=pooled_url,
            ),
        )


def test_benchmark_harness_catches_stale_and_missing_metadata_regressions() -> None:
    """Verify detectors reject legacy broken harness payloads and accept fixed ones."""
    from datetime import UTC, datetime, timedelta

    from backend.app.models.monitoring import SignalType
    from backend.app.schemas.monitoring import ObservationSignalCreate
    from backend.app.services.monitoring.detectors import evaluate_signal_eligibility
    from scripts.benchmark_monitoring_load import _build_benchmark_signal_metadata

    now = datetime.now(UTC)
    cfg = Settings(_env_file=None, APP_ENV="test")  # type: ignore[call-arg]

    stale_sig = ObservationSignalCreate(
        signal_type=SignalType.FACE_ABSENT.value,
        confidence=0.9,
        timestamp=now - timedelta(seconds=120),
        captured_at=now - timedelta(seconds=120),
        signal_metadata=_build_benchmark_signal_metadata(SignalType.FACE_ABSENT.value),
    )
    stale_res = evaluate_signal_eligibility(stale_sig, settings=cfg, received_at=now)
    assert stale_res["persistence_eligible"] is False
    assert stale_res["persistence_exclusion_reason"] == "stale_timestamp"

    missing_meta_sig = ObservationSignalCreate(
        signal_type=SignalType.FACE_ABSENT.value,
        confidence=0.9,
        timestamp=now - timedelta(seconds=10),
        captured_at=now - timedelta(seconds=10),
        signal_metadata={},
    )
    missing_res = evaluate_signal_eligibility(
        missing_meta_sig, settings=cfg, received_at=now
    )
    assert missing_res["persistence_eligible"] is False
    assert missing_res["persistence_exclusion_reason"] == "legacy_insufficient_metadata"

    fixed_sig = ObservationSignalCreate(
        signal_type=SignalType.FACE_ABSENT.value,
        confidence=0.9,
        timestamp=now - timedelta(seconds=10),
        captured_at=now - timedelta(seconds=10),
        signal_metadata=_build_benchmark_signal_metadata(SignalType.FACE_ABSENT.value),
    )
    fixed_res = evaluate_signal_eligibility(fixed_sig, settings=cfg, received_at=now)
    assert fixed_res["persistence_eligible"] is True
    assert fixed_res["persistence_exclusion_reason"] is None


@pytest.mark.asyncio
async def test_acquire_ingestion_locks_batches_pg_advisory_locks() -> None:
    """PostgreSQL advisory locks execute in one sorted unnest query per packet."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock

    from backend.app.repositories.monitoring_repository import MonitoringRepository

    session = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"
    session.execute = AsyncMock()
    repo = MonitoringRepository(session)

    mon_sid = uuid.uuid4()
    cid_b = uuid.UUID("00000000-0000-0000-0000-000000000002")
    cid_a = uuid.UUID("00000000-0000-0000-0000-000000000001")
    student_id = uuid.UUID("00000000-0000-0000-0000-000000000099")
    keys = [
        (cid_b, student_id, "tab_switch"),
        (cid_a, student_id, "multi_face"),
        (cid_a, student_id, "absence"),
        (cid_a, student_id, "absence"),  # duplicate must be deduplicated
    ]

    await repo.acquire_ingestion_locks(session_id=mon_sid, coalescing_keys=keys)

    assert session.execute.await_count == 2
    first_stmt, first_params = session.execute.await_args_list[0].args
    assert "FOR UPDATE" in str(first_stmt)
    assert first_params == {"sid": mon_sid}

    second_stmt, second_params = session.execute.await_args_list[1].args
    sql_text = str(second_stmt)
    assert "pg_advisory_xact_lock(hashtext(k))" in sql_text
    assert "unnest(" in sql_text
    assert "WITH ORDINALITY" in sql_text
    assert "ORDER BY ord" in sql_text
    assert second_params == {
        "lock_keys": [
            f"alert:{cid_a}:{student_id}:absence",
            f"alert:{cid_a}:{student_id}:multi_face",
            f"alert:{cid_b}:{student_id}:tab_switch",
        ]
    }


def test_get_storage_service_reuses_default_settings_singleton() -> None:
    """Passing get_settings() (as FastAPI Depends does) must reuse the singleton."""
    from backend.app.core.config import get_settings
    from backend.app.infrastructure.storage import (
        get_storage_service,
        reset_storage_service,
    )

    reset_storage_service()
    try:
        default_cfg = get_settings()
        svc_a = get_storage_service()
        svc_b = get_storage_service(settings=default_cfg)
        assert svc_a is svc_b

        custom_cfg = Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_ENV="test",
            STORAGE_BACKEND="local",
            STORAGE_LOCAL_ROOT="./custom_test_storage",
        )
        svc_custom = get_storage_service(settings=custom_cfg)
        assert svc_custom is not svc_a
        assert get_storage_service(settings=default_cfg) is svc_a
    finally:
        reset_storage_service()
