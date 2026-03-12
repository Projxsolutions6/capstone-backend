# app/size_limiter.py

import logging
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class RequestSizeLimiter:
    """
    Limit request body size to prevent large payload attacks.
    Pure ASGI middleware — no BaseHTTPMiddleware.
    """

    MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB default

    CUSTOM_LIMITS = {
        "/posts": 5 * 1024 * 1024,           # 5 MB
        "/ai/assist": 100 * 1024,            # 100 KB
        "/ai/suggestions": 100 * 1024,       # 100 KB
        "/ai/analyze-sentiment": 50 * 1024,  # 50 KB
        "/auth/register": 50 * 1024,         # 50 KB
        "/users/profile": 5 * 1024 * 1024,   # 5 MB
        "/messages/send": 1 * 1024 * 1024,   # 1 MB
    }

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        path = scope.get("path", "")

        if method == "GET" or path in ["/health", "/"]:
            await self.app(scope, receive, send)
            return

        max_size = self.CUSTOM_LIMITS.get(path, self.MAX_BODY_SIZE)

        # Check Content-Length header — do NOT consume the body
        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                size = int(content_length)
                if size > max_size:
                    logger.warning(
                        f"Request too large: {size} bytes to {path} "
                        f"(max: {max_size})"
                    )
                    response = JSONResponse(
                        status_code=413,
                        content={
                            "detail": f"Request too large. Maximum size: {max_size / 1024 / 1024:.1f} MB"
                        },
                    )
                    await response(scope, receive, send)
                    return
            except ValueError:
                pass

        await self.app(scope, receive, send)
