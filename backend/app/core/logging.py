"""Structured logging foundation with request ID correlation support."""

import logging
import sys
from contextvars import ContextVar

# Context variable to hold the active request ID across async request lifecycles
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


class RequestIdFilter(logging.Filter):
    """Logging filter that injects the current request_id into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get() or "-"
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
