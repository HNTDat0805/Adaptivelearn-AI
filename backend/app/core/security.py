"""Security utilities: password hashing (Argon2id) and JWT lifecycle management."""

import asyncio
import logging
import math
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final
from weakref import WeakKeyDictionary

import jwt
from argon2.exceptions import Argon2Error
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)
from pydantic import (
    ValidationError as PydanticValidationError,
)
from redis.exceptions import RedisError

from backend.app.core.authorization import ALLOWED_SYSTEM_ROLES
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    InvalidTokenError,
    ServiceUnavailableError,
    TokenExpiredError,
    TokenRevokedError,
    TokenTypeMismatchError,
)
from backend.app.infrastructure.redis import (
    RedisService,
    classify_redis_error,
)

logger = logging.getLogger(__name__)

# Maximum password size in UTF-8 bytes (4 KiB).
# Upper bound protects the hashing service against algorithmic
# Denial-of-Service (DoS) and memory exhaustion from pathological inputs.
# Excessively long inputs are rejected immediately and never silently truncated.
MAX_PASSWORD_BYTES: Final[int] = 4096


class TokenType(StrEnum):
    """Supported JWT token classification types."""

    ACCESS = "access"
    REFRESH = "refresh"


class JWTPayload(BaseModel):
    """Typed representation of standard, validated JWT claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sub: str
    email: str
    roles: list[str] = Field(default_factory=list)
    type: TokenType
    jti: str
    iat: datetime
    exp: datetime
    iss: str
    aud: str

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: list[str]) -> list[str]:
        """Ensure JWT claims only contain active RBAC roles (USER, ADMIN)."""
        for role in v:
            if role not in ALLOWED_SYSTEM_ROLES:
                raise ValueError(f"Unsupported or legacy RBAC role in token: {role}")
        return v


class PasswordHasher:
    """Deterministic password security abstraction backed by Argon2id."""

    def __init__(self, password_hash: PasswordHash | None = None) -> None:
        """Initialize the PasswordHasher with recommended Argon2id primitives."""
        self._pwd_hash = (
            password_hash if password_hash is not None else PasswordHash.recommended()
        )

    def hash_password(self, password: str) -> str:
        """Hash a plaintext password using Argon2id with a unique per-hash salt.

        Args:
            password: The plaintext password to hash.

        Returns:
            The secure Argon2id encoded hash string.

        Raises:
            TypeError: If the password is not a string.
            ValueError: If the password is empty or exceeds MAX_PASSWORD_BYTES.
        """
        if not isinstance(password, str):
            raise TypeError("Password must be a string.")

        if len(password) == 0:
            raise ValueError("Password cannot be empty.")

        encoded_len = len(password.encode("utf-8"))
        if encoded_len > MAX_PASSWORD_BYTES:
            raise ValueError(
                f"Password exceeds maximum allowed size ({MAX_PASSWORD_BYTES} bytes)."
            )

        return self._pwd_hash.hash(password)

    def verify_password(self, password: str, password_hash: str) -> bool:
        """Verify a plaintext password against an Argon2id password hash.

        Executes safe comparison and catches malformed hashes or invalid inputs
        without raising uncontrolled exceptions or leaking validation reasons.

        Args:
            password: The plaintext password to verify.
            password_hash: The stored hash string to compare against.

        Returns:
            True if the password matches the hash, False otherwise.
        """
        if not isinstance(password, str) or not isinstance(password_hash, str):
            return False

        if not password or not password_hash:
            return False

        try:
            encoded_len = len(password.encode("utf-8"))
            if encoded_len > MAX_PASSWORD_BYTES:
                return False

            return bool(self._pwd_hash.verify(password, password_hash))
        except (PwdlibError, Argon2Error, TypeError, ValueError) as exc:
            logger.debug(
                "Password verification failed safely (malformed hash: %s)",
                type(exc).__name__,
            )
            return False
        except Exception:
            logger.warning("Unexpected error during password verification suppressed.")
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        """Determine if a password hash needs to be upgraded to current parameters.

        Args:
            password_hash: The password hash string to evaluate.

        Returns:
            True if hash is outdated, invalid, or requires rehash; False otherwise.
        """
        if not isinstance(password_hash, str) or not password_hash:
            return True

        try:
            return bool(self._pwd_hash.current_hasher.check_needs_rehash(password_hash))
        except (PwdlibError, Argon2Error, TypeError, ValueError):
            return True
        except Exception:
            return True


class JWTService:
    """Core service managing JWT creation, validation, and token lifecycle."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize JWTService with typed application settings."""
        self._settings = settings if settings is not None else get_settings()

    def _create_token(
        self,
        *,
        subject: str | uuid.UUID,
        email: str,
        roles: Sequence[str] | None,
        token_type: TokenType,
        expires_delta: timedelta,
    ) -> str:
        """Internal helper to construct, claim-populate, and sign a JWT."""
        if not isinstance(subject, (str, uuid.UUID)):
            raise TypeError("Subject must be a string or UUID.")

        sub_str = str(subject).strip()
        if not sub_str:
            raise ValueError("Subject cannot be empty.")

        if not isinstance(email, str):
            raise TypeError("Email must be a string.")

        email_str = email.strip().lower()
        if not email_str:
            raise ValueError("Email cannot be empty.")

        normalized_roles = [str(role) for role in roles] if roles is not None else []
        for role in normalized_roles:
            if role not in ALLOWED_SYSTEM_ROLES:
                raise ValueError(f"Unsupported or legacy RBAC role: {role}")

        now = datetime.now(UTC)
        payload = {
            "sub": sub_str,
            "email": email_str,
            "roles": normalized_roles,
            "type": token_type.value,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + expires_delta,
            "iss": self._settings.JWT_ISSUER,
            "aud": self._settings.JWT_AUDIENCE,
        }

        signing_key = self._settings.jwt_secret_key_resolved
        algorithm = self._settings.JWT_ALGORITHM

        return str(jwt.encode(payload, signing_key, algorithm=algorithm))

    def create_access_token(
        self,
        *,
        subject: str | uuid.UUID,
        email: str,
        roles: Sequence[str] | None = None,
    ) -> str:
        """Create a signed short-lived access token with standard claims.

        Args:
            subject: User identifier (UUID or string).
            email: Normalized user email.
            roles: Collection of assigned role identifiers.

        Returns:
            The signed JWT access token string.
        """
        expires_delta = timedelta(
            minutes=self._settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
        )
        return self._create_token(
            subject=subject,
            email=email,
            roles=roles,
            token_type=TokenType.ACCESS,
            expires_delta=expires_delta,
        )

    def create_refresh_token(
        self,
        *,
        subject: str | uuid.UUID,
        email: str,
        roles: Sequence[str] | None = None,
    ) -> str:
        """Create a signed long-lived refresh token with standard claims.

        Args:
            subject: User identifier (UUID or string).
            email: Normalized user email.
            roles: Collection of assigned role identifiers.

        Returns:
            The signed JWT refresh token string.
        """
        expires_delta = timedelta(days=self._settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
        return self._create_token(
            subject=subject,
            email=email,
            roles=roles,
            token_type=TokenType.REFRESH,
            expires_delta=expires_delta,
        )

    def decode_token(
        self,
        token: str,
        *,
        expected_type: TokenType | None = None,
    ) -> JWTPayload:
        """Decode and validate a JWT string against signature, expiration, and claims.

        Args:
            token: The raw JWT string to decode.
            expected_type: Optional expected token type (ACCESS or REFRESH).

        Returns:
            A validated JWTPayload instance containing verified claims.

        Raises:
            InvalidTokenError: If token is malformed, untrusted, or missing claims.
            TokenExpiredError: If the token expiration timestamp has elapsed.
            TokenTypeMismatchError: If decoded token type does not match expected_type.
        """
        if not isinstance(token, str) or not token.strip():
            raise InvalidTokenError("Invalid token format: token cannot be empty.")

        signing_key = self._settings.jwt_secret_key_resolved
        algorithm = self._settings.JWT_ALGORITHM
        issuer = self._settings.JWT_ISSUER
        audience = self._settings.JWT_AUDIENCE

        try:
            raw_payload = jwt.decode(
                token.strip(),
                signing_key,
                algorithms=[algorithm],
                issuer=issuer,
                audience=audience,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_iss": True,
                    "verify_aud": True,
                    "require": [
                        "sub",
                        "email",
                        "roles",
                        "type",
                        "jti",
                        "iat",
                        "exp",
                        "iss",
                        "aud",
                    ],
                },
            )
        except jwt.ExpiredSignatureError as exc:
            logger.debug("Token decode failed: token expired (%s)", type(exc).__name__)
            raise TokenExpiredError("Authentication token has expired.") from exc
        except (
            jwt.InvalidTokenError,
            jwt.DecodeError,
            jwt.InvalidSignatureError,
            jwt.InvalidIssuerError,
            jwt.InvalidAudienceError,
            jwt.InvalidAlgorithmError,
            jwt.ImmatureSignatureError,
            jwt.MissingRequiredClaimError,
        ) as exc:
            logger.debug(
                "Token decode failed: cryptographic or format error (%s)",
                type(exc).__name__,
            )
            raise InvalidTokenError("Invalid authentication token.") from exc
        except Exception as exc:
            logger.debug(
                "Token decode encountered unexpected error (%s)",
                type(exc).__name__,
            )
            raise InvalidTokenError("Invalid authentication token.") from exc

        try:
            payload = JWTPayload.model_validate(raw_payload)
        except PydanticValidationError as exc:
            logger.debug(
                "Token payload validation failed against schema (%s)",
                type(exc).__name__,
            )
            raise InvalidTokenError("Invalid token payload structure.") from exc

        if expected_type is not None and payload.type != expected_type:
            logger.debug(
                "Token type mismatch: expected %s but received %s",
                expected_type.value,
                payload.type.value,
            )
            raise TokenTypeMismatchError(
                f"Token type mismatch: expected {expected_type.value} token."
            )

        return payload


