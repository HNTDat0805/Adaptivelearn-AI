"""Unit tests for password hashing, verification, and security invariants."""

import pytest
from pwdlib.hashers.argon2 import Argon2Hasher

from backend.app.core.security import (
    MAX_PASSWORD_BYTES,
    PasswordHasher,
    hash_password,
    needs_rehash,
    verify_password,
)
from backend.app.models.auth import User


def test_basic_hashing_produces_non_empty_hash() -> None:
    """Verify that hash_password produces a non-empty Argon2id hash."""
    raw_password = "SecurePassword123!"
    hashed = hash_password(raw_password)

    assert isinstance(hashed, str)
    assert len(hashed) > 0
    assert hashed.startswith("$argon2id$")


def test_hash_does_not_contain_plaintext() -> None:
    """Verify that the hash never contains the plaintext password."""
    raw_password = "StrictlyConfidentialP@ssword2026"
    hashed = hash_password(raw_password)

    assert raw_password not in hashed


def test_salt_uniqueness_and_verification() -> None:
    """Verify hashing same password twice yields unique salts and both verify."""
    raw_password = "IdenticalPlaintextPassword123"
    hash_1 = hash_password(raw_password)
    hash_2 = hash_password(raw_password)

    # Distinct random salts must produce distinct hash representations
    assert hash_1 != hash_2

    # Both must verify successfully
    assert verify_password(raw_password, hash_1) is True
    assert verify_password(raw_password, hash_2) is True


def test_verify_correct_password_returns_true() -> None:
    """Verify that the exact matching password verifies as True."""
    raw_password = "CorrectUserCredential#99"
    hashed = hash_password(raw_password)

    assert verify_password(raw_password, hashed) is True


def test_verify_wrong_password_returns_false() -> None:
    """Verify that incorrect passwords, casing, or trailing spaces return False."""
    raw_password = "MyCorrectPassword123"
    hashed = hash_password(raw_password)

    assert verify_password("WrongPassword123", hashed) is False
    assert verify_password("mycorrectpassword123", hashed) is False
    assert verify_password("MyCorrectPassword123 ", hashed) is False
    assert verify_password(" MyCorrectPassword123", hashed) is False


def test_empty_and_invalid_password_input_handling() -> None:
    """Verify input contract validation on empty and invalid types."""
    valid_hash = hash_password("ValidPassword123")

    # hash_password rejects empty string
    with pytest.raises(ValueError, match="Password cannot be empty"):
        hash_password("")

    # hash_password rejects non-string types
    with pytest.raises(TypeError, match="Password must be a string"):
        hash_password(12345)  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="Password must be a string"):
        hash_password(None)  # type: ignore[arg-type]

    # verify_password safely handles empty or non-string inputs
    assert verify_password("", valid_hash) is False
    assert verify_password(None, valid_hash) is False  # type: ignore[arg-type]
    assert verify_password("ValidPassword123", "") is False
    assert verify_password("ValidPassword123", None) is False  # type: ignore[arg-type]
    assert verify_password(12345, valid_hash) is False  # type: ignore[arg-type]


def test_malformed_and_unsupported_hash_handling() -> None:
    """Verify malformed or foreign hash formats fail safely without exceptions."""
    password = "TestPassword123"

    malformed_hashes = [
        "plain_text_not_a_hash",
        "$argon2id$",
        "$argon2id$invalid_parameters_payload",
        "$argon2id$v=19$m=65536,t=3,p=4$corrupted$corrupted",
        "$2b$12$e868d4d82f7c2dc1b9a9ecf4a62171c26b6857d425bcf6d7e",  # bcrypt
        "$pbkdf2-sha256$29000$abcdef$ghijkl",  # pbkdf2
        "1234567890",
        "!!!$$$###",
    ]

    for bad_hash in malformed_hashes:
        assert verify_password(password, bad_hash) is False


def test_rehash_detection() -> None:
    """Verify that needs_rehash correctly identifies current vs outdated hashes."""
    password = "RehashTargetPassword123"
    current_hash = hash_password(password)

    # Current hash with recommended parameters should NOT need rehash
    assert needs_rehash(current_hash) is False

    # Outdated hash generated with lower/legacy parameters MUST trigger needs_rehash
    legacy_hasher = Argon2Hasher(time_cost=1, memory_cost=32768, parallelism=2)
    legacy_hash = legacy_hasher.hash(password)
    assert needs_rehash(legacy_hash) is True

    # Malformed or empty hashes should trigger needs_rehash safely
    assert needs_rehash("") is True
    assert needs_rehash("not_a_valid_hash") is True
    assert needs_rehash(None) is True  # type: ignore[arg-type]


def test_unicode_password_support() -> None:
    """Verify complex Unicode passwords hash and verify correctly."""
    unicode_passwords = [
        "KhóaBảoMật@ĐàNẵng2026! 🚀",
        "日本語パスワード🔒_SuperKey",
        "Pä$$wörd_ñ_ç_ü_é_🔐",
        "🔑✨🔥🛡️⚡",
    ]

    for pwd in unicode_passwords:
        hashed = hash_password(pwd)
        assert pwd not in hashed
        assert verify_password(pwd, hashed) is True
        assert verify_password(pwd + "x", hashed) is False


def test_long_password_boundary_and_rejection() -> None:
    """Verify long password handling and rejection of oversized inputs."""
    # Long valid passphrase (e.g. 500 characters) must work without truncation
    long_valid_password = "A" * 500 + "SpecialPassphrase!#9"
    hashed = hash_password(long_valid_password)
    assert verify_password(long_valid_password, hashed) is True
    assert verify_password("A" * 500 + "WrongSuffix!#9", hashed) is False

    # Oversized password exceeding MAX_PASSWORD_BYTES (4096 bytes) must be rejected
    oversized_password = "X" * (MAX_PASSWORD_BYTES + 100)
    with pytest.raises(ValueError, match="Password exceeds maximum allowed size"):
        hash_password(oversized_password)

    # verify_password safely rejects oversized inputs
    assert verify_password(oversized_password, hashed) is False


def test_user_model_stores_hash_never_plaintext() -> None:
    """Verify User domain model stores only the generated hash, not plaintext."""
    plaintext = "LearnerUserAccountPassword123!"
    secure_hash = hash_password(plaintext)

    user = User(
        email="learner@adaptivelearn.ai",
        password_hash=secure_hash,
        full_name="Learner User",
    )

    assert user.password_hash == secure_hash
    assert user.password_hash != plaintext
    assert plaintext not in user.password_hash
    assert verify_password(plaintext, user.password_hash) is True


def test_custom_password_hasher_instance() -> None:
    """Verify independent PasswordHasher instance instantiation and isolation."""
    custom_hasher = PasswordHasher()
    pwd = "CustomInstancePassword123"
    h = custom_hasher.hash_password(pwd)

    assert custom_hasher.verify_password(pwd, h) is True
    assert custom_hasher.verify_password("wrong", h) is False
    assert custom_hasher.needs_rehash(h) is False
