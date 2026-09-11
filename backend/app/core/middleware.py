"""Request correlation and timing middleware."""

import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import ClassVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from backend.app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)

# Valid request ID format: 1 to 64 alphanumeric characters, dashes, or underscores
REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """Middleware to manage request IDs and processing metrics."""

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
            return response
        finally:
            request_id_ctx.reset(token)
