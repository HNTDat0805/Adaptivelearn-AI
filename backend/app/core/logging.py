"""Structured logging foundation with request ID correlation support."""

import logging
import re
import sys
from contextvars import ContextVar

# Context variable to hold the active request ID across async request lifecycles
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)\b(password|secret|token|authorization|access_token|refresh_token|"
    r"api_key|private_key)\b\s*[=:]\s*['\"]?([^'\"\s,;]+)",
)
JWT_PATTERN = re.compile(
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
)


class RequestIdFilter(logging.Filter):
    """Logging filter that injects the current request_id into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get() or "-"
        return True


class SensitiveDataFilter(logging.Filter):
    """Logging filter that sanitizes and masks passwords, tokens, and secrets."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", record.msg)
            record.msg = JWT_PATTERN.sub("[REDACTED_JWT]", record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                sanitized_tuple: list[object] = []
                for arg in record.args:
                    if isinstance(arg, str):
                        s = SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", arg)
                        s = JWT_PATTERN.sub("[REDACTED_JWT]", s)
                        sanitized_tuple.append(s)
                    else:
                        sanitized_tuple.append(arg)
                record.args = tuple(sanitized_tuple)
            elif isinstance(record.args, dict):
                sanitized_dict: dict[str, object] = {}
                for k, v in record.args.items():
                    if isinstance(v, str):
                        s = SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", v)
                        s = JWT_PATTERN.sub("[REDACTED_JWT]", s)
                        sanitized_dict[k] = s
                    else:
                        sanitized_dict[k] = v
                record.args = sanitized_dict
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
