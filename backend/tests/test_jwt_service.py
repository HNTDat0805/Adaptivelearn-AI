"""Unit tests for JWT service, token lifecycle, claims, and security invariants."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from backend.app.core.config import Settings
from backend.app.core.errors import (
    InvalidTokenError,
    TokenError,
    TokenExpiredError,
    TokenTypeMismatchError,
)
from backend.app.core.security import (
    JWTPayload,
    JWTService,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    jwt_service,
)


@pytest.fixture
def custom_jwt_settings(tmp_path: object) -> Settings:
    """Fixture providing customized JWT settings for test isolation."""
    return Settings(
        APP_NAME="AdaptiveLearn Test App",
        APP_ENV="test",
        SECRET_KEY="fallback-master-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="dedicated-jwt-secret-key-at-least-32-chars-long",
        JWT_ALGORITHM="HS256",
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=3,
        JWT_ISSUER="test-custom-issuer",
        JWT_AUDIENCE="test-custom-audience",
        STORAGE_LOCAL_ROOT=str(tmp_path),
    )


@pytest.fixture
def custom_jwt_service(custom_jwt_settings: Settings) -> JWTService:
    """Fixture providing an isolated JWTService with custom settings."""
    return JWTService(settings=custom_jwt_settings)


# 21.1 & 21.2: Access and Refresh Token Creation
def test_create_access_token_success(custom_jwt_service: JWTService) -> None:
    """Verify that create_access_token produces a valid, decodable JWT string."""
    subject = str(uuid.uuid4())
    email = "learner@example.com"
    roles = ["USER"]

    token = custom_jwt_service.create_access_token(
        subject=subject,
        email=email,
        roles=roles,
    )

    assert isinstance(token, str)
    assert len(token) > 0
    assert token.count(".") == 2

    payload = custom_jwt_service.decode_token(token, expected_type=TokenType.ACCESS)
    assert isinstance(payload, JWTPayload)
    assert payload.sub == subject
    assert payload.email == email
    assert payload.roles == ["USER"]
    assert payload.type == TokenType.ACCESS


def test_create_refresh_token_success(custom_jwt_service: JWTService) -> None:
    """Verify that create_refresh_token produces a valid, decodable JWT string."""
    subject = str(uuid.uuid4())
    email = "educator@example.com"
    roles = ["USER"]

    token = custom_jwt_service.create_refresh_token(
        subject=subject,
        email=email,
        roles=roles,
    )

    assert isinstance(token, str)
    assert len(token) > 0
    assert token.count(".") == 2

    payload = custom_jwt_service.decode_token(token, expected_type=TokenType.REFRESH)
    assert isinstance(payload, JWTPayload)
    assert payload.sub == subject
    assert payload.email == email
    assert payload.roles == ["USER"]
    assert payload.type == TokenType.REFRESH


# 21.3: Claims Verification
def test_all_jwt_claims_present_and_accurate(
    custom_jwt_service: JWTService, custom_jwt_settings: Settings
) -> None:
    """Verify that all standard required claims are correctly populated and typed."""
    subject_id = str(uuid.uuid4())
    user_email = "admin@example.com"
    user_roles = ["ADMIN", "USER"]

    before_creation = datetime.now(UTC)
    token = custom_jwt_service.create_access_token(
        subject=subject_id,
        email=user_email,
        roles=user_roles,
    )
    after_creation = datetime.now(UTC)

    payload = custom_jwt_service.decode_token(token)

    assert payload.sub == subject_id
    assert payload.email == user_email
    assert payload.roles == ["ADMIN", "USER"]
    assert payload.type == TokenType.ACCESS
    assert isinstance(payload.jti, str) and len(payload.jti) > 0
    assert payload.iss == custom_jwt_settings.JWT_ISSUER
    assert payload.aud == custom_jwt_settings.JWT_AUDIENCE

    # Check iat is UTC and matches generation timeframe
    assert payload.iat.tzinfo is not None
    assert (
        before_creation - timedelta(seconds=2)
        <= payload.iat
        <= after_creation + timedelta(seconds=2)
    )

    # Check exp is UTC and matches configured lifetime
    expected_exp_duration = timedelta(
        minutes=custom_jwt_settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    assert (
        payload.iat + expected_exp_duration - timedelta(seconds=2)
        <= payload.exp
        <= payload.iat + expected_exp_duration + timedelta(seconds=2)
    )


# 21.4: Access vs Refresh Token Differentiation
def test_access_vs_refresh_token_type_separation(
    custom_jwt_service: JWTService,
) -> None:
    """Verify that access and refresh token types are strictly distinct."""
    subject = str(uuid.uuid4())
    email = "user@example.com"

    access_token = custom_jwt_service.create_access_token(subject=subject, email=email)
    refresh_token = custom_jwt_service.create_refresh_token(
        subject=subject, email=email
    )

    access_payload = custom_jwt_service.decode_token(access_token)
    refresh_payload = custom_jwt_service.decode_token(refresh_token)

    assert access_payload.type == TokenType.ACCESS
    assert refresh_payload.type == TokenType.REFRESH
    assert access_payload.type != refresh_payload.type


# 21.5 & 21.6: JTI and Token Uniqueness
def test_token_and_jti_uniqueness_for_same_user(
    custom_jwt_service: JWTService,
) -> None:
    """Verify consecutive creations for same user produce unique tokens and JTIs."""
    subject = str(uuid.uuid4())
    email = "learner@example.com"
    roles = ["USER"]

    token_1 = custom_jwt_service.create_access_token(
        subject=subject, email=email, roles=roles
    )
    token_2 = custom_jwt_service.create_access_token(
        subject=subject, email=email, roles=roles
    )

    assert token_1 != token_2

    payload_1 = custom_jwt_service.decode_token(token_1)
    payload_2 = custom_jwt_service.decode_token(token_2)

    assert payload_1.jti != payload_2.jti
    assert uuid.UUID(payload_1.jti)  # Valid UUID representation
    assert uuid.UUID(payload_2.jti)


# 21.7: Signature Verification and Tampering
def test_decode_tampered_token_signature_fails(
    custom_jwt_service: JWTService,
) -> None:
    """Verify that token with modified signature or payload fails validation."""
    token = custom_jwt_service.create_access_token(
        subject="user-123", email="user@example.com"
    )

    parts = token.split(".")
    assert len(parts) == 3

    # Tamper with signature
    tampered_sig = parts[0] + "." + parts[1] + "." + "invalid_signature_bits"
    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(tampered_sig)

    # Tamper with payload
    tampered_payload = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJoYWNrZXIifQ." + parts[2]
    )
    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(tampered_payload)


def test_decode_token_signed_with_different_key_fails(
    custom_jwt_service: JWTService,
) -> None:
    """Verify that a token signed by a different secret key is rejected."""
    other_settings = Settings(
        APP_ENV="test",
        SECRET_KEY="completely-different-signing-secret-key-32chars",
        JWT_SECRET_KEY="completely-different-signing-secret-key-32chars",
    )
    other_service = JWTService(settings=other_settings)

    foreign_token = other_service.create_access_token(
        subject="foreign-sub", email="foreign@example.com"
    )

    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(foreign_token)


# 21.8: Expiration Enforcement
def test_expired_token_raises_token_expired_error(
    custom_jwt_settings: Settings,
) -> None:
    """Verify that an expired token strictly raises TokenExpiredError."""
    service = JWTService(settings=custom_jwt_settings)
    now = datetime.now(UTC)

    # Construct an expired payload signed with valid key
    expired_payload = {
        "sub": "user-expired",
        "email": "expired@example.com",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }

    expired_token = jwt.encode(
        expired_payload,
        custom_jwt_settings.jwt_secret_key_resolved,
        algorithm=custom_jwt_settings.JWT_ALGORITHM,
    )

    with pytest.raises(TokenExpiredError) as exc_info:
        service.decode_token(expired_token)

    assert issubclass(TokenExpiredError, TokenError)
    assert exc_info.value.code == "TOKEN_EXPIRED"
    assert exc_info.value.status_code == 401


# 21.9 & 21.10: Issuer and Audience Verification
def test_token_with_wrong_issuer_fails(custom_jwt_settings: Settings) -> None:
    """Verify that tokens with mismatched issuer are rejected."""
    service = JWTService(settings=custom_jwt_settings)
    now = datetime.now(UTC)

    bad_issuer_payload = {
        "sub": "user-1",
        "email": "user@example.com",
        "roles": [],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": "unauthorized-foreign-issuer",
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }

    token = jwt.encode(
        bad_issuer_payload,
        custom_jwt_settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        service.decode_token(token)


def test_token_with_wrong_audience_fails(custom_jwt_settings: Settings) -> None:
    """Verify that tokens with mismatched audience are rejected."""
    service = JWTService(settings=custom_jwt_settings)
    now = datetime.now(UTC)

    bad_aud_payload = {
        "sub": "user-1",
        "email": "user@example.com",
        "roles": [],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": "wrong-target-audience",
    }

    token = jwt.encode(
        bad_aud_payload,
        custom_jwt_settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        service.decode_token(token)


# 21.11: Missing Required Claims
@pytest.mark.parametrize(
    "omitted_claim",
    ["sub", "email", "roles", "type", "jti", "iat", "exp", "iss", "aud"],
)
def test_missing_required_claims_fail_validation(
    custom_jwt_settings: Settings, omitted_claim: str
) -> None:
    """Verify that omitting any mandatory JWT claim causes decode_token to fail."""
    service = JWTService(settings=custom_jwt_settings)
    now = datetime.now(UTC)

    complete_payload = {
        "sub": "user-claim-test",
        "email": "claim@example.com",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }

    del complete_payload[omitted_claim]

    token = jwt.encode(
        complete_payload,
        custom_jwt_settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        service.decode_token(token)


# 21.12: Token Type Mismatch
def test_token_type_mismatch_rejection(custom_jwt_service: JWTService) -> None:
    """Verify that decoding with expected_type enforces exact type matching."""
    access_token = custom_jwt_service.create_access_token(
        subject="user-1", email="user@example.com"
    )
    refresh_token = custom_jwt_service.create_refresh_token(
        subject="user-1", email="user@example.com"
    )

    # Access decoded as ACCESS -> PASS
    p1 = custom_jwt_service.decode_token(access_token, expected_type=TokenType.ACCESS)
    assert p1.type == TokenType.ACCESS

    # Refresh decoded as REFRESH -> PASS
    p2 = custom_jwt_service.decode_token(refresh_token, expected_type=TokenType.REFRESH)
    assert p2.type == TokenType.REFRESH

    # Refresh decoded as ACCESS -> FAIL (TokenTypeMismatchError)
    with pytest.raises(TokenTypeMismatchError) as exc_info_1:
        custom_jwt_service.decode_token(refresh_token, expected_type=TokenType.ACCESS)
    assert exc_info_1.value.code == "TOKEN_TYPE_MISMATCH"
    assert exc_info_1.value.status_code == 401

    # Access decoded as REFRESH -> FAIL (TokenTypeMismatchError)
    with pytest.raises(TokenTypeMismatchError) as exc_info_2:
        custom_jwt_service.decode_token(access_token, expected_type=TokenType.REFRESH)
    assert exc_info_2.value.code == "TOKEN_TYPE_MISMATCH"
    assert exc_info_2.value.status_code == 401


# 21.13: Malformed, Empty, and Non-String Tokens
@pytest.mark.parametrize(
    "bad_token",
    [
        "",
        "   ",
        "not.a.valid.jwt",
        "invalid_base64_string",
        "eyJhbGciOiJIUzI1NiJ9",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0",
        "header.payload",
        "header.payload.signature.extra",
    ],
)
def test_malformed_token_rejection(
    custom_jwt_service: JWTService, bad_token: str
) -> None:
    """Verify that malformed, truncated, or invalid format tokens fail safely."""
    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(bad_token)


def test_non_string_token_rejection(custom_jwt_service: JWTService) -> None:
    """Verify that non-string token inputs raise InvalidTokenError."""
    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(None)  # type: ignore[arg-type]

    with pytest.raises(InvalidTokenError):
        custom_jwt_service.decode_token(12345)  # type: ignore[arg-type]


# 21.14: Algorithm Confusion and Insecure Algorithms
def test_reject_alg_none(custom_jwt_settings: Settings) -> None:
    """Verify that tokens signed with alg='none' are strictly rejected."""
    service = JWTService(settings=custom_jwt_settings)
    now = datetime.now(UTC)

    none_payload = {
        "sub": "user-none",
        "email": "none@example.com",
        "roles": [],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }

    # Encode with alg=none and empty key
    token_none = jwt.encode(none_payload, key="", algorithm="none")

    with pytest.raises(InvalidTokenError):
        service.decode_token(token_none)


def test_reject_unwhitelisted_algorithm(custom_jwt_settings: Settings) -> None:
    """Verify that tokens signed with an unwhitelisted algorithm are rejected."""
    now = datetime.now(UTC)

    payload = {
        "sub": "user-alg",
        "email": "alg@example.com",
        "roles": [],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }

    # 64-byte key satisfies SHA384 key length recommendation
    key_64 = "k" * 64
    settings_hs256 = Settings(
        APP_ENV="test",
        SECRET_KEY=key_64,
        JWT_SECRET_KEY=key_64,
        JWT_ISSUER=custom_jwt_settings.JWT_ISSUER,
        JWT_AUDIENCE=custom_jwt_settings.JWT_AUDIENCE,
    )
    service_hs256 = JWTService(settings=settings_hs256)

    # Token signed with HS384 when service expects HS256
    token_hs384 = jwt.encode(
        payload,
        key_64,
        algorithm="HS384",
    )

    with pytest.raises(InvalidTokenError):
        service_hs256.decode_token(token_hs384)


# 21.15: Sensitive Data Leakage Protection
def test_no_sensitive_credentials_in_token_payload(
    custom_jwt_service: JWTService,
) -> None:
    """Verify credentials like password/password_hash are not in token payload."""
    subject = str(uuid.uuid4())
    email = "learner@example.com"

    token = custom_jwt_service.create_access_token(subject=subject, email=email)
    payload_dict = custom_jwt_service.decode_token(token).model_dump()

    assert "password" not in payload_dict
    assert "password_hash" not in payload_dict
    assert "secret" not in payload_dict
    assert "secret_key" not in payload_dict


# 21.16 & 21.17: Token Lifetime & Timezone
def test_refresh_token_lifetime_respects_configuration(
    custom_jwt_service: JWTService, custom_jwt_settings: Settings
) -> None:
    """Verify that refresh token expiration reflects configured days lifetime."""
    token = custom_jwt_service.create_refresh_token(
        subject="user-ref", email="ref@example.com"
    )
    payload = custom_jwt_service.decode_token(token)

    expected_lifetime = timedelta(
        days=custom_jwt_settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS
    )
    actual_lifetime = payload.exp - payload.iat

    # Within 2 seconds tolerance of configured lifetime
    assert abs(actual_lifetime.total_seconds() - expected_lifetime.total_seconds()) < 5


# Input Validation for Token Creation
def test_create_token_input_validation(custom_jwt_service: JWTService) -> None:
    """Verify that invalid inputs to token creation methods raise exceptions."""
    # Empty subject
    with pytest.raises(ValueError, match="Subject cannot be empty"):
        custom_jwt_service.create_access_token(subject="", email="test@example.com")

    with pytest.raises(ValueError, match="Subject cannot be empty"):
        custom_jwt_service.create_access_token(subject="   ", email="test@example.com")

    # Invalid subject type
    with pytest.raises(TypeError, match="Subject must be a string or UUID"):
        custom_jwt_service.create_access_token(
            subject=12345,
            email="test@example.com",  # type: ignore[arg-type]
        )

    # Empty email
    with pytest.raises(ValueError, match="Email cannot be empty"):
        custom_jwt_service.create_access_token(subject="user-1", email="")

    with pytest.raises(ValueError, match="Email cannot be empty"):
        custom_jwt_service.create_access_token(subject="user-1", email="   ")

    # Invalid email type
    with pytest.raises(TypeError, match="Email must be a string"):
        custom_jwt_service.create_access_token(
            subject="user-1",
            email=None,  # type: ignore[arg-type]
        )


def test_uuid_subject_and_email_normalization(
    custom_jwt_service: JWTService,
) -> None:
    """Verify UUID subject conversion and email normalization during creation."""
    user_uuid = uuid.uuid4()
    raw_email = "  Learner.Student@AdaptiveLearn.AI  "

    token = custom_jwt_service.create_access_token(
        subject=user_uuid,
        email=raw_email,
    )

    payload = custom_jwt_service.decode_token(token)
    assert payload.sub == str(user_uuid)
    assert payload.email == "learner.student@adaptivelearn.ai"


# Global Module Convenience Helpers
def test_global_convenience_helpers() -> None:
    """Verify global convenience functions create and decode tokens."""
    user_id = str(uuid.uuid4())
    email = "global@example.com"

    access_tok = create_access_token(subject=user_id, email=email, roles=["USER"])
    refresh_tok = create_refresh_token(subject=user_id, email=email, roles=["USER"])

    p_access = decode_token(access_tok, expected_type=TokenType.ACCESS)
    assert p_access.sub == user_id
    assert p_access.type == TokenType.ACCESS

    p_refresh = decode_token(refresh_tok, expected_type=TokenType.REFRESH)
    assert p_refresh.sub == user_id
    assert p_refresh.type == TokenType.REFRESH

    # Global default instance check
    assert isinstance(jwt_service, JWTService)


@pytest.mark.parametrize(
    "valid_role",
    ["STUDENT", "TEACHER", "USER", "ADMIN"],
)
def test_supported_roles_accepted_in_jwt(
    custom_jwt_service: JWTService,
    valid_role: str,
) -> None:
    """Verify STUDENT, TEACHER, USER (compat), and ADMIN are valid JWT roles."""
    user_id = str(uuid.uuid4())
    tok = custom_jwt_service.create_access_token(
        subject=user_id,
        email=f"{valid_role.lower()}@example.com",
        roles=[valid_role],
    )
    decoded = custom_jwt_service.decode_token(tok)
    assert decoded.sub == user_id
    assert valid_role in decoded.roles


@pytest.mark.parametrize(
    "legacy_or_unknown_role",
    ["SUPER_ADMIN", "INSTRUCTOR", "LEARNER", "GUEST"],
)
def test_legacy_and_unknown_roles_rejected(
    custom_jwt_service: JWTService,
    custom_jwt_settings: Settings,
    legacy_or_unknown_role: str,
) -> None:
    """Verify legacy/unknown roles are rejected in JWT creation and decoding."""
    with pytest.raises(ValueError, match="Unsupported or legacy RBAC role"):
        custom_jwt_service.create_access_token(
            subject="user-1",
            email="user@example.com",
            roles=[legacy_or_unknown_role],
        )

    now = datetime.now(UTC)
    legacy_payload = {
        "sub": str(uuid.uuid4()),
        "email": "legacy@example.com",
        "roles": [legacy_or_unknown_role],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "iss": custom_jwt_settings.JWT_ISSUER,
        "aud": custom_jwt_settings.JWT_AUDIENCE,
    }
    legacy_token = jwt.encode(
        legacy_payload,
        custom_jwt_settings.jwt_secret_key_resolved,
        algorithm=custom_jwt_settings.JWT_ALGORITHM,
    )
    with pytest.raises(InvalidTokenError) as exc_info:
        custom_jwt_service.decode_token(legacy_token)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "INVALID_TOKEN"
