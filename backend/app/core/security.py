"""Password hashing, verification, and rehash detection using Argon2id."""

import logging
from typing import Final

from argon2.exceptions import Argon2Error
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

logger = logging.getLogger(__name__)

# Maximum password size in UTF-8 bytes (4 KiB).
# Upper bound protects the hashing service against algorithmic
# Denial-of-Service (DoS) and memory exhaustion from pathological inputs.
# Excessively long inputs are rejected immediately and never silently truncated.
MAX_PASSWORD_BYTES: Final[int] = 4096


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


# Global default instance
password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Convenience function to hash a password with default PasswordHasher."""
    return password_hasher.hash_password(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Convenience function to verify a password with default PasswordHasher."""
    return password_hasher.verify_password(password, password_hash)


def needs_rehash(password_hash: str) -> bool:
    """Convenience function to check if a hash needs rehashing."""
    return password_hasher.needs_rehash(password_hash)


__all__ = [
    "MAX_PASSWORD_BYTES",
    "PasswordHasher",
    "hash_password",
    "needs_rehash",
    "password_hasher",
    "verify_password",
]
