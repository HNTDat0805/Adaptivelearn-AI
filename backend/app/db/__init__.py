"""Database foundation package for AdaptiveLearn AI."""

from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from backend.app.db.init_db import init_initial_superuser
from backend.app.db.session import (
    check_database_health,
    close_db_engine,
    get_async_engine,
    get_db_session,
    get_session_factory,
)

__all__ = [
    "Base",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "check_database_health",
    "close_db_engine",
    "get_async_engine",
    "get_db_session",
    "get_session_factory",
    "init_initial_superuser",
]
