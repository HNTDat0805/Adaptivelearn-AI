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
