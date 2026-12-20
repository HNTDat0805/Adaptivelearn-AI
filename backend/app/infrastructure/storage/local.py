"""Local filesystem StorageService with directory containment guarantees."""

import asyncio
import os
import tempfile
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import BinaryIO

from backend.app.core.errors import StorageError
from backend.app.core.logging import get_logger
from backend.app.infrastructure.storage.base import (
    StorageService,
    StoredObjectMetadata,
)

logger = get_logger(__name__)


class LocalStorageService(StorageService):
    """Local disk object storage with directory containment guarantees."""

    def __init__(self, root_dir: str | Path = "./storage_data") -> None:
        raw_str = str(root_dir).strip()
        if os.environ.get("VERCEL") and raw_str in ("./storage_data", "storage_data"):
            target_dir = Path(tempfile.gettempdir()) / "adaptivelearn_storage_data"
        else:
            target_dir = Path(root_dir)
        try:
            self.root_dir = target_dir.resolve()
            self.root_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            fallback_dir = Path(tempfile.gettempdir()) / "adaptivelearn_storage_data"
            fallback_dir.mkdir(parents=True, exist_ok=True)
            self.root_dir = fallback_dir.resolve()
        logger.info("Initialized LocalStorageService with root '%s'", self.root_dir)

    def _resolve_safe_path(self, path: str) -> tuple[Path, str]:
        """Resolve target path safely, preventing directory traversal."""
        if not path or not path.strip():
            raise StorageError(
                message="Invalid empty storage path provided",
                status_code=400,
            )

        # Disallow absolute paths attempting to access system root
        if path.startswith("/") or path.startswith("\\") or Path(path).is_absolute():
            logger.warning("Absolute path attempt detected: '%s'", path)
            raise StorageError(
                message=f"Absolute path access denied for path: '{path}'",
                status_code=400,
            )

        # Normalize and remove potential backslashes
        sanitized = os.path.normpath(path).replace("\\", "/")

        if sanitized.startswith("../") or sanitized == "..":
            logger.warning("Path traversal attempt detected: '%s'", path)
            raise StorageError(
                message=f"Path traversal access denied for path: '{path}'",
                status_code=400,
            )

        target = (self.root_dir / sanitized).resolve()

        # Enforce that the target remains strictly within the storage root
        try:
            target.relative_to(self.root_dir)
        except ValueError as err:
            logger.warning("Path traversal attempt detected: '%s'", path)
            raise StorageError(
                message=f"Path traversal access denied for path: '{path}'",
                status_code=400,
            ) from err

        return target, sanitized

    async def upload(
        self,
        file_data: bytes | BinaryIO,
        destination_path: str,
        content_type: str = "application/octet-stream",  # noqa: ARG002
    ) -> str:
        """Save file bytes to local filesystem."""
        target, canonical_path = self._resolve_safe_path(destination_path)

        def _write() -> bytes:
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(file_data, (bytes, bytearray)):
                data = bytes(file_data)
            else:
                data = file_data.read()
            target.write_bytes(data)
            return data

        try:
            written_bytes = await asyncio.to_thread(_write)
            if os.environ.get("VERCEL") and os.environ.get("BLOB_READ_WRITE_TOKEN"):
                from backend.app.db.blob_sync import upload_storage_file_to_vercel_blob

                await upload_storage_file_to_vercel_blob(
                    canonical_path, written_bytes, content_type
                )
            logger.info("Stored file locally at '%s'", canonical_path)
            return canonical_path
        except Exception as exc:
            logger.error(
                "Failed to write local storage file '%s': %s", canonical_path, exc
            )
            raise StorageError(
                message=f"Failed to store file '{canonical_path}'"
            ) from exc

    async def _ensure_restored_from_vercel_blob(
        self, target: Path, canonical_path: str
    ) -> None:
        """Restore file from Vercel Blob if missing in `/tmp` on serverless."""
        if target.is_file():
            return
        if not (os.environ.get("VERCEL") and os.environ.get("BLOB_READ_WRITE_TOKEN")):
            return
        from backend.app.db.blob_sync import download_storage_file_from_vercel_blob

        blob_bytes = await download_storage_file_from_vercel_blob(canonical_path)
        if blob_bytes is not None:

            def _restore() -> None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob_bytes)

            await asyncio.to_thread(_restore)

    async def download(self, path: str) -> bytes:
        """Read and return local file content."""
        target, canonical_path = self._resolve_safe_path(path)
        await self._ensure_restored_from_vercel_blob(target, canonical_path)

        def _read() -> bytes:
            if not target.is_file():
                raise FileNotFoundError(f"File not found: '{canonical_path}'")
            return target.read_bytes()

        try:
            return await asyncio.to_thread(_read)
        except FileNotFoundError as err:
            raise StorageError(
                message=f"File not found in storage: '{canonical_path}'",
                status_code=404,
            ) from err
        except StorageError:
            raise
        except Exception as exc:
            logger.error(
                "Failed to read local storage file '%s': %s", canonical_path, exc
            )
            raise StorageError(
                message=f"Failed to read file '{canonical_path}'"
            ) from exc

    async def open_download_stream(
        self, path: str, chunk_size: int = 65536
    ) -> tuple[AsyncIterator[bytes], int | None]:
        """Validate local file existence and return a safe chunked async stream."""
        target, canonical_path = self._resolve_safe_path(path)
        await self._ensure_restored_from_vercel_blob(target, canonical_path)

        def _stat_file() -> int:
            if not target.is_file():
                raise FileNotFoundError(f"File not found: '{canonical_path}'")
            return target.stat().st_size

        try:
            file_size = await asyncio.to_thread(_stat_file)
        except FileNotFoundError as err:
            raise StorageError(
                message=f"File not found in storage: '{canonical_path}'",
                status_code=404,
            ) from err
        except StorageError:
            raise
        except Exception as exc:
            logger.error(
                "Failed to stat local storage file '%s': %s", canonical_path, exc
            )
            raise StorageError(
                message=f"Failed to read file '{canonical_path}'"
            ) from exc

        async def _stream() -> AsyncIterator[bytes]:
            handle = await asyncio.to_thread(target.open, "rb")
            try:
                while True:
                    chunk = await asyncio.to_thread(handle.read, chunk_size)
                    if not chunk:
                        break
                    yield chunk
            except Exception as exc:
                logger.error(
                    "Failed while streaming local storage file '%s': %s",
                    canonical_path,
                    exc,
                )
                raise StorageError(
                    message=f"Failed to read file '{canonical_path}'"
                ) from exc
            finally:
                await asyncio.to_thread(handle.close)

        return _stream(), file_size

    async def delete(self, path: str) -> bool:
        """Delete local file if it exists."""
        target, _ = self._resolve_safe_path(path)

        def _remove() -> bool:
            if target.is_file():
                target.unlink()
                return True
            return False

        try:
            return await asyncio.to_thread(_remove)
        except StorageError:
            raise
        except Exception as exc:
            logger.error("Failed to delete local storage file '%s': %s", path, exc)
            raise StorageError(message="Failed to delete file from storage") from exc

    async def exists(self, path: str) -> bool:
        """Check whether local file exists."""
        try:
            target, _ = self._resolve_safe_path(path)
            return await asyncio.to_thread(target.is_file)
        except StorageError:
            return False

    async def head_object(self, path: str) -> StoredObjectMetadata:
        """Return verified metadata for a local file or raise 404 StorageError."""
        target, canonical_path = self._resolve_safe_path(path)

        def _stat() -> int:
            if not target.is_file():
                raise FileNotFoundError(f"File not found: '{canonical_path}'")
            return target.stat().st_size

        try:
            size_bytes = await asyncio.to_thread(_stat)
            return StoredObjectMetadata(size_bytes=size_bytes)
        except FileNotFoundError as err:
            raise StorageError(
                message=f"File not found in storage: '{canonical_path}'",
                status_code=404,
            ) from err
        except StorageError:
            raise
        except Exception as exc:
            logger.error(
                "Failed to stat local storage file '%s': %s", canonical_path, exc
            )
            raise StorageError(
                message=f"Failed to inspect file '{canonical_path}'"
            ) from exc

    async def generate_access_url(
        self,
        path: str,
        expires_in: int = 3600,  # noqa: ARG002
        *,
        filename: str | None = None,  # noqa: ARG002
        content_type: str | None = None,  # noqa: ARG002
    ) -> str:
        """Return canonical URL path for accessing locally stored resource."""
        _, canonical_path = self._resolve_safe_path(path)
        return f"/storage/{canonical_path}"

    async def health_check(
        self, timeout_seconds: float = 3.0
    ) -> tuple[bool, float, str | None]:
        """Verify storage root directory is accessible and writable."""
        start_time = time.perf_counter()

        def _check_disk() -> None:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            probe_file = self.root_dir / ".storage_health_probe"
            probe_file.write_text("health_check_ok")
            probe_file.unlink(missing_ok=True)

        try:
            async with asyncio.timeout(timeout_seconds):
                await asyncio.to_thread(_check_disk)
            latency_ms = (time.perf_counter() - start_time) * 1000
            return True, round(latency_ms, 2), None
        except TimeoutError:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"Local storage health probe timed out after {timeout_seconds}s"
            return False, round(latency_ms, 2), msg
        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"Local storage health probe failed: {exc}"
            return False, round(latency_ms, 2), msg
