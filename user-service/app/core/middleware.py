"""
Request Logging Middleware — User Service

Logs every inbound request: method, path, status code, and response time.
Runs on every request before routing, making it ideal for cross-cutting
concerns like audit logging and performance monitoring.
"""
import time
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("user-service.access")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    HTTP middleware that logs each request with timing.

    Log format:
      {METHOD} {path} → {status_code} ({duration}ms)

    Skips /health and / to avoid log noise from orchestration health checks.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()

        response = await call_next(request)

        duration_ms = (time.perf_counter() - start) * 1000

        # Skip noisy health-check paths
        if request.url.path not in ("/", "/health"):
            logger.info(
                "%s %s → %d (%.1fms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )

        return response
