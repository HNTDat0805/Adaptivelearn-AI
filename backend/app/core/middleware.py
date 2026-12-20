"""Request correlation, security headers, and request size limit middlewares."""

import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import ClassVar
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.app.core.logging import get_logger, request_id_ctx
from backend.app.schemas.common import ErrorEnvelope, ErrorResponse

logger = get_logger(__name__)

# Valid request ID format: 1 to 64 alphanumeric characters, dashes, or underscores
REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """Middleware to manage request IDs, timing metrics, and slow-request alerts."""

    HEADER_NAME: ClassVar[str] = "X-Request-ID"
    PROCESS_TIME_HEADER: ClassVar[str] = "X-Process-Time"

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get(self.HEADER_NAME)

        # Validate incoming request ID or generate a new UUID
        if incoming_id and REQUEST_ID_REGEX.match(incoming_id.strip()):
            request_id = incoming_id.strip()
        else:
            request_id = str(uuid.uuid4())

        # Set request ID in contextvar for logging and downstream error handlers
        token = request_id_ctx.set(request_id)
        start_time = time.perf_counter()

        try:
            response = await call_next(request)
            process_time = time.perf_counter() - start_time

            response.headers[self.HEADER_NAME] = request_id
            response.headers[self.PROCESS_TIME_HEADER] = f"{process_time:.6f}"

            settings = getattr(request.app.state, "settings", None)
            slow_threshold = (
                settings.SLOW_REQUEST_THRESHOLD_SECONDS if settings is not None else 1.0
            )
            if process_time > slow_threshold:
                logger.warning(
                    "slow_request method=%s path=%s duration=%.4fs req_id=%s",
                    request.method,
                    request.url.path,
                    process_time,
                    request_id,
                )

            return response
        finally:
            request_id_ctx.reset(token)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware enforcing baseline HTTP security headers on all responses."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        settings = getattr(request.app.state, "settings", None)
        if settings is not None and not settings.ENABLE_SECURITY_HEADERS:
            return response

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "0"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(self), microphone=(self), display-capture=(self), geolocation=()"
        )

        # Apply HSTS in production/staging or over HTTPS
        is_secure = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto") == "https"
            or (settings is not None and settings.APP_ENV in ("production", "staging"))
        )
        if is_secure:
            hsts_age = (
                settings.HSTS_MAX_AGE_SECONDS if settings is not None else 31536000
            )
            response.headers["Strict-Transport-Security"] = (
                f"max-age={hsts_age}; includeSubDomains"
            )

        # Content Security Policy
        if settings is not None and settings.CONTENT_SECURITY_POLICY:
            response.headers["Content-Security-Policy"] = (
                settings.CONTENT_SECURITY_POLICY
            )
        else:
            extra_connect: list[str] = []
            if settings is not None:
                for raw_ep in (
                    settings.STORAGE_S3_PUBLIC_ENDPOINT_URL,
                    settings.STORAGE_S3_ENDPOINT_URL,
                ):
                    if not raw_ep:
                        continue
                    parsed_ep = urlsplit(raw_ep.strip())
                    if parsed_ep.scheme in ("http", "https") and parsed_ep.netloc:
                        origin = f"{parsed_ep.scheme}://{parsed_ep.netloc}"
                        if origin not in extra_connect:
                            extra_connect.append(origin)
            connect_sources = " ".join(
                [
                    "'self'",
                    "ws:",
                    "wss:",
                    "https://cdn.jsdelivr.net",
                    "https://storage.googleapis.com",
                    *extra_connect,
                ]
            )
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "img-src 'self' data: https:; "
                "script-src 'self' 'wasm-unsafe-eval' https://cdn.jsdelivr.net; "
                "worker-src 'self' blob:; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' data: https://fonts.gstatic.com; "
                f"connect-src {connect_sources}; "
                "frame-ancestors 'none'; "
                "object-src 'none'"
            )

        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Middleware rejecting oversized request bodies to prevent DoS."""

    # Paths exempt from standard JSON limit because they handle streaming uploads
    EXEMPT_PATH_PREFIXES: ClassVar[tuple[str, ...]] = ("/api/v1/lessons/",)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        settings = getattr(request.app.state, "settings", None)
        max_bytes = (
            settings.MAX_REQUEST_BODY_SIZE_BYTES
            if settings is not None
            else 10 * 1024 * 1024
        )

        path = request.url.path
        is_exempt = any(
            path.startswith(prefix) and path.endswith("/documents/upload")
            for prefix in self.EXEMPT_PATH_PREFIXES
        )

        if not is_exempt:
            content_length_header = request.headers.get("content-length")
            if content_length_header is not None:
                try:
                    content_length = int(content_length_header)
                    if content_length > max_bytes:
                        req_id = request_id_ctx.get()
                        envelope = ErrorEnvelope(
                            code="PAYLOAD_TOO_LARGE",
                            message=(
                                f"Request payload size ({content_length} bytes) "
                                f"exceeds maximum permitted limit of {max_bytes} bytes."
                            ),
                            request_id=req_id,
                            details=[],
                        )
                        return JSONResponse(
                            status_code=413,
                            content=ErrorResponse(error=envelope).model_dump(
                                mode="json"
                            ),
                        )
                except ValueError:
                    pass

        return await call_next(request)
