"""Vercel Blob persistence layer for serverless SQLite and uploaded files.

When running on Vercel Serverless without an external PostgreSQL database
(`settings.uses_vercel_sqlite_fallback`), `/tmp/adaptivelearn_vercel.db` is
ephemeral per Lambda container. When `BLOB_READ_WRITE_TOKEN` is provisioned on
the Vercel project, this module transparently:
1. Restores `/tmp/adaptivelearn_vercel.db` from Vercel Blob on cold start.
2. Refreshes `/tmp/adaptivelearn_vercel.db` before API requests if a newer
   snapshot was uploaded by another serverless instance.
3. Persists `/tmp/adaptivelearn_vercel.db` to Vercel Blob after mutating HTTP
   requests (`POST`, `PUT`, `PATCH`, `DELETE`).
4. Persists and restores uploaded learning documents (`storage/*`) in Vercel Blob.
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)

_BLOB_API_BASE = "https://blob.vercel-storage.com"
_BLOB_API_VERSION = "7"
_SQLITE_BLOB_PREFIX = "state/adaptivelearn_vercel"
_SQLITE_BLOB_PATHNAME = f"{_SQLITE_BLOB_PREFIX}.db"
_SQLITE_SNAPSHOT_RETENTION = 3
_SQLITE_MAGIC_HEADER = b"SQLite format 3\x00"

_sync_lock = asyncio.Lock()
_last_synced_uploaded_at: str = ""
_last_synced_pathname: str = ""
_last_check_monotonic: float = 0.0


def _get_blob_token() -> str:
    """Return configured Vercel Blob read-write token from environment."""
    return os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()


def _get_sqlite_file_path() -> Path:
    """Return the local `/tmp` SQLite database path used on Vercel."""
    return Path(tempfile.gettempdir()) / "adaptivelearn_vercel.db"


def is_vercel_blob_sync_enabled(settings: Settings | None = None) -> bool:
    """Return True when running on Vercel SQLite fallback with a Blob token."""
    cfg = settings or get_settings()
    return bool(cfg.uses_vercel_sqlite_fallback and _get_blob_token())


def _build_sqlite_snapshot_pathname() -> str:
    """Return a unique immutable pathname so Blob CDN never serves stale writes."""
    ts_ms = int(time.time() * 1000)
    return f"{_SQLITE_BLOB_PREFIX}-{ts_ms}-{uuid.uuid4().hex[:8]}.db"


def _ensure_http_url(url: str) -> str:
    """Validate that an outbound URL uses HTTP or HTTPS scheme."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    return url


def _list_blobs_sync(token: str, prefix: str, limit: int = 100) -> list[dict[str, Any]]:
    """List Vercel Blob entries matching `prefix`."""
    query = urllib.parse.urlencode({"prefix": prefix, "limit": str(limit)})
    url = _ensure_http_url(f"{_BLOB_API_BASE}?{query}")
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "x-api-version": _BLOB_API_VERSION,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:  # nosec B310
            if resp.status != 200:
                return []
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        logger.warning("Vercel Blob metadata check failed for '%s': %s", prefix, exc)
        return []

    blobs = payload.get("blobs")
    if not isinstance(blobs, list):
        return []
    return [item for item in blobs if isinstance(item, dict)]


