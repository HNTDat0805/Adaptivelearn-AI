"""Optional SMTP email delivery helper for transactional account messages."""

from __future__ import annotations

import asyncio
import html
import smtplib
import ssl
from email.message import EmailMessage

from backend.app.core.config import Settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)


def _normalize_smtp_host(raw_host: str) -> str:
    """Strip whitespace, URL schemes, and trailing path from an SMTP host string."""
    cleaned = raw_host.strip()
    for prefix in ("smtps://", "smtp://", "https://", "http://"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return cleaned.split("/", 1)[0].strip()


def _resolve_smtp_target(settings: Settings) -> tuple[str | None, int, bool]:
    """Resolve effective SMTP host, port, and STARTTLS flag."""
    if settings.SMTP_HOST and settings.SMTP_HOST.strip():
        host = _normalize_smtp_host(settings.SMTP_HOST)
        if host:
            return host, int(settings.SMTP_PORT), bool(settings.SMTP_USE_TLS)

    if settings.APP_ENV in ("local", "development"):
        mailpit = getattr(settings, "MAILPIT_HOST", None)
        if mailpit and str(mailpit).strip():
            host = _normalize_smtp_host(str(mailpit))
            if host:
                return host, 1025, False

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
    body_html: str | None = None,
) -> None:
    """Send a UTF-8 plain/HTML email synchronously over SMTPS (465) or STARTTLS."""
    message = EmailMessage()
    message["From"] = from_email
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body_text, charset="utf-8")
    if body_html:
        message.add_alternative(body_html, subtype="html", charset="utf-8")

    tls_context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=10, context=tls_context) as client:
            client.ehlo()
            if username and password:
                client.login(username, password)
            client.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=10) as client:
        client.ehlo()
        if use_tls:
            client.starttls(context=tls_context)
            client.ehlo()
        if username and password:
            client.login(username, password)
        client.send_message(message)


async def _dispatch_email(
    *,
    settings: Settings,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    purpose: str,
) -> bool:
    """Resolve SMTP settings and send an email without raising or leaking secrets."""
    host, port, use_tls = _resolve_smtp_target(settings)
    if not host:
        logger.warning(
            "Email skipped (%s): SMTP_HOST is not configured (env=%s)",
            purpose,
            settings.APP_ENV,
        )
        return False

    smtp_password = (
        settings.SMTP_PASSWORD.get_secret_value()
        if settings.SMTP_PASSWORD is not None
        else None
    )
    username = settings.SMTP_USER.strip() if settings.SMTP_USER else None

    try:
        await asyncio.to_thread(
            _send_message_sync,
            host=host,
            port=port,
            use_tls=use_tls,
            username=username,
            password=smtp_password,
            from_email=settings.SMTP_FROM_EMAIL,
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
        )
        logger.info(
            "Email dispatched (%s) via SMTP host=%s port=%s", purpose, host, port
        )
        return True
    except Exception as exc:
        logger.warning(
            "Email delivery failed (%s, host=%s, port=%s, error=%s)",
            purpose,
            host,
            port,
            type(exc).__name__,
        )
        return False


async def send_password_reset_email(
    *,
    to_email: str,
    reset_url: str,
    settings: Settings,
) -> bool:
    """Attempt to deliver a password reset email; never raise or leak tokens."""
    expire_minutes = settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    safe_url = html.escape(reset_url, quote=True)
    subject = "Đặt lại mật khẩu tài khoản eduFocus"
    body_text = (
        "Xin chào,\n\n"
        "Bạn (hoặc ai đó) đã yêu cầu đặt lại mật khẩu cho tài khoản eduFocus.\n"
        f"Vui lòng mở liên kết sau trong vòng {expire_minutes} phút "
        "để đặt mật khẩu mới:\n\n"
        f"{reset_url}\n\n"
        "Nếu bạn không yêu cầu thao tác này, hãy bỏ qua email này.\n"
    )
    body_html = (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;'
        "max-width:520px;margin:0 auto;padding:24px;color:#0f172a;"
        'border:1px solid #e2e8f0;border-radius:12px;">'
        '<h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">'
        "Đặt lại mật khẩu eduFocus</h2>"
        '<p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#334155;">'
        "Bạn (hoặc ai đó) đã yêu cầu đặt lại mật khẩu cho tài khoản của bạn. "
        f"Liên kết bên dưới có hiệu lực trong <strong>{expire_minutes} phút</strong>."
        "</p>"
        '<p style="margin:24px 0;">'
        f'<a href="{safe_url}" style="display:inline-block;padding:10px 20px;'
        "background:#0f4c5c;color:#ffffff;text-decoration:none;border-radius:8px;"
        'font-size:14px;font-weight:600;">Đặt lại mật khẩu</a>'
        "</p>"
        '<p style="margin:16px 0 8px;font-size:12px;color:#64748b;">'
        "Nếu nút bấm không hoạt động, hãy sao chép liên kết sau vào trình duyệt:"
        "</p>"
        '<p style="margin:0 0 16px;font-size:12px;word-break:break-all;color:#0f4c5c;">'
        f'<a href="{safe_url}" style="color:#0f4c5c;">{safe_url}</a></p>'
        '<p style="margin:16px 0 0;font-size:12px;color:#64748b;">'
        "Nếu bạn không yêu cầu thao tác này, vui lòng bỏ qua email này."
        "</p></div>"
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        purpose="password_reset",
    )


async def send_password_changed_email(
    *,
    to_email: str,
    settings: Settings,
) -> bool:
    """Send a security notice confirming the account password was changed."""
    subject = "Mật khẩu tài khoản eduFocus của bạn đã được thay đổi"
    body_text = (
        "Xin chào,\n\n"
        "Mật khẩu cho tài khoản eduFocus của bạn vừa được thay đổi thành công.\n"
        "Nếu bạn không thực hiện thao tác này, vui lòng đặt lại mật khẩu ngay "
        "hoặc liên hệ quản trị viên hệ thống.\n"
    )
    body_html = (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;'
        "max-width:520px;margin:0 auto;padding:24px;color:#0f172a;"
        'border:1px solid #e2e8f0;border-radius:12px;">'
        '<h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">'
        "Xác nhận đổi mật khẩu eduFocus</h2>"
        '<p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#334155;">'
        "Mật khẩu cho tài khoản eduFocus của bạn vừa được thay đổi thành công."
        "</p>"
        '<p style="margin:0;font-size:13px;line-height:1.6;color:#64748b;">'
        "Nếu bạn không thực hiện thao tác này, vui lòng sử dụng chức năng "
        "quên mật khẩu để đặt lại ngay hoặc liên hệ quản trị viên hệ thống."
        "</p></div>"
    )
    return await _dispatch_email(
        settings=settings,
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        purpose="password_changed",
    )
