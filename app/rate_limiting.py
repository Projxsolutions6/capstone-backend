from fastapi import Request, HTTPException, status
from datetime import datetime, timedelta
from typing import Optional
from app.database import get_database
import hashlib

class RateLimiter:
    """Rate limiting using MongoDB for persistence"""
    
    def __init__(self):
        self.db = None
    
    async def _get_db(self):
        """Lazy database initialization"""
        if self.db is None:
            from app.database import get_database
            self.db = get_database()
        return self.db
    
    def _generate_key(self, identifier: str, endpoint: str) -> str:
        """Generate rate limit key"""
        return hashlib.sha256(f"{identifier}:{endpoint}".encode()).hexdigest()
    
    async def check_rate_limit(
        self,
        request: Request,
        identifier: str,
        max_requests: int,
        window_seconds: int,
        endpoint: str = ""
    ) -> bool:
        """
        Check if request should be rate limited
        
        Args:
            request: FastAPI request object
            identifier: Unique identifier (user_id, IP, etc.)
            max_requests: Maximum requests allowed in window
            window_seconds: Time window in seconds
            endpoint: Endpoint identifier
            
        Returns:
            True if allowed, raises HTTPException if rate limited
        """
        db = await self._get_db()
        
        if endpoint == "":
            endpoint = request.url.path
        
        key = self._generate_key(identifier, endpoint)
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=window_seconds)
        
        # Get or create rate limit record
        rate_limit = await db.rate_limits.find_one({"key": key})
        
        if not rate_limit:
            # Create new record
            await db.rate_limits.insert_one({
                "key": key,
                "requests": [now],
                "reset_at": now + timedelta(seconds=window_seconds)
            })
            return True
        
        # Clean old requests
        recent_requests = [
            req_time for req_time in rate_limit.get("requests", [])
            if req_time > window_start
        ]
        
        # Check if limit exceeded
        if len(recent_requests) >= max_requests:
            reset_in = (rate_limit["reset_at"] - now).total_seconds()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Try again in {int(reset_in)} seconds"
            )
        
        # Add current request
        recent_requests.append(now)
        
        # Update record
        await db.rate_limits.update_one(
            {"key": key},
            {
                "$set": {
                    "requests": recent_requests,
                    "reset_at": now + timedelta(seconds=window_seconds)
                }
            }
        )
        
        return True

rate_limiter = RateLimiter()

async def check_login_rate_limit(request: Request, email: str):
    """Rate limit login attempts per email"""
    await rate_limiter.check_rate_limit(
        request=request,
        identifier=email,
        max_requests=5,
        window_seconds=900,  # 15 minutes
        endpoint="login"
    )

async def check_anonymous_post_limit(request: Request, user_id: str):
    """Rate limit anonymous posts per user"""
    from app.config import settings
    await rate_limiter.check_rate_limit(
        request=request,
        identifier=user_id,
        max_requests=settings.ANON_POST_LIMIT_PER_HOUR,
        window_seconds=3600,
        endpoint="anonymous_post"
    )

async def check_ai_request_limit(request: Request, user_id: str):
    """Rate limit AI assistance requests per user"""
    from app.config import settings
    await rate_limiter.check_rate_limit(
        request=request,
        identifier=user_id,
        max_requests=settings.AI_REQUEST_LIMIT_PER_HOUR,
        window_seconds=3600,
        endpoint="ai_assist"
    )

async def check_general_rate_limit(request: Request, identifier: str):
    """General API rate limit"""
    from app.config import settings
    await rate_limiter.check_rate_limit(
        request=request,
        identifier=identifier,
        max_requests=settings.RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
        endpoint="general"
    )

async def get_client_ip(request: Request) -> str:
    """Get client IP, considering proxies (Cloudflare)"""
    # Check for Cloudflare headers first
    cf_connecting_ip = request.headers.get("CF-Connecting-IP")
    if cf_connecting_ip:
        return cf_connecting_ip
    
    # Check X-Forwarded-For
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    
    # Fallback to direct client
    return request.client.host if request.client else "unknown"
