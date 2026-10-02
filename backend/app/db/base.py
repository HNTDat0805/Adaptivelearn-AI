"""SQLAlchemy 2.0 Declarative Base and standard entity mixins."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy domain models."""

    @declared_attr.directive
    def __tablename__(cls) -> str:
        """Derive snake_case table name from model class name by default."""
        name = cls.__name__
        # Convert PascalCase to snake_case
        return "".join(
            [
                "_" + c.lower() if c.isupper() and i > 0 else c.lower()
                for i, c in enumerate(name)
            ]
        )


class UUIDPrimaryKeyMixin:
    """Mixin that provides a standardized UUID primary key."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )


class TimestampMixin:
    """Mixin that provides timezone-aware created_at and updated_at audit timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
