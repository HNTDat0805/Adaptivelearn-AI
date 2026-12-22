"""Pydantic schemas for authentication requests, responses, and user projections."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import inspect as sa_inspect

from backend.app.core.security import MAX_PASSWORD_BYTES
from backend.app.models.auth import User


class RegisterRequest(BaseModel):
    """Payload schema for public learner registration."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(
        ...,
        min_length=8,
        max_length=MAX_PASSWORD_BYTES,
        description="Plaintext password meeting minimum 8 characters requirement.",
    )
    full_name: str | None = Field(
        default=None,
        max_length=255,
        description="Optional full user display name.",
    )
    role: Literal["STUDENT", "TEACHER"] = Field(
        default="STUDENT",
        description="Self-registration role (STUDENT or TEACHER; ADMIN is forbidden).",
    )


class LoginRequest(BaseModel):
    """Payload schema for user authentication."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(
        ...,
        min_length=1,
        max_length=MAX_PASSWORD_BYTES,
        description="User password credential.",
    )


class RefreshRequest(BaseModel):
    """Payload schema for token refresh."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(
        ...,
        min_length=1,
        description="Cryptographically signed JWT refresh token.",
    )


class LogoutRequest(BaseModel):
    """Optional payload schema for session logout to also revoke a refresh token."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(
        default=None,
        min_length=1,
        description="Optional refresh token to revoke alongside Bearer access token.",
    )


class UserResponse(BaseModel):
    """Safe public representation of a User entity without sensitive credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    is_active: bool
    is_verified: bool
    roles: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    created_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> "UserResponse":
        """Construct UserResponse safely from a SQLAlchemy User domain model."""
        role_names = [role.name for role in user.roles] if user.roles else []
        perm_set: set[str] = set()
        if user.roles:
            for role in user.roles:
                role_state = sa_inspect(role, raiseerr=False)
                if role_state is not None and "permissions" not in role_state.unloaded:
                    for perm in role.permissions or []:
                        perm_set.add(perm.name)
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            roles=role_names,
            permissions=sorted(perm_set),
            created_at=user.created_at,
        )


class TokenResponse(BaseModel):
    """Token response emitted upon access token issuance or refresh."""

    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int


class AuthResponse(BaseModel):
    """Comprehensive authentication response containing token pair and safe profile."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class LogoutResponse(BaseModel):
    """Standard acknowledgment response for session logout."""

    message: str = "Successfully logged out"


class UpdateProfileRequest(BaseModel):
    """Payload schema for self-service user profile updates."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(
        default=None,
        max_length=255,
        description="Updated display name (empty string clears the field).",
    )
    email: EmailStr | None = Field(
        default=None,
        description="Updated email address (normalized to lowercase).",
    )


class ChangePasswordRequest(BaseModel):
    """Payload schema for authenticated self-service password change."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(
        ...,
        min_length=1,
        max_length=MAX_PASSWORD_BYTES,
        description="Current account password for verification.",
    )
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=MAX_PASSWORD_BYTES,
        description="New password meeting minimum 8 characters requirement.",
    )


class DeleteAccountRequest(BaseModel):
    """Payload schema confirming self-service account deletion."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(
        ...,
        min_length=1,
        max_length=MAX_PASSWORD_BYTES,
        description="Current password confirming permanent account deletion.",
    )


class PasswordRecoveryRequest(BaseModel):
    """Payload schema to request a password reset link by email."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Payload schema to reset password using a signed single-use token."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(
        ...,
        min_length=1,
        description="Signed single-use password reset token.",
    )
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=MAX_PASSWORD_BYTES,
        description="New password meeting minimum 8 characters requirement.",
    )


class ActionMessageResponse(BaseModel):
    """Simple message acknowledgment response."""

    message: str