# Global default instances
password_hasher = PasswordHasher()
jwt_service = JWTService()


# Per-event-loop bounded semaphore guarding CPU-heavy Argon2id threadpool work
# so login bursts cannot exhaust asyncio's default executor threads.
_PASSWORD_HASH_SEMAPHORES: WeakKeyDictionary[
    asyncio.AbstractEventLoop, tuple[int, asyncio.Semaphore]
] = WeakKeyDictionary()


def _get_password_hash_semaphore() -> asyncio.Semaphore:
    limit = max(1, get_settings().AUTH_PASSWORD_HASH_CONCURRENCY)
    loop = asyncio.get_running_loop()
    entry = _PASSWORD_HASH_SEMAPHORES.get(loop)
    if entry is None or entry[0] != limit:
        sem = asyncio.Semaphore(limit)
        _PASSWORD_HASH_SEMAPHORES[loop] = (limit, sem)
        return sem
    return entry[1]


# Convenience password helpers
def hash_password(password: str) -> str:
    """Convenience function to hash a password with default PasswordHasher."""
    return password_hasher.hash_password(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Convenience function to verify a password with default PasswordHasher."""
    return password_hasher.verify_password(password, password_hash)


def needs_rehash(password_hash: str) -> bool:
    """Convenience function to check if a hash needs rehashing."""
    return password_hasher.needs_rehash(password_hash)


async def hash_password_async(password: str) -> str:
    """Hash a password off the asyncio event loop with bounded concurrency."""
    async with _get_password_hash_semaphore():
        return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, password_hash: str) -> bool:
    """Verify a password off the asyncio event loop with bounded concurrency."""
    async with _get_password_hash_semaphore():
        return await asyncio.to_thread(verify_password, password, password_hash)


async def needs_rehash_async(password_hash: str) -> bool:
    """Check if a password hash needs rehashing off the asyncio event loop."""
    async with _get_password_hash_semaphore():
        return await asyncio.to_thread(needs_rehash, password_hash)


# Convenience JWT helpers
def create_access_token(
    subject: str | uuid.UUID,
    email: str,
    roles: Sequence[str] | None = None,
) -> str:
    """Convenience function to create an access token using default JWTService."""
    return jwt_service.create_access_token(
        subject=subject,
        email=email,
        roles=roles,
    )


def create_refresh_token(
    subject: str | uuid.UUID,
    email: str,
    roles: Sequence[str] | None = None,
) -> str:
    """Convenience function to create a refresh token using default JWTService."""
    return jwt_service.create_refresh_token(
        subject=subject,
        email=email,
        roles=roles,
    )


def decode_token(
    token: str,
    expected_type: TokenType | None = None,
) -> JWTPayload:
    """Convenience function to decode and validate a JWT using default JWTService."""
    return jwt_service.decode_token(token, expected_type=expected_type)


# ==============================================================================
# TOKEN REVOCATION & BLACKLIST STORE (REDIS)
# ==============================================================================

TOKEN_BLACKLIST_PREFIX: Final[str] = "token_blacklist:"


def build_token_blacklist_key(jti: str) -> str:
    """Construct canonical Redis blacklist key for a JWT ID (jti)."""
    return f"{TOKEN_BLACKLIST_PREFIX}{jti}"


def compute_token_remaining_ttl(
    exp: datetime,
    now: datetime | None = None,
) -> int:
    """Calculate bounded positive TTL in seconds until token expiration.

    Returns 0 if the token expiration timestamp has already elapsed.
    """
    reference_now = now or datetime.now(UTC)
    if reference_now.tzinfo is None:
        reference_now = reference_now.replace(tzinfo=UTC)
    else:
        reference_now = reference_now.astimezone(UTC)

    target_exp = exp.replace(tzinfo=UTC) if exp.tzinfo is None else exp.astimezone(UTC)
    remaining = math.ceil((target_exp - reference_now).total_seconds())
    return max(0, int(remaining))


async def revoke_token_jti(
    redis_svc: RedisService,
    jti: str,
    exp: datetime,
    *,
    now: datetime | None = None,
) -> int:
    """Record a JWT jti in the Redis blacklist for its remaining lifetime.

    Enforces fail-closed security policy: if Redis is unreachable, raises
    ServiceUnavailableError (HTTP 503) rather than falsely claiming logout/revocation.
    """
    ttl = compute_token_remaining_ttl(exp, now=now)
    if ttl <= 0:
        return 0

    key = build_token_blacklist_key(jti)
    try:
        stored = await redis_svc.set(key, "revoked", ex=ttl, raise_on_error=True)
        if not stored:
            raise ServiceUnavailableError(
                message="Token revocation store failed to persist revocation"
            )
    except (RedisError, TimeoutError, OSError) as exc:
        cat = classify_redis_error(exc)
        logger.error("Failed to persist token revocation (%s): %s", cat.value, exc)
        raise ServiceUnavailableError(
            message="Authentication token revocation store is temporarily unavailable"
        ) from exc
    return ttl


async def is_token_revoked(
    redis_svc: RedisService,
    jti: str,
) -> bool:
    """Check whether a JWT jti has been revoked in Redis.

    Enforces fail-closed security policy: if Redis fails, raises ServiceUnavailableError
    so unverifiable tokens are never silently accepted.
    """
    key = build_token_blacklist_key(jti)
    try:
        exists_count = await redis_svc.exists(key, raise_on_error=True)
        return exists_count > 0
    except (RedisError, TimeoutError, OSError) as exc:
        cat = classify_redis_error(exc)
        logger.error(
            "Failed to verify token revocation status (%s): %s",
            cat.value,
            exc,
        )
        raise ServiceUnavailableError(
            message="Authentication token verification store is temporarily unavailable"
        ) from exc


async def ensure_token_not_revoked(
    redis_svc: RedisService,
    jti: str,
    *,
    message: str = "Authentication token has been revoked",
) -> None:
    """Raise TokenRevokedError (401) if jti is blacklisted, or 503 if Redis fails."""
    if await is_token_revoked(redis_svc, jti):
        raise TokenRevokedError(message=message)


async def consume_token_jti(
    redis_svc: RedisService,
    jti: str,
    exp: datetime,
    *,
    now: datetime | None = None,
    message: str = "Refresh token has already been used or revoked",
) -> int:
    """Atomically consume a single-use token jti via Redis SET NX EX.

    Prevents concurrent TOCTOU double-spend races on single-use refresh tokens
    and fails closed (HTTP 503) if Redis is unavailable.
    """
    ttl = compute_token_remaining_ttl(exp, now=now)
    if ttl <= 0:
        raise TokenExpiredError(message="Refresh token has expired")

    key = build_token_blacklist_key(jti)
    try:
        claimed = await redis_svc.set(
            key, "revoked", ex=ttl, nx=True, raise_on_error=True
        )
    except (RedisError, TimeoutError, OSError) as exc:
        cat = classify_redis_error(exc)
        logger.error("Failed to consume token jti (%s): %s", cat.value, exc)
        raise ServiceUnavailableError(
            message="Authentication token revocation store is temporarily unavailable"
        ) from exc

    if not claimed:
        raise TokenRevokedError(message=message)
    return ttl


# Fixed Argon2id dummy hash for constant-time comparison on nonexistent user logins,
# mitigating timing-based user account enumeration attacks.
DUMMY_PASSWORD_HASH: Final[str] = (
    "$argon2id$v=19$m=65536,t=3,p=4$cgw93qCbpHEiCv026ZAhLg"
    "$cHY9uebwyWa2fyYw6QQXYVexmvjGrUj/tIgqln5zVrk"
)


__all__ = [
    # Role whitelist (imported from centralized authorization module)
    "ALLOWED_SYSTEM_ROLES",
    # Password security
    "DUMMY_PASSWORD_HASH",
    "MAX_PASSWORD_BYTES",
    "PasswordHasher",
    "hash_password",
    "hash_password_async",
    "needs_rehash",
    "needs_rehash_async",
    "password_hasher",
    "verify_password",
    "verify_password_async",
    # JWT security
    "JWTPayload",
    "JWTService",
    "TOKEN_BLACKLIST_PREFIX",
    "TokenType",
    "build_token_blacklist_key",
    "compute_token_remaining_ttl",
    "consume_token_jti",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "ensure_token_not_revoked",
    "is_token_revoked",
    "jwt_service",
    "revoke_token_jti",
]
