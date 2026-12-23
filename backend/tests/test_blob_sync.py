"""Unit tests for Vercel Blob SQLite snapshot sync consistency."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.app.db import blob_sync


def test_fetch_latest_sqlite_blob_prefers_newest_ms_snapshot() -> None:
    """Multiple snapshots uploaded within 1s are ordered strictly by ms timestamp."""
    raw_blobs = [
        {
            "url": "https://blob.example/legacy.db",
            "downloadUrl": "https://blob.example/legacy.db",
            "pathname": "state/adaptivelearn_vercel.db",
            "uploadedAt": "2026-11-30T08:48:26.000Z",
            "size": 753664,
        },
        {
            "url": "https://blob.example/snap1.db",
            "downloadUrl": "https://blob.example/snap1.db",
            "pathname": "state/adaptivelearn_vercel-1796028505000-aaaaaaaa.db",
            "uploadedAt": "2026-11-30T08:48:26.000Z",
            "size": 753664,
        },
        {
            "url": "https://blob.example/snap2.db",
            "downloadUrl": "https://blob.example/snap2.db",
            "pathname": "state/adaptivelearn_vercel-1796028505900-bbbbbbbb.db",
            "uploadedAt": "2026-11-30T08:48:26.000Z",
            "size": 753664,
        },
    ]

    with patch.object(blob_sync, "_list_blobs_sync", return_value=raw_blobs):
        latest = blob_sync._fetch_latest_sqlite_blob_meta_sync("tok")

    assert latest is not None
    assert latest["pathname"] == "state/adaptivelearn_vercel-1796028505900-bbbbbbbb.db"


@pytest.mark.asyncio
async def test_sync_uploads_unique_snapshot_and_prunes_old_blobs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """sync_sqlite_to_vercel_blob writes immutable snapshot key and prunes old blobs."""
    db_file = tmp_path / "adaptivelearn_vercel.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY)")
        conn.commit()

    monkeypatch.setattr(blob_sync, "_get_sqlite_file_path", lambda: db_file)
    monkeypatch.setattr(blob_sync, "_get_blob_token", lambda: "rw_token")
    monkeypatch.setattr(blob_sync, "is_vercel_blob_sync_enabled", lambda _s=None: True)

    uploaded_pathnames: list[str] = []
    deleted_urls: list[list[str]] = []

    def _fake_upload(
        _tok: str,
        pathname: str,
        data: bytes,
        _ct: str = "application/octet-stream",
    ) -> dict[str, object]:
        assert data.startswith(blob_sync._SQLITE_MAGIC_HEADER)
        uploaded_pathnames.append(pathname)
        return {
            "url": f"https://blob.example/{pathname}",
            "downloadUrl": f"https://blob.example/{pathname}",
            "pathname": pathname,
            "uploadedAt": "2026-11-30T08:50:00.000Z",
            "size": len(data),
        }

    existing_blobs = [
        {
            "url": f"https://blob.example/state/adaptivelearn_vercel-{ts}-abcd1234.db",
            "downloadUrl": f"https://blob.example/state/adaptivelearn_vercel-{ts}-abcd1234.db",
            "pathname": f"state/adaptivelearn_vercel-{ts}-abcd1234.db",
            "uploadedAt": "2026-11-30T08:49:00.000Z",
            "size": 1024,
        }
        for ts in (1000, 2000, 3000, 4000, 5000)
    ]

    with (
        patch.object(blob_sync, "_upload_blob_bytes_sync", side_effect=_fake_upload),
        patch.object(blob_sync, "_list_blobs_sync", return_value=existing_blobs),
        patch.object(
            blob_sync,
            "_delete_blob_urls_sync",
            side_effect=lambda _t, urls: deleted_urls.append(urls),
        ),
    ):
        ok = await blob_sync.sync_sqlite_to_vercel_blob()

    assert ok is True
    assert len(uploaded_pathnames) == 1
    assert uploaded_pathnames[0].startswith("state/adaptivelearn_vercel-")
    assert uploaded_pathnames[0].endswith(".db")
    assert deleted_urls == [
        [
            "https://blob.example/state/adaptivelearn_vercel-2000-abcd1234.db",
            "https://blob.example/state/adaptivelearn_vercel-1000-abcd1234.db",
        ]
    ]


def test_monitoring_ws_refreshes_and_syncs_blob_on_ingest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """monitoring_websocket_stream pulls latest Blob before reads and syncs writes."""
    import uuid
    from collections.abc import AsyncIterator
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.app.api.deps import get_jwt_service
    from backend.app.api.v1.endpoints import monitoring as monitoring_ep
    from backend.app.core.config import Settings, get_settings
    from backend.app.core.security import JWTService
    from backend.app.db.session import get_db_session
    from backend.app.infrastructure.redis import (
        InMemoryRedisClient,
        RedisService,
        get_redis_service,
    )

    settings = Settings(
        APP_ENV="test",
        SECRET_KEY="test-ws-blob-sync-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-ws-blob-sync-jwt-secret-min-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{tmp_path / 'ws_blob.db'}",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
    )
    jwt_svc = JWTService(settings=settings)
    redis_svc = RedisService(client=InMemoryRedisClient())
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    token = jwt_svc.create_access_token(
        subject=user_id, email="student@adaptivelearn.ai", roles=["STUDENT"]
    )

    events_called: list[str] = []

    async def _fake_refresh(_settings: Settings | None = None) -> bool:
        events_called.append("refresh")
        return True

    async def _fake_sync(_settings: Settings | None = None) -> bool:
        events_called.append("sync")
        return True

    class _DummySession:
        def in_transaction(self) -> bool:
            return False

        async def scalar(self, _query: object) -> object:
            return SimpleNamespace(
                id=user_id,
                is_active=True,
                roles=[
                    SimpleNamespace(
                        name="STUDENT",
                        permissions=[SimpleNamespace(name="assessment:submit")],
                    )
                ],
            )

        async def rollback(self) -> None:
            return None

        async def commit(self) -> None:
            return None

        async def close(self) -> None:
            return None

    async def _override_db() -> AsyncIterator[_DummySession]:
        yield _DummySession()

    class _DummyMonitoringService:
        def __init__(self, **_kwargs: object) -> None:
            return None

        @staticmethod
        async def enforce_ingest_rate_limit(**_kwargs: object) -> None:
            return None

        async def validate_ws_handshake(
            self, session_id: uuid.UUID, user_id: uuid.UUID
        ) -> uuid.UUID:
            _ = session_id
            return user_id

        async def ingest_batch(self, **_kwargs: object) -> list[object]:
            events_called.append("ingest")
            return [SimpleNamespace(id=uuid.uuid4())]

    monkeypatch.setattr(
        monitoring_ep, "is_vercel_blob_sync_enabled", lambda _s=None: True
    )
    monkeypatch.setattr(
        monitoring_ep, "maybe_refresh_sqlite_from_vercel_blob", _fake_refresh
    )
    monkeypatch.setattr(monitoring_ep, "sync_sqlite_to_vercel_blob", _fake_sync)
    monkeypatch.setattr(monitoring_ep, "MonitoringService", _DummyMonitoringService)

    test_app = FastAPI()
    test_app.include_router(monitoring_ep.router, prefix="/api/v1/monitoring")
    test_app.dependency_overrides[get_settings] = lambda: settings
    test_app.dependency_overrides[get_jwt_service] = lambda: jwt_svc
    test_app.dependency_overrides[get_redis_service] = lambda: redis_svc
    test_app.dependency_overrides[get_db_session] = _override_db

    with TestClient(test_app) as client:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{session_id}?token={token}"
        ) as ws:
            ws.send_json(
                {
                    "signals": [
                        {
                            "signal_type": "NO_FACE_DETECTED",
                            "signal_value": "no_face_in_frame",
                            "confidence": 0.9,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    ]
                }
            )
            ack = ws.receive_json()
            assert ack["status"] == "acknowledged"
            assert ack["ingested_count"] == 1

    assert events_called == ["refresh", "refresh", "ingest", "sync"]
