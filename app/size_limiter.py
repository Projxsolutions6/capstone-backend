# app/size_limiter.py

import logging
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

class RequestSizeLimiter(BaseHTTPMiddleware):
    """
    Limit request body size to prevent large payload attacks
    """
    
    # Maximum request sizes (in bytes)
    MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB default
    
    # Endpoints with custom limits
    CUSTOM_LIMITS = {
        "/posts": 5 * 1024 * 1024,           # 5 MB (posts with media)
        "/ai/assist": 100 * 1024,            # 100 KB (AI prompts)
        "/ai/analyze-sentiment": 50 * 1024,  # 50 KB
        "/auth/register": 50 * 1024,         # 50 KB (registration)
        "/users/profile": 5 * 1024 * 1024,   # 5 MB (profile with image)
        "/messages/send": 1 * 1024 * 1024,   # 1 MB (messages with media)
    }
    
    async def dispatch(self, request: Request, call_next):
        # Skip for GET requests and health checks
        if request.method == "GET" or request.url.path in ["/health", "/"]:
            return await call_next(request)
        
        # Determine max size for this endpoint
        max_size = self.CUSTOM_LIMITS.get(
            request.url.path, 
            self.MAX_BODY_SIZE
        )
        
        # Check Content-Length header
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                size = int(content_length)
                if size > max_size:
                    logger.warning(
                        f"Request too large: {size} bytes to {request.url.path} "
                        f"(max: {max_size})"
                    )
                    raise HTTPException(
                        413,
                        f"Request too large. Maximum size: {max_size / 1024 / 1024:.1f} MB"
                    )
            except ValueError:
                pass
            except HTTPException:
                raise
        
        # For POST/PUT/PATCH, check actual body size
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.body()
                
                if len(body) > max_size:
                    logger.warning(
                        f"Request body too large: {len(body)} bytes to {request.url.path}"
                    )
                    raise HTTPException(
                        413,
                        f"Request too large. Maximum size: {max_size / 1024 / 1024:.1f} MB"
                    )
                
                # Recreate request with body
                async def receive():
                    return {"type": "http.request", "body": body}
                
                request._receive = receive
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Size check failed: {e}")
        
        response = await call_next(request)
        return response