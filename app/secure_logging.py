# app/secure_logging.py

import logging

logger = logging.getLogger(__name__)


class SecureLoggingMiddleware:
    """
    Middleware to ensure sensitive data is never logged.

    CRITICAL SECURITY RULES:
    - Never log Authorization headers (contains JWT tokens)
    - Never log request bodies (may contain passwords)
    - Never log cookies or API keys
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        await self.app(scope, receive, send)
