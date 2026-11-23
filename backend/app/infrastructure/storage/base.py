"""Abstract storage service interface protocol."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import BinaryIO


class StorageService(ABC):
    """Abstract interface for object storage providers (Local, S3, MinIO, R2)."""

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
    async def generate_access_url(self, path: str, expires_in: int = 3600) -> str:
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
