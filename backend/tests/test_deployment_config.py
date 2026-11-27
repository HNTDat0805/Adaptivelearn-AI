"""Phase 12 — deployment configuration fail-fast tests.

Staging and production must refuse to start with unsafe or implicit
configuration instead of silently falling back to local-development defaults.
These tests are deterministic: they disable .env loading and scrub the relevant
process environment so results never depend on the developer machine or CI.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings

STRONG_SECRET = "f8a7e3c9b1d54a2e8c7b6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a"


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove env vars that could implicitly satisfy 'explicitly configured'."""
    for name in (
        "APP_ENV",
        "DEBUG",
        "DATABASE_URL",
        "REDIS_URL",
        "ALLOWED_ORIGINS",
        "SECRET_KEY",
        "JWT_SECRET_KEY",
        "FIRST_SUPERUSER",
        "FIRST_SUPERUSER_PASSWORD",
    ):
        monkeypatch.delenv(name, raising=False)


def _release_kwargs(**overrides: Any) -> dict[str, Any]:
    """Return a fully valid production-grade configuration plus overrides."""
    base: dict[str, Any] = {
        "APP_ENV": "production",
        "SECRET_KEY": STRONG_SECRET,
        "DATABASE_URL": "postgresql+asyncpg://app:s3cret@postgres:5432/adaptivelearn",
        "REDIS_URL": "redis://:s3cret@redis:6379/0",
        "ALLOWED_ORIGINS": ["https://learn.example.org"],
    }
    base.update(overrides)
    return base


def _build(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **_release_kwargs(**overrides))  # type: ignore[call-arg]


@pytest.mark.parametrize("env", ["production", "staging"])
def test_release_environments_accept_complete_configuration(env: str) -> None:
    settings = _build(APP_ENV=env)
    assert settings.APP_ENV == env
    assert settings.DEBUG is False


@pytest.mark.parametrize("env", ["production", "staging"])
@pytest.mark.parametrize("missing", ["DATABASE_URL", "REDIS_URL", "ALLOWED_ORIGINS"])
def test_release_requires_explicit_infrastructure_settings(
    env: str, missing: str
) -> None:
    kwargs = _release_kwargs(APP_ENV=env)
    del kwargs[missing]
    with pytest.raises(ValidationError, match=f"{missing} must be explicitly"):
        Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


@pytest.mark.parametrize("env", ["production", "staging"])
def test_release_rejects_debug_mode(env: str) -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        _build(APP_ENV=env, DEBUG=True)


@pytest.mark.parametrize(
    "placeholder",
    [
        "CHANGE_ME_generate_with_openssl_rand_hex_32_bytes",
        "changeme-changeme-changeme-changeme-changeme",
        "please-replace-this-secret-before-deploying-1234",
    ],
)
def test_release_rejects_template_placeholder_secrets(placeholder: str) -> None:
    with pytest.raises(ValidationError, match="Insecure SECRET_KEY"):
        _build(SECRET_KEY=placeholder)
    with pytest.raises(ValidationError, match="Insecure JWT secret key"):
        _build(JWT_SECRET_KEY=placeholder)


@pytest.mark.parametrize(
    "password",
    ["CHANGE_ME_admin_password", "short-pw", "changethis_admin_password_123!"],
)
def test_release_rejects_weak_or_placeholder_superuser_password(password: str) -> None:
    with pytest.raises(ValidationError, match="FIRST_SUPERUSER_PASSWORD"):
        _build(FIRST_SUPERUSER="admin@example.org", FIRST_SUPERUSER_PASSWORD=password)


def test_release_accepts_strong_superuser_password() -> None:
    settings = _build(
        FIRST_SUPERUSER="admin@example.org",
        FIRST_SUPERUSER_PASSWORD="N0t-A-Placeholder-Passw0rd",
    )
    assert settings.has_first_superuser is True


@pytest.mark.parametrize(
    "password",
    ["CHANGE_ME_user_password", "short-pw", "changethis_user_password_123!"],
)
def test_release_rejects_weak_or_placeholder_user_password(password: str) -> None:
    with pytest.raises(ValidationError, match="FIRST_USER_PASSWORD"):
        _build(FIRST_USER="user@example.org", FIRST_USER_PASSWORD=password)
    with pytest.raises(ValidationError, match="FIRST_USER_1_PASSWORD"):
        _build(FIRST_USER_1="user1@example.org", FIRST_USER_1_PASSWORD=password)
    with pytest.raises(ValidationError, match="FIRST_USER_2_PASSWORD"):
        _build(FIRST_USER_2="user2@example.org", FIRST_USER_2_PASSWORD=password)


def test_release_accepts_strong_user_password() -> None:
    settings = _build(
        FIRST_USER_1="user1@example.org",
        FIRST_USER_1_PASSWORD="N0t-A-Placeholder-Passw0rd",
        FIRST_USER_2="user2@example.org",
        FIRST_USER_2_PASSWORD="Another-Str0ng-Passw0rd!",
    )
    assert settings.has_first_user_1 is True
    assert settings.has_first_user_2 is True


def test_local_environment_keeps_development_defaults() -> None:
    """Fail-fast rules are scoped to staging/production; local dev is unaffected."""
    settings = Settings(_env_file=None, APP_ENV="local")  # type: ignore[call-arg]
    assert settings.APP_ENV == "local"
    assert "localhost" in settings.DATABASE_URL
