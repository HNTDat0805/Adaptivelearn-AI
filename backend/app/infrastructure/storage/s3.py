"""S3-compatible object storage implementation (AWS S3, MinIO, Cloudflare R2)."""

import asyncio
import io
import time
from collections.abc import AsyncIterator
from typing import Any, BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.app.core.errors import StorageError
from backend.app.core.logging import get_logger
from backend.app.infrastructure.storage.base import StorageService

logger = get_logger(__name__)


class S3StorageService(StorageService):
    """S3-compatible storage implementation with non-blocking threaded execution."""

    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        region_name: str = "us-east-1",
    ) -> None:
        self.bucket = bucket
        self.endpoint_url = endpoint_url
        self.region_name = region_name

        config = Config(
            signature_version="s3v4",
            retries={"max_attempts": 3, "mode": "standard"},
            connect_timeout=5,
            read_timeout=15,
        )

        session = boto3.session.Session()
        self.client: Any = session.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region_name,
            config=config,
        )
        logger.info(
            "Initialized S3StorageService (bucket: '%s', endpoint: '%s', region: '%s')",
            bucket,
            endpoint_url or "aws-default",
            region_name,
        )

    def _sanitize_key(self, path: str) -> str:
        """Sanitize object storage key and block traversal segments."""
        if not path or not path.strip():
            raise StorageError(
                message="Invalid empty storage key provided",
                status_code=400,
            )
        if path.startswith("/") or path.startswith("\\"):
            raise StorageError(
                message="Absolute storage key path is not permitted",
                status_code=400,
            )
        cleaned = path.strip().replace("\\", "/")
        segments = [seg for seg in cleaned.split("/") if seg]
        if not segments or any(seg in (".", "..") for seg in segments):
            raise StorageError(
                message="Path traversal attempt detected in storage key",
                status_code=400,
            )
        return "/".join(segments)

    async def upload(
        self,
        file_data: bytes | BinaryIO,
        destination_path: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload file object to S3 bucket."""
        key = self._sanitize_key(destination_path)

        def _put() -> None:
            if isinstance(file_data, (bytes, bytearray)):
                body: BinaryIO = io.BytesIO(file_data)
            else:
                body = file_data
            self.client.upload_fileobj(
                Fileobj=body,
                Bucket=self.bucket,
                Key=key,
                ExtraArgs={"ContentType": content_type},
            )

        try:
            await asyncio.to_thread(_put)
            logger.info("Uploaded object to S3 key '%s'", key)
            return key
        except (ClientError, BotoCoreError) as exc:
            logger.error("S3 upload failed for key '%s': %s", key, exc)
            raise StorageError(message=f"Failed to upload file to S3: {exc}") from exc

    async def download(self, path: str) -> bytes:
        """Download object content from S3."""
        key = self._sanitize_key(path)

        def _get() -> bytes:
            buf = io.BytesIO()
            self.client.download_fileobj(
                Bucket=self.bucket,
                Key=key,
                Fileobj=buf,
            )
            return buf.getvalue()

        try:
            return await asyncio.to_thread(_get)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey"):
                raise StorageError(
                    message=f"File not found in storage: '{path}'",
                    status_code=404,
                ) from exc
            logger.error("S3 download failed for key '%s': %s", key, exc)
            raise StorageError(
                message=f"Failed to download file from S3: {exc}"
            ) from exc
        except BotoCoreError as exc:
            logger.error("S3 connection error on download '%s': %s", key, exc)
            raise StorageError(message="Storage service connection error") from exc

    async def open_download_stream(
        self, path: str, chunk_size: int = 65536
    ) -> tuple[AsyncIterator[bytes], int | None]:
        """Validate object existence in S3 and return a chunked async stream."""
        key = self._sanitize_key(path)

        try:
            obj: dict[str, Any] = await asyncio.to_thread(
                self.client.get_object,
                Bucket=self.bucket,
                Key=key,
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey"):
                raise StorageError(
                    message=f"File not found in storage: '{key}'",
                    status_code=404,
                ) from exc
            logger.error("S3 stream download failed for key '%s': %s", key, exc)
            raise StorageError(message="Failed to download file from storage") from exc
        except BotoCoreError as exc:
            logger.error("S3 connection error on stream download '%s': %s", key, exc)
            raise StorageError(message="Storage service connection error") from exc

        body = obj["Body"]
        raw_len = obj.get("ContentLength")
        content_length = int(raw_len) if isinstance(raw_len, int) else None

        async def _stream() -> AsyncIterator[bytes]:
            try:
                while True:
                    chunk = await asyncio.to_thread(body.read, chunk_size)
                    if not chunk:
                        break
                    yield chunk
            except (ClientError, BotoCoreError) as exc:
                logger.error("S3 stream interrupted for key '%s': %s", key, exc)
                raise StorageError(message="Failed while streaming file") from exc
            finally:
                close_fn = getattr(body, "close", None)
                if callable(close_fn):
                    await asyncio.to_thread(close_fn)

        return _stream(), content_length

    async def delete(self, path: str) -> bool:
        """Delete object from S3."""
        key = self._sanitize_key(path)

        def _del() -> bool:
            try:
                self.client.head_object(Bucket=self.bucket, Key=key)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                    return False
                raise
            self.client.delete_object(Bucket=self.bucket, Key=key)
            return True

        try:
            return await asyncio.to_thread(_del)
        except (ClientError, BotoCoreError) as exc:
            logger.error("S3 delete failed for key '%s': %s", key, exc)
            raise StorageError(
                message=f"Failed to delete object from S3: {exc}"
            ) from exc

    async def exists(self, path: str) -> bool:
        """Check whether object exists in S3."""
        key = self._sanitize_key(path)

        def _check() -> bool:
            try:
                self.client.head_object(Bucket=self.bucket, Key=key)
                return True
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                    return False
                raise

        try:
            return await asyncio.to_thread(_check)
        except Exception:
            return False

    async def generate_access_url(self, path: str, expires_in: int = 3600) -> str:
        """Generate presigned S3 GET URL."""
        key = self._sanitize_key(path)

        def _gen_url() -> str:
            url = self.client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_in,
            )
            return str(url)

        try:
            return await asyncio.to_thread(_gen_url)
        except (ClientError, BotoCoreError) as exc:
            logger.error("Failed to generate presigned S3 URL for '%s': %s", key, exc)
            raise StorageError(message=f"Failed to generate access URL: {exc}") from exc

    async def health_check(
        self, timeout_seconds: float = 3.0
    ) -> tuple[bool, float, str | None]:
        """Probe S3 bucket accessibility."""
        start_time = time.perf_counter()

        def _head() -> None:
            self.client.head_bucket(Bucket=self.bucket)

        try:
            async with asyncio.timeout(timeout_seconds):
                await asyncio.to_thread(_head)
            latency_ms = (time.perf_counter() - start_time) * 1000
            return True, round(latency_ms, 2), None
        except TimeoutError:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"S3 health probe timed out after {timeout_seconds}s"
            return False, round(latency_ms, 2), msg
        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"S3 health probe failed: {exc}"
            return False, round(latency_ms, 2), msg
