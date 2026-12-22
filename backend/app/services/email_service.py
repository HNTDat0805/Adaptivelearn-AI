"""Optional SMTP email delivery helper for transactional account messages."""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

from backend.app.core.config import Settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)


def _resolve_smtp_target(settings: Settings) -> tuple[str | None, int, bool]:
    """Resolve effective SMTP host, port, and STARTTLS flag."""
    if settings.SMTP_HOST and settings.SMTP_HOST.strip():
        return (
            settings.SMTP_HOST.strip(),
            int(settings.SMTP_PORT),
            settings.SMTP_USE_TLS,
        )

    if settings.APP_ENV in ("local", "development"):
        mailpit = getattr(settings, "MAILPIT_HOST", None)
        if mailpit and str(mailpit).strip():
            return str(mailpit).strip(), 1025, False

    return None, int(settings.SMTP_PORT), False


def _send_message_sync(
    *,
    host: str,
    port: int,
    use_tls: bool,
    username: str | None,
    password: str | None,
    from_email: str,
    to_email: str,
    subject: str,
    body_text: str,
) -> None:
    """Send a plain-text email synchronously over SMTP."""
    message = EmailMessage()
    message["From"] = from_email
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body_text)

    with smtplib.SMTP(host, port, timeout=10) as client:
        client.ehlo()
        if use_tls:
            client.starttls()
            client.ehlo()
        if username and password:
            client.login(username, password)
        client.send_message(message)


async def send_password_reset_email(
    *,
    to_email: str,
    reset_url: str,
    settings: Settings,
) -> bool:
    """Attempt to deliver a password reset email; never raise or leak tokens.

    Returns True when the message was handed off to SMTP successfully, False
    when SMTP is unconfigured or delivery failed.
    """
    host, port, use_tls = _resolve_smtp_target(settings)
    if not host:
        logger.warning(
            "Password reset email skipped because SMTP_HOST is not configured (env=%s)",
            settings.APP_ENV,
        )
        return False

    smtp_password = (
        settings.SMTP_PASSWORD.get_secret_value()
        if settings.SMTP_PASSWORD is not None
        else None
    )
    expire_minutes = settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    subject = "Đặt lại mật khẩu tài khoản eduFocus"
    body_text = (
        "Xin chào,\n\n"
        "Bạn (hoặc ai đó) đã yêu cầu đặt lại mật khẩu cho tài khoản eduFocus.\n"
        f"Vui lòng mở liên kết sau trong vòng {expire_minutes} phút "
        "để đặt mật khẩu mới:\n\n"
        f"{reset_url}\n\n"
        "Nếu bạn không yêu cầu thao tác này, hãy bỏ qua email này.\n"
    )

    try:
        await asyncio.to_thread(
            _send_message_sync,
            host=host,
            port=port,
            use_tls=use_tls,
            username=settings.SMTP_USER,
            password=smtp_password,
            from_email=settings.SMTP_FROM_EMAIL,
            to_email=to_email,
            subject=subject,
            body_text=body_text,
        )
        logger.info("Password reset email dispatched via SMTP host=%s", host)
        return True
    except Exception as exc:
        logger.warning(
            "Password reset email delivery failed (host=%s, error=%s)",
            host,
            type(exc).__name__,
        )
        return False
