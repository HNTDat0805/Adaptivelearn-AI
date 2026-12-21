"""Abstract storage service interface protocol."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import BinaryIO


@dataclass(frozen=True, slots=True)
class StoredObjectMetadata:
    """Metadata returned by object storage HEAD verification."""

    size_bytes: int
    content_type: str | None = None
    etag: str | None = None


@dataclass(frozen=True, slots=True)
class PresignedUploadTarget:
    """Server-signed direct upload instructions for S3-compatible storage."""

    url: str
    method: str
    headers: dict[str, str]
    expires_in: int


class StorageService(ABC):
    """Abstract interface for object storage providers (Local, S3, B2, MinIO, R2)."""

    @property
    def supports_presigned_urls(self) -> bool:
        """Return True when the backend supports direct presigned PUT/GET URLs."""
        return False

    @abstractmethod
    async def upload(
        self,
        file_data: bytes | BinaryIO,
        destination_path: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload binary file data to the specified destination path.

        Returns:
            Relative or canonical storage identifier.
        """
        ...

    @abstractmethod
    async def download(self, path: str) -> bytes:
        """Download and return raw binary file content."""
        ...

    @abstractmethod
    async def open_download_stream(
        self, path: str, chunk_size: int = 65536
    ) -> tuple[AsyncIterator[bytes], int | None]:
        """Validate path/existence and return (chunk_iterator, content_length)."""
        ...

    @abstractmethod
    async def delete(self, path: str) -> bool:
        """Delete an object from storage if it exists.

        Returns:
            True if deleted, False if resource was not found.
        """
        ...

    @abstractmethod
    async def exists(self, path: str) -> bool:
        """Verify whether an object exists in storage."""
        ...

    @abstractmethod
    async def head_object(self, path: str) -> StoredObjectMetadata:
        """Fetch verified metadata for an existing object or raise 404 StorageError."""
        ...

    async def generate_presigned_upload_url(
        self,
        path: str,  # noqa: ARG002
        content_type: str,  # noqa: ARG002
        expires_in: int = 900,  # noqa: ARG002
    ) -> PresignedUploadTarget:
        """Generate a short-lived presigned PUT upload target if supported."""
        raise NotImplementedError(
            f"{type(self).__name__} does not support presigned upload URLs."
        )

    @abstractmethod
    async def generate_access_url(
        self,
        path: str,
        expires_in: int = 3600,
        *,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """Generate a direct or presigned URL for accessing the object."""
        ...

    @abstractmethod
    async def health_check(
        self, timeout_seconds: float = 3.0
    ) -> tuple[bool, float, str | None]:
        """Verify the health and accessibility of the storage backend.

        Returns:
            tuple[is_healthy, latency_ms, error_message]
        """
        ...
