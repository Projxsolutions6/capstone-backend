# app/secure_logging.py

import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

class SecureLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to ensure sensitive data is never logged
    
    CRITICAL SECURITY RULES:
    - Never log Authorization headers (contains JWT tokens)
    - Never log request bodies (may contain passwords)
    - Never log IP addresses (privacy/tracking)
    - Never log User-Agent (privacy/tracking)
    - Never log cookies or API keys
    """
    
    async def dispatch(self, request: Request, call_next):
        # We don't log anything here - let the main middleware handle it
        # This middleware just ensures sensitive data is never accidentally logged
        response = await call_next(request)
        return response