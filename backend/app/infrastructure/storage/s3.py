"""S3-compatible object storage implementation (Backblaze B2, AWS S3, MinIO, R2)."""

import asyncio
import inspect
import io
import re
import time
from collections.abc import AsyncIterator
from typing import Any, BinaryIO
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.app.core.errors import StorageError
from backend.app.core.logging import get_logger
from backend.app.infrastructure.storage.base import (
    PresignedUploadTarget,
    StorageService,
    StoredObjectMetadata,
)

logger = get_logger(__name__)


def _build_safe_content_disposition(filename: str) -> str:
    """Build an RFC 5987 attachment Content-Disposition header without injection."""
    clean = re.sub(r"[\r\n\"]", "_", filename).strip() or "document"
    ascii_fallback = re.sub(r"[^A-Za-z0-9._-]", "_", clean).strip("._") or "document"
    utf8_encoded = quote(clean, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_encoded}"


def _build_s3_config(addressing_style: str) -> Config:
    """Build botocore Config compatible with Backblaze B2, R2, MinIO, and AWS S3."""
    config_kwargs: dict[str, Any] = {
        "signature_version": "s3v4",
        "retries": {"max_attempts": 3, "mode": "standard"},
        "connect_timeout": 5,
        "read_timeout": 15,
        "s3": {"addressing_style": addressing_style},
    }
    # Newer botocore versions add CRC32 checksum headers by default to presigned
    # PUT URLs, which breaks browser uploads to S3-compatible providers like B2.
    config_sig = inspect.signature(Config.__init__)
    if "request_checksum_calculation" in config_sig.parameters:
        config_kwargs["request_checksum_calculation"] = "when_required"
    if "response_checksum_validation" in config_sig.parameters:
        config_kwargs["response_checksum_validation"] = "when_required"
    return Config(**config_kwargs)


class S3StorageService(StorageService):
    """S3-compatible storage implementation with non-blocking threaded execution."""

    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        region_name: str = "us-east-1",
        *,
        public_endpoint_url: str | None = None,
        addressing_style: str = "auto",
    ) -> None:
        self.bucket = bucket
        self.endpoint_url = endpoint_url
        self.public_endpoint_url = public_endpoint_url
        self.region_name = region_name
        self.addressing_style = addressing_style

        config = _build_s3_config(addressing_style)
        session = boto3.session.Session()
        self.client: Any = session.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region_name,
            config=config,
        )
        if public_endpoint_url and public_endpoint_url.rstrip("/") != (
            (endpoint_url or "").rstrip("/")
        ):
            self.presign_client: Any = session.client(
                "s3",
                endpoint_url=public_endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=region_name,
                config=config,
            )
        else:
            self.presign_client = self.client

        logger.info(
            "Initialized S3StorageService "
            "(bucket: '%s', endpoint: '%s', public_endpoint: '%s', region: '%s')",
            bucket,
            endpoint_url or "aws-default",
            public_endpoint_url or endpoint_url or "aws-default",
            region_name,
        )

    @property
    def supports_presigned_urls(self) -> bool:
        """S3-compatible providers support direct presigned PUT/GET URLs."""
        return True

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
            raise StorageError(message="Failed to upload file to storage") from exc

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
            raise StorageError(message="Failed to download file from storage") from exc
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
            raise StorageError(message="Failed to delete object from storage") from exc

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

    async def head_object(self, path: str) -> StoredObjectMetadata:
        """Verify object exists in S3 via HEAD and return authoritative metadata."""
        key = self._sanitize_key(path)

        def _head() -> StoredObjectMetadata:
            resp: dict[str, Any] = self.client.head_object(Bucket=self.bucket, Key=key)
            raw_len = resp.get("ContentLength", 0)
            size_bytes = int(raw_len) if isinstance(raw_len, (int, float)) else 0
            raw_ct = resp.get("ContentType")
            raw_etag = resp.get("ETag")
            return StoredObjectMetadata(
                size_bytes=size_bytes,
                content_type=str(raw_ct) if raw_ct else None,
                etag=str(raw_etag).strip('"') if raw_etag else None,
            )

        try:
            return await asyncio.to_thread(_head)
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            http_status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if error_code in ("404", "NoSuchKey", "NotFound") or http_status == 404:
                raise StorageError(
                    message=f"File not found in storage: '{key}'",
                    status_code=404,
                ) from exc
            logger.error("S3 head_object failed for key '%s': %s", key, exc)
            raise StorageError(message="Failed to inspect object in storage") from exc
        except BotoCoreError as exc:
            logger.error("S3 connection error on head_object '%s': %s", key, exc)
            raise StorageError(message="Storage service connection error") from exc

    async def generate_presigned_upload_url(
        self,
        path: str,
        content_type: str,
        expires_in: int = 900,
    ) -> PresignedUploadTarget:
        """Generate a short-lived presigned S3 PUT URL for direct browser upload."""
        key = self._sanitize_key(path)
        clean_ct = (content_type or "application/octet-stream").split(";")[0].strip()

        def _gen_put() -> str:
            url = self.presign_client.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": key,
                    "ContentType": clean_ct,
                },
                ExpiresIn=expires_in,
                HttpMethod="PUT",
            )
            return str(url)

        try:
            url = await asyncio.to_thread(_gen_put)
            return PresignedUploadTarget(
                url=url,
                method="PUT",
                headers={"Content-Type": clean_ct},
                expires_in=expires_in,
            )
        except (ClientError, BotoCoreError) as exc:
            logger.error(
                "Failed to generate presigned S3 upload URL for '%s': %s", key, exc
            )
            raise StorageError(message="Failed to generate upload URL") from exc

    async def generate_access_url(
        self,
        path: str,
        expires_in: int = 3600,
        *,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """Generate presigned S3 GET URL with optional safe download headers."""
        key = self._sanitize_key(path)
        params: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = _build_safe_content_disposition(
                filename
            )
        if content_type:
            clean_ct = content_type.split(";")[0].strip()
            if clean_ct:
                params["ResponseContentType"] = clean_ct

        def _gen_url() -> str:
            url = self.presign_client.generate_presigned_url(
                ClientMethod="get_object",
                Params=params,
                ExpiresIn=expires_in,
            )
            return str(url)

        try:
            return await asyncio.to_thread(_gen_url)
        except (ClientError, BotoCoreError) as exc:
            logger.error("Failed to generate presigned S3 URL for '%s': %s", key, exc)
            raise StorageError(message="Failed to generate access URL") from exc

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
