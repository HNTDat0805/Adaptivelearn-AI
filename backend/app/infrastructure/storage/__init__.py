"""Object storage package with dynamic provider factory."""

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import ConfigurationError
from backend.app.infrastructure.storage.base import (
    PresignedUploadTarget,
    StorageService,
    StoredObjectMetadata,
)
from backend.app.infrastructure.storage.local import LocalStorageService
from backend.app.infrastructure.storage.s3 import S3StorageService

_storage_instance: StorageService | None = None


def get_storage_service(settings: Settings | None = None) -> StorageService:
    """Retrieve or construct the configured StorageService provider."""
    global _storage_instance
    cfg = settings or get_settings()

    if _storage_instance is not None and settings is None:
        return _storage_instance

    instance: StorageService
    if cfg.STORAGE_BACKEND == "local":
        instance = LocalStorageService(root_dir=cfg.STORAGE_LOCAL_ROOT)
    elif cfg.STORAGE_BACKEND == "s3":
        if not cfg.STORAGE_S3_BUCKET:
            raise ConfigurationError(
                "STORAGE_S3_BUCKET must be provided when STORAGE_BACKEND='s3'"
            )
        instance = S3StorageService(
            bucket=cfg.STORAGE_S3_BUCKET,
            endpoint_url=cfg.STORAGE_S3_ENDPOINT_URL,
            access_key=cfg.STORAGE_S3_ACCESS_KEY,
            secret_key=cfg.STORAGE_S3_SECRET_KEY,
            region_name=cfg.STORAGE_S3_REGION,
            public_endpoint_url=cfg.STORAGE_S3_PUBLIC_ENDPOINT_URL,
            addressing_style=cfg.STORAGE_S3_ADDRESSING_STYLE,
        )
    else:
        raise ConfigurationError(
            f"Unsupported STORAGE_BACKEND: '{cfg.STORAGE_BACKEND}'"
        )

    if settings is None:
        _storage_instance = instance
    return instance


__all__ = [
    "LocalStorageService",
    "PresignedUploadTarget",
    "S3StorageService",
    "StorageService",
    "StoredObjectMetadata",
    "get_storage_service",
]
