"""Centralized error handling and standardized JSON error responses."""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import (
    InterfaceError,
    OperationalError,
)
from sqlalchemy.exc import (
    TimeoutError as SQLAlchemyTimeoutError,
)
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.core.logging import request_id_ctx
from backend.app.schemas.common import ErrorDetail, ErrorEnvelope, ErrorResponse

logger = logging.getLogger(__name__)


class AppException(Exception):
    """Base application exception for predictable business/domain errors."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []
        self.headers = headers


class RateLimitExceededError(AppException):
    """Raised when a caller exceeds the configured Redis rate limit."""

    def __init__(
        self,
        *,
        retry_after: int,
        limit: int,
        reset_at: int,
        message: str = "Too many requests. Please try again later.",
    ) -> None:
        super().__init__(
            code="TOO_MANY_REQUESTS",
            message=message,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={
                "Retry-After": str(max(1, retry_after)),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(reset_at),
            },
        )


class NotFoundError(AppException):
    """Raised when a requested resource is not found."""

    def __init__(
        self,
        message: str = "Resource not found",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="RESOURCE_NOT_FOUND",
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            details=details,
        )


class ValidationError(AppException):
    """Raised when request payload or business validation fails."""

    def __init__(
        self,
        message: str = "Validation error",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            status_code=422,
            details=details,
        )


class ConfigurationError(AppException):
    """Raised when runtime or environment configuration is invalid."""

    def __init__(
        self,
        message: str = "Configuration error",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="CONFIGURATION_ERROR",
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class DatabaseError(AppException):
    """Raised when database query or connection operations fail."""

    def __init__(
        self,
        message: str = "Database operation failed",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="DATABASE_ERROR",
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class RedisError(AppException):
    """Raised when critical Redis caching operations fail."""

    def __init__(
        self,
        message: str = "Redis cache operation failed",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="REDIS_ERROR",
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details,
        )


class StorageError(AppException):
    """Raised when object storage upload, download, or delete operations fail."""

    def __init__(
        self,
        message: str = "Object storage operation failed",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="STORAGE_ERROR",
            message=message,
            status_code=status_code,
            details=details,
        )


class ServiceUnavailableError(AppException):
    """Raised when a mandatory backend subsystem or dependency is unreachable."""

    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="SERVICE_UNAVAILABLE",
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


class TokenError(AppException):
    """Base domain exception for token-related errors."""

    def __init__(
        self,
        code: str = "INVALID_TOKEN",
        message: str = "Invalid token",
        status_code: int = status.HTTP_401_UNAUTHORIZED,
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=details,
        )


class InvalidTokenError(TokenError):
    """Raised when token signature, structure, issuer, or claims are invalid."""

    def __init__(
        self,
        message: str = "Invalid authentication token",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="INVALID_TOKEN",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class TokenExpiredError(TokenError):
    """Raised when authentication or refresh token expiration has elapsed."""

    def __init__(
        self,
        message: str = "Authentication token has expired",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="TOKEN_EXPIRED",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class TokenTypeMismatchError(TokenError):
    """Raised when token type does not match expected token type."""

    def __init__(
        self,
        message: str = "Token type mismatch",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="TOKEN_TYPE_MISMATCH",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class TokenRevokedError(TokenError):
    """Raised when an authentication or refresh token has been revoked."""

    def __init__(
        self,
        message: str = "Authentication token has been revoked",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code="TOKEN_REVOKED",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class ConflictError(AppException):
    """Raised when a resource state conflicts, such as unique constraint violations."""

    def __init__(
        self,
        message: str = "Resource conflict occurred",
        code: str = "CONFLICT",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class AuthenticationError(AppException):
    """Raised when authentication credentials or state are invalid."""

    def __init__(
        self,
        message: str = "Invalid authentication credentials",
        code: str = "UNAUTHORIZED",
        status_code: int = status.HTTP_401_UNAUTHORIZED,
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=details,
        )


class ForbiddenError(AppException):
    """Raised when an authenticated user lacks required roles or permissions."""

    def __init__(
        self,
        message: str = "Insufficient permissions to perform this action",
        code: str = "FORBIDDEN",
        details: list[Any] | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status.HTTP_403_FORBIDDEN,
            details=details,
        )


def _build_error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Construct a standardized JSONResponse with ErrorEnvelope."""
    envelope = ErrorEnvelope(
        code=code,
        message=message,
        request_id=request_id_ctx.get(),
        details=details or [],
    )
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(error=envelope).model_dump(mode="json"),
        headers=headers,
    )


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle custom application exceptions."""
    logger.warning(
        "Application exception [%s]: %s (path: %s)",
        exc.code,
        exc.message,
        request.url.path,
    )
    return _build_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle FastAPI/Pydantic request validation errors."""
    logger.info("Request validation failed on %s: %s", request.url.path, exc.errors())
    details: list[dict[str, Any]] = []
    for err in exc.errors():
        detail = ErrorDetail(
            loc=[str(loc_item) for loc_item in err.get("loc", [])],
            msg=str(err.get("msg", "Invalid value")),
            type=str(err.get("type", "value_error")),
        )
        details.append(detail.model_dump())

    return _build_error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed. Please check your input parameters.",
        details=details,
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle standard FastAPI/Starlette HTTPExceptions (including 404s)."""
    code_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "RESOURCE_NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        429: "TOO_MANY_REQUESTS",
        500: "INTERNAL_SERVER_ERROR",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
    }
    code = code_map.get(exc.status_code, "HTTP_ERROR")
    default_msg = (
        "Resource not found" if exc.status_code == 404 else "An HTTP error occurred"
    )
    message = str(exc.detail) if exc.detail else default_msg

    logger.warning(
        "HTTP error %d [%s] on %s: %s",
        exc.status_code,
        code,
        request.url.path,
        message,
    )
    return _build_error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
    )


async def database_unavailable_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Return HTTP 503 when the database is unreachable without leaking internals."""
    logger.warning(
        "Database unavailable on %s (%s)",
        request.url.path,
        type(exc).__name__,
    )
    return _build_error_response(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        code="SERVICE_UNAVAILABLE",
        message="Database temporarily unavailable. Please retry shortly.",
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle unexpected internal exceptions safely."""
    logger.exception(
        "Unhandled internal server error on %s: %s",
        request.url.path,
        str(exc),
    )
    return _build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal server error occurred. Please contact support.",
    )


def setup_exception_handlers(app: FastAPI) -> None:
    """Register all global exception handlers on the FastAPI application."""
    app.add_exception_handler(AppException, app_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(
        OperationalError,
        database_unavailable_exception_handler,
    )
    app.add_exception_handler(
        InterfaceError,
        database_unavailable_exception_handler,
    )
    app.add_exception_handler(
        SQLAlchemyTimeoutError,
        database_unavailable_exception_handler,
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