def _normalize_blob_meta(item: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize raw Vercel Blob listing item into metadata dict."""
    raw_url = str(item.get("url") or "")
    download_url = str(item.get("downloadUrl") or raw_url)
    if not download_url:
        return None
    return {
        "url": raw_url,
        "downloadUrl": download_url,
        "pathname": str(item.get("pathname") or ""),
        "uploadedAt": str(item.get("uploadedAt") or ""),
        "size": int(item.get("size") or 0),
    }


def _fetch_blob_meta_sync(token: str, pathname: str) -> dict[str, Any] | None:
    """Query Vercel Blob list endpoint for an exact pathname match."""
    blobs = _list_blobs_sync(token, pathname, limit=10)
    if not blobs:
        return None

    matched: dict[str, Any] | None = None
    for item in blobs:
        if item.get("pathname") == pathname:
            matched = item
            break
    if matched is None:
        matched = blobs[0]
    return _normalize_blob_meta(matched)


def _sqlite_blob_sort_key(entry: dict[str, Any]) -> tuple[int, str, str]:
    """Order SQLite snapshots strictly newest-first using ms suffix then uploadedAt."""
    pname = entry["pathname"]
    ts_part = 0
    prefix_dash = f"{_SQLITE_BLOB_PREFIX}-"
    if pname.startswith(prefix_dash):
        rest = pname[len(prefix_dash) :]
        first_tok = rest.split("-", 1)[0]
        if first_tok.isdigit():
            ts_part = int(first_tok)
    return (ts_part, entry["uploadedAt"], pname)


def _list_sqlite_snapshot_blobs_sync(token: str) -> list[dict[str, Any]]:
    """List normalized SQLite snapshot blobs sorted newest-first."""
    blobs = _list_blobs_sync(token, _SQLITE_BLOB_PREFIX, limit=100)
    candidates: list[dict[str, Any]] = []
    for item in blobs:
        normalized = _normalize_blob_meta(item)
        if not normalized or normalized["size"] <= 0:
            continue
        pname = normalized["pathname"]
        if pname.startswith(_SQLITE_BLOB_PREFIX) and pname.endswith(".db"):
            candidates.append(normalized)
    candidates.sort(key=_sqlite_blob_sort_key, reverse=True)
    return candidates


def _fetch_latest_sqlite_blob_meta_sync(token: str) -> dict[str, Any] | None:
    """Return metadata for the newest SQLite snapshot blob."""
    candidates = _list_sqlite_snapshot_blobs_sync(token)
    return candidates[0] if candidates else None


def _delete_blob_urls_sync(token: str, urls: list[str]) -> None:
    """Delete superseded SQLite snapshot blobs in Vercel Blob storage."""
    clean_urls = [u for u in urls if u]
    if not clean_urls:
        return
    req = urllib.request.Request(
        _ensure_http_url(f"{_BLOB_API_BASE}/delete"),
        data=json.dumps({"urls": clean_urls}).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "x-api-version": _BLOB_API_VERSION,
            "content-type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:  # nosec B310
            _ = resp.read()
    except Exception as exc:
        logger.debug("Failed pruning old SQLite snapshots: %s", exc)


def _download_blob_bytes_sync(token: str, download_url: str) -> bytes | None:
    """Download raw bytes from a Vercel Blob URL bypassing CDN cache."""
    sep = "&" if "?" in download_url else "?"
    uncached_url = _ensure_http_url(f"{download_url}{sep}ts={int(time.time() * 1000)}")
    req = urllib.request.Request(
        uncached_url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Cache-Control": "no-cache, no-store, max-age=0",
            "Pragma": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:  # nosec B310
            if resp.status != 200:
                return None
            raw_bytes: bytes = resp.read()
            return raw_bytes
    except Exception as exc:
        logger.warning("Vercel Blob download failed from '%s': %s", download_url, exc)
        return None


def _upload_blob_bytes_sync(
    token: str,
    pathname: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> dict[str, Any] | None:
    """Upload or overwrite a blob at `pathname` in Vercel Blob storage."""
    clean_path = pathname.lstrip("/")
    url = _ensure_http_url(f"{_BLOB_API_BASE}/{clean_path}")
    req = urllib.request.Request(
        url,
        data=data,
        method="PUT",
        headers={
            "Authorization": f"Bearer {token}",
            "x-api-version": _BLOB_API_VERSION,
            "x-content-type": content_type,
            "content-type": content_type,
            "x-add-random-suffix": "0",
            "x-allow-overwrite": "1",
            "x-cache-control-max-age": "0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=12.0) as resp:  # nosec B310
            if resp.status not in (200, 201):
                return None
            parsed = json.loads(resp.read().decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="ignore")[:300]
        except Exception:
            pass
        logger.warning(
            "Vercel Blob PUT failed for '%s' (HTTP %s): %s",
            clean_path,
            exc.code,
            err_body,
        )
        return None
    except Exception as exc:
        logger.warning("Vercel Blob PUT error for '%s': %s", clean_path, exc)
        return None


def _serialize_sqlite_file_sync(sqlite_path: Path) -> bytes | None:
    """Safely serialize the local SQLite database file to bytes."""
    if not sqlite_path.is_file():
        return None
    try:
        with sqlite3.connect(str(sqlite_path), timeout=5.0) as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            if hasattr(conn, "serialize"):
                data = conn.serialize()
                if isinstance(data, (bytes, bytearray)) and data.startswith(
                    _SQLITE_MAGIC_HEADER
                ):
                    return bytes(data)
    except Exception as exc:
        logger.debug("sqlite3.serialize fallback to file read: %s", exc)

    try:
        raw = sqlite_path.read_bytes()
        if raw.startswith(_SQLITE_MAGIC_HEADER):
            return raw
    except Exception as exc:
        logger.warning("Failed reading SQLite file '%s': %s", sqlite_path, exc)
    return None


def _write_sqlite_file_atomic_sync(sqlite_path: Path, data: bytes) -> bool:
    """Atomically write SQLite database bytes to `/tmp/adaptivelearn_vercel.db`."""
    if not data.startswith(_SQLITE_MAGIC_HEADER):
        return False
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = sqlite_path.with_suffix(f".db.tmp.{os.getpid()}")
    try:
        tmp_path.write_bytes(data)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{sqlite_path}{suffix}")
            if sidecar.exists():
                sidecar.unlink(missing_ok=True)
        os.replace(tmp_path, sqlite_path)
        return True
    except Exception as exc:
        logger.warning("Atomic SQLite restore failed: %s", exc)
        tmp_path.unlink(missing_ok=True)
        return False


async def restore_sqlite_from_vercel_blob(
    settings: Settings | None = None,
    *,
    force: bool = False,
) -> bool:
    """Restore `/tmp/adaptivelearn_vercel.db` from Vercel Blob if available."""
    global _last_synced_uploaded_at, _last_synced_pathname, _last_check_monotonic

    if not is_vercel_blob_sync_enabled(settings):
        return False

    token = _get_blob_token()
    sqlite_path = _get_sqlite_file_path()

    async with _sync_lock:
        meta = await asyncio.to_thread(_fetch_latest_sqlite_blob_meta_sync, token)
        _last_check_monotonic = time.monotonic()
        if meta is None or meta["size"] <= 0:
            return False

        remote_uploaded_at = meta["uploadedAt"]
        remote_pathname = meta["pathname"]
        if (
            not force
            and remote_pathname
            and remote_pathname == _last_synced_pathname
            and remote_uploaded_at == _last_synced_uploaded_at
            and sqlite_path.is_file()
            and sqlite_path.stat().st_size > 0
        ):
            return False

        data = await asyncio.to_thread(
            _download_blob_bytes_sync, token, meta["downloadUrl"]
        )
        if not data or not data.startswith(_SQLITE_MAGIC_HEADER):
            return False

        ok = await asyncio.to_thread(_write_sqlite_file_atomic_sync, sqlite_path, data)
        if ok:
            _last_synced_uploaded_at = remote_uploaded_at
            _last_synced_pathname = remote_pathname
            logger.info(
                "Restored serverless SQLite DB from Vercel Blob "
                "(%d bytes, pathname=%s, uploadedAt=%s)",
                len(data),
                remote_pathname,
                remote_uploaded_at,
            )
        return ok


async def maybe_refresh_sqlite_from_vercel_blob(
    settings: Settings | None = None,
    *,
    max_age_seconds: float = 0.0,
) -> bool:
    """Pull newer SQLite snapshot from Vercel Blob when check interval has elapsed."""
    if not is_vercel_blob_sync_enabled(settings):
        return False

    if (
        max_age_seconds > 0.0
        and (time.monotonic() - _last_check_monotonic) < max_age_seconds
    ):
        return False

    return await restore_sqlite_from_vercel_blob(settings, force=False)


async def sync_sqlite_to_vercel_blob(settings: Settings | None = None) -> bool:
    """Upload the current `/tmp/adaptivelearn_vercel.db` snapshot to Vercel Blob."""
    global _last_synced_uploaded_at, _last_synced_pathname, _last_check_monotonic

    if not is_vercel_blob_sync_enabled(settings):
        return False

    token = _get_blob_token()
    sqlite_path = _get_sqlite_file_path()

    async with _sync_lock:
        data = await asyncio.to_thread(_serialize_sqlite_file_sync, sqlite_path)
        if not data:
            return False

        snapshot_pathname = _build_sqlite_snapshot_pathname()
        put_res = await asyncio.to_thread(
            _upload_blob_bytes_sync,
            token,
            snapshot_pathname,
            data,
            "application/octet-stream",
        )
        if put_res is None:
            return False

        _last_synced_pathname = str(put_res.get("pathname") or snapshot_pathname)
        if put_res.get("uploadedAt"):
            _last_synced_uploaded_at = str(put_res["uploadedAt"])
        else:
            meta = await asyncio.to_thread(
                _fetch_blob_meta_sync, token, _last_synced_pathname
            )
            if meta and meta.get("uploadedAt"):
                _last_synced_uploaded_at = str(meta["uploadedAt"])
        _last_check_monotonic = time.monotonic()

        # Prune older SQLite snapshots keeping the newest `_SQLITE_SNAPSHOT_RETENTION`.
        sqlite_blobs = await asyncio.to_thread(_list_sqlite_snapshot_blobs_sync, token)
        if len(sqlite_blobs) > _SQLITE_SNAPSHOT_RETENTION:
            stale_urls = [
                b["url"]
                for b in sqlite_blobs[_SQLITE_SNAPSHOT_RETENTION:]
                if b["pathname"] != _last_synced_pathname and b.get("url")
            ]
            if stale_urls:
                await asyncio.to_thread(_delete_blob_urls_sync, token, stale_urls)

        logger.info(
            "Synced serverless SQLite DB to Vercel Blob "
            "(%d bytes, pathname=%s, uploadedAt=%s)",
            len(data),
            _last_synced_pathname,
            _last_synced_uploaded_at,
        )
        return True


async def upload_storage_file_to_vercel_blob(
    canonical_path: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> bool:
    """Mirror an uploaded learning document to Vercel Blob on serverless."""
    token = _get_blob_token()
    if not os.environ.get("VERCEL") or not token:
        return False
    blob_path = f"storage/{canonical_path.lstrip('/')}"
    res = await asyncio.to_thread(
        _upload_blob_bytes_sync, token, blob_path, data, content_type
    )
    return res is not None


async def download_storage_file_from_vercel_blob(
    canonical_path: str,
) -> bytes | None:
    """Restore an uploaded learning document from Vercel Blob if missing in `/tmp`."""
    token = _get_blob_token()
    if not os.environ.get("VERCEL") or not token:
        return None
    blob_path = f"storage/{canonical_path.lstrip('/')}"
    meta = await asyncio.to_thread(_fetch_blob_meta_sync, token, blob_path)
    if meta is None or meta["size"] <= 0:
        return None
    return await asyncio.to_thread(
        _download_blob_bytes_sync, token, meta["downloadUrl"]
    )


class VercelSqliteBlobSyncMiddleware(BaseHTTPMiddleware):
    """Middleware synchronizing serverless SQLite state with Vercel Blob."""

    _MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        settings = getattr(request.app.state, "settings", None) or get_settings()
        path = request.url.path

        if is_vercel_blob_sync_enabled(settings) and path.startswith(
            settings.API_PREFIX
        ):
            await maybe_refresh_sqlite_from_vercel_blob(settings)
            response = await call_next(request)
            if (
                request.method in self._MUTATING_METHODS
                and 200 <= response.status_code < 300
                and not path.endswith("/auth/login")
                and not path.endswith("/auth/refresh")
                and not path.endswith("/auth/logout")
            ):
                await sync_sqlite_to_vercel_blob(settings)
            return response

        return await call_next(request)
