"""Structured logging foundation with request ID correlation support."""

import logging
import re
import sys
from contextvars import ContextVar
from typing import Any

# Context variable to hold the active request ID across async request lifecycles
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)\b(password|secret|token|authorization|access_token|refresh_token|"
    r"api_key|private_key|x-goog-api-key|x-amz-signature|x-amz-credential|"
    r"x-amz-security-token|aws_secret_access_key|storage_s3_secret_key|"
    r"signature)\b\s*[=:]\s*['\"]?([^'\"\s,;&]+)",
)
BEARER_TOKEN_PATTERN = re.compile(r"(?i)\b(Bearer)\s+([A-Za-z0-9._~+/=-]{8,})")
JWT_PATTERN = re.compile(
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
)
URL_CREDENTIALS_PATTERN = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s?#@]+@)")


class RequestIdFilter(logging.Filter):
    """Logging filter that injects the current request_id into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get() or "-"
        return True


class SensitiveDataFilter(logging.Filter):
    """Logging filter that sanitizes and masks passwords, tokens, and secrets."""

    def _sanitize_text(self, text: str) -> str:
        text = BEARER_TOKEN_PATTERN.sub(r"\1 [REDACTED]", text)
        text = SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", text)
        text = JWT_PATTERN.sub("[REDACTED_JWT]", text)
        text = URL_CREDENTIALS_PATTERN.sub(r"\g<1>[REDACTED]@", text)
        return text

    def _sanitize_arg(self, arg: Any) -> Any:
        if isinstance(arg, str):
            return self._sanitize_text(arg)
        if isinstance(arg, tuple):
            return tuple(self._sanitize_arg(x) for x in arg)
        if isinstance(arg, list):
            return [self._sanitize_arg(x) for x in arg]
        if isinstance(arg, dict):
            return {
                (
                    self._sanitize_text(k) if isinstance(k, str) else k
                ): self._sanitize_arg(v)
                for k, v in arg.items()
            }
        return arg

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = self._sanitize_text(record.msg)
            if record.args:
                if isinstance(record.args, tuple):
                    record.args = tuple(self._sanitize_arg(arg) for arg in record.args)
                elif isinstance(record.args, dict):
                    record.args = {
                        k: self._sanitize_arg(v) for k, v in record.args.items()
                    }
        except Exception:
            # Defensive logging filter: never crash the application during logging
            pass
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Configure root logger with structured formatting and correlation filtering."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove existing handlers to avoid duplicate output
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(numeric_level)
    handler.addFilter(RequestIdFilter())
    handler.addFilter(SensitiveDataFilter())

    log_fmt = (
        "%(asctime)s | %(levelname)-8s | [%(name)s] [req:%(request_id)s] %(message)s"
    )
    formatter = logging.Formatter(
        fmt=log_fmt,
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)

    # Reduce verbosity of third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(numeric_level)


def get_logger(name: str) -> logging.Logger:
    """Get a named logger with correlation filter applied."""
    return logging.getLogger(name)
