"""Tests for LocalStorageService, S3StorageService, and storage factory."""

import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from backend.app.core.config import Settings
from backend.app.core.errors import StorageError
from backend.app.infrastructure.storage import (
    LocalStorageService,
    S3StorageService,
    get_storage_service,
)


@pytest.mark.asyncio
async def test_local_storage_lifecycle(tmp_path: Path) -> None:
    """Verify upload, download, exists, access_url, and delete lifecycle."""
    service = LocalStorageService(root_dir=tmp_path)

    test_content = b"Hello AdaptiveLearn AI storage content"
    dest_path = "courses/intro-to-ai/lecture1.txt"

    # 1. Upload bytes
    stored_path = await service.upload(test_content, dest_path)
    assert stored_path == "courses/intro-to-ai/lecture1.txt"

    # 2. Exists
    assert await service.exists(dest_path) is True
    assert await service.exists("nonexistent/file.txt") is False

    # 3. Download
    downloaded = await service.download(dest_path)
    assert downloaded == test_content

    # 4. Generate access URL
    url = await service.generate_access_url(dest_path)
    assert url == "/storage/courses/intro-to-ai/lecture1.txt"

    # 5. Delete
    assert await service.delete(dest_path) is True
    assert await service.exists(dest_path) is False
    assert await service.delete(dest_path) is False


@pytest.mark.asyncio
async def test_local_storage_upload_fileobj(tmp_path: Path) -> None:
    """Verify local storage uploads from a file-like stream."""
    service = LocalStorageService(root_dir=tmp_path)
    stream = io.BytesIO(b"Stream data for upload")
    path = "uploads/document.pdf"

    await service.upload(stream, path)
    assert await service.exists(path) is True
    assert await service.download(path) == b"Stream data for upload"


@pytest.mark.asyncio
async def test_local_storage_path_traversal_prevention(tmp_path: Path) -> None:
    """Verify strict rejection of directory traversal attempts."""
    service = LocalStorageService(root_dir=tmp_path)

    traversal_paths = [
        "../outside.txt",
        "../../etc/passwd",
        "courses/../../secret.key",
        "/etc/shadow",
    ]

    for bad_path in traversal_paths:
        with pytest.raises(StorageError) as exc_info:
            await service.upload(b"malicious", bad_path)
        assert exc_info.value.status_code == 400
        assert (
            "traversal" in exc_info.value.message.lower()
            or "denied" in exc_info.value.message.lower()
        )

        with pytest.raises(StorageError) as exc_info:
            await service.download(bad_path)
        assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_local_storage_file_not_found(tmp_path: Path) -> None:
    """Verify downloading a non-existent file returns 404 StorageError."""
    service = LocalStorageService(root_dir=tmp_path)
    with pytest.raises(StorageError) as exc_info:
        await service.download("non_existent_file.txt")
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_local_storage_health_check(tmp_path: Path) -> None:
    """Verify local storage health probe returns healthy."""
    service = LocalStorageService(root_dir=tmp_path)
    is_healthy, latency, err = await service.health_check()
    assert is_healthy is True
    assert latency >= 0.0
    assert err is None


@pytest.mark.asyncio
async def test_s3_storage_service_operations() -> None:
    """Verify S3StorageService operations with mocked boto3 client."""
    with patch("boto3.session.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client
        mock_session_cls.return_value = mock_session

        service = S3StorageService(
            bucket="test-bucket",
            endpoint_url="https://s3.amazonaws.com",
            access_key="mock_key",
            secret_key="mock_secret",
            region_name="us-east-1",
        )

        # Upload
        res = await service.upload(b"data", "test/file.png")
        assert res == "test/file.png"
        assert mock_client.upload_fileobj.called

        # Exists
        mock_client.head_object.return_value = {}
        assert await service.exists("test/file.png") is True

        # Presigned URL
        mock_client.generate_presigned_url.return_value = "https://presigned.s3.url"
        url = await service.generate_access_url("test/file.png")
        assert url == "https://presigned.s3.url"

        # Delete
        assert await service.delete("test/file.png") is True
        assert mock_client.delete_object.called

        # Health check
        mock_client.head_bucket.return_value = {}
        is_healthy, latency, err = await service.health_check()
        assert is_healthy is True
        assert err is None


@pytest.mark.asyncio
async def test_s3_storage_not_found_handling() -> None:
    """Verify S3 download handles 404/NoSuchKey errors properly."""
    with patch("boto3.session.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client
        mock_session_cls.return_value = mock_session

        service = S3StorageService(bucket="test-bucket")

        mock_client.download_fileobj.side_effect = ClientError(
            {
                "Error": {
                    "Code": "NoSuchKey",
                    "Message": "The specified key does not exist.",
                }
            },
            "GetObject",
        )

        with pytest.raises(StorageError) as exc_info:
            await service.download("missing.txt")
        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_local_storage_open_download_stream(tmp_path: Path) -> None:
    """Verify local streaming download reads chunks, checks 404, blocks traversal."""
    service = LocalStorageService(root_dir=tmp_path)
    payload = b"A" * 200_000
    path = "docs/stream_sample.bin"
    await service.upload(payload, path)

    stream, content_length = await service.open_download_stream(path, chunk_size=32768)
    assert content_length == len(payload)
    received = bytearray()
    async for chunk in stream:
        received.extend(chunk)
    assert bytes(received) == payload

    with pytest.raises(StorageError) as not_found_exc:
        await service.open_download_stream("docs/missing.bin")
    assert not_found_exc.value.status_code == 404

    with pytest.raises(StorageError) as traversal_exc:
        await service.open_download_stream("../secret.txt")
    assert traversal_exc.value.status_code == 400


@pytest.mark.asyncio
async def test_s3_storage_open_download_stream() -> None:
    """Verify S3 streaming download chunks, handles 404, and blocks traversal."""
    with patch("boto3.session.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_client = MagicMock()
        mock_session.client.return_value = mock_client
        mock_session_cls.return_value = mock_session

        service = S3StorageService(bucket="test-bucket")

        body_stream = MagicMock()
        body_stream.read.side_effect = [b"chunk-1-", b"chunk-2", b""]
        mock_client.get_object.return_value = {
            "Body": body_stream,
            "ContentLength": 15,
        }

        stream, content_length = await service.open_download_stream("docs/file.pdf")
        assert content_length == 15
        chunks = [chunk async for chunk in stream]
        assert b"".join(chunks) == b"chunk-1-chunk-2"
        body_stream.close.assert_called_once()

        mock_client.get_object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "Not found"}},
            "GetObject",
        )
        with pytest.raises(StorageError) as not_found_exc:
            await service.open_download_stream("docs/missing.pdf")
        assert not_found_exc.value.status_code == 404

        with pytest.raises(StorageError) as traversal_exc:
            await service.open_download_stream("docs/../../etc/passwd")
        assert traversal_exc.value.status_code == 400


def test_storage_factory_selection(tmp_path: Path) -> None:
    """Verify storage factory returns appropriate provider based on settings."""
    local_settings = Settings(
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
    )
    s1 = get_storage_service(local_settings)
    assert isinstance(s1, LocalStorageService)

    s3_settings = Settings(
        STORAGE_BACKEND="s3",
        STORAGE_S3_BUCKET="my-bucket",
    )
    s2 = get_storage_service(s3_settings)
    assert isinstance(s2, S3StorageService)
